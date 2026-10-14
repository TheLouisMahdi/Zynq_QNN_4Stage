from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import queue
import sys
import threading
import time
from dataclasses import dataclass
from typing import Optional

import numpy as np

from app.host_protocol import now_us


def parse_camera_source(value):
    """Accept camera indices, video paths, HTTP streams, and RTSP streams."""
    if isinstance(value, int):
        return value
    text = str(value).strip()
    return int(text) if text.lstrip("+-").isdigit() else text


@dataclass(frozen=True)
class ROIQuality:
    valid: bool
    score: float
    flags: tuple[str, ...] = ()
    mean_intensity: float = 0.0
    contrast_std: float = 0.0
    blur_variance: float = 0.0
    dark_fraction: float = 0.0
    bright_fraction: float = 0.0


@dataclass(frozen=True)
class CapturedFrame:
    frame: np.ndarray
    timestamp_us: int
    monotonic_s: float

    def __iter__(self):
        # Preserve the existing (frame, wire_timestamp) consumer contract.
        yield self.frame
        yield self.timestamp_us


class ROIQualityGate:
    """Image-quality gate adapted from the mature laptop-only v1.4 pipeline."""

    DEFAULTS = {
        "min_blur_variance": 18.0,
        "min_contrast_std": 12.0,
        "min_mean_intensity": 30.0,
        "max_mean_intensity": 225.0,
        "max_dark_fraction": 0.45,
        "max_bright_fraction": 0.45,
        "dark_pixel_threshold": 8,
        "bright_pixel_threshold": 247,
        "min_score": 0.45,
    }

    def __init__(self, config: Optional[dict] = None):
        self.config = dict(self.DEFAULTS)
        self.config.update(config or {})

    @staticmethod
    def _bounded(value: float, bad: float, good: float) -> float:
        if value <= bad:
            return 0.0
        if value >= good:
            return 1.0
        return float((value - bad) / (good - bad))

    def evaluate(self, image: np.ndarray) -> ROIQuality:
        import cv2
        if image is None or not isinstance(image, np.ndarray) or image.size == 0:
            return ROIQuality(False, 0.0, ("ROI_EMPTY",))
        if image.ndim == 2:
            gray = image.astype(np.uint8, copy=False)
        elif image.ndim == 3 and image.shape[2] == 3:
            gray = cv2.cvtColor(image.astype(np.uint8, copy=False), cv2.COLOR_RGB2GRAY)
        else:
            return ROIQuality(False, 0.0, ("ROI_INVALID_SHAPE",))
        cfg = self.config
        mean = float(gray.mean())
        contrast = float(gray.std())
        blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        dark = float(np.mean(gray <= int(cfg["dark_pixel_threshold"])))
        bright = float(np.mean(gray >= int(cfg["bright_pixel_threshold"])))
        flags = []
        if blur < float(cfg["min_blur_variance"]): flags.append("ROI_BLURRED")
        if contrast < float(cfg["min_contrast_std"]): flags.append("ROI_LOW_CONTRAST")
        if mean < float(cfg["min_mean_intensity"]): flags.append("ROI_UNDEREXPOSED")
        if mean > float(cfg["max_mean_intensity"]): flags.append("ROI_OVEREXPOSED")
        if dark > float(cfg["max_dark_fraction"]): flags.append("ROI_DARK_CLIPPING")
        if bright > float(cfg["max_bright_fraction"]): flags.append("ROI_BRIGHT_CLIPPING")
        blur_score = self._bounded(blur, float(cfg["min_blur_variance"]) * 0.5,
                                   float(cfg["min_blur_variance"]) * 2.0)
        contrast_score = self._bounded(contrast, float(cfg["min_contrast_std"]) * 0.5,
                                       float(cfg["min_contrast_std"]) * 2.0)
        exposure_score = max(0.0, 1.0 - abs(mean - 127.5) / 127.5)
        clipping_score = max(0.0, 1.0 - dark - bright)
        score = float(0.30 * blur_score + 0.25 * contrast_score +
                      0.25 * exposure_score + 0.20 * clipping_score)
        severe = {"ROI_UNDEREXPOSED", "ROI_OVEREXPOSED", "ROI_DARK_CLIPPING", "ROI_BRIGHT_CLIPPING"}
        valid = score >= float(cfg["min_score"]) and not severe.intersection(flags)
        return ROIQuality(valid, score, tuple(flags), mean, contrast, blur, dark, bright)


class FaceROI:
    """Preserves the deployed 64x64 RGB face-crop contract and adds quality evidence."""

    def __init__(self, width: int, height: int, margin: float = 0.2,
                 quality_config: Optional[dict] = None):
        import cv2
        self.cv2 = cv2
        self.width, self.height, self.margin = width, height, margin
        self.backend = "haar"
        self.mp = None
        self.quality_gate = ROIQualityGate(quality_config)
        self.last_quality = ROIQuality(False, 0.0, ("NO_FACE",))
        try:
            import mediapipe as mp
            self.mp = mp.solutions.face_detection.FaceDetection(
                model_selection=0, min_detection_confidence=0.5
            )
            self.backend = "mediapipe"
        except Exception:
            cascade = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            self.haar = cv2.CascadeClassifier(cascade)
            if self.haar.empty():
                self.backend = "unavailable"

    def extract(self, bgr: np.ndarray) -> tuple[Optional[np.ndarray], tuple[int, int, int, int]]:
        if (bgr is None or not isinstance(bgr, np.ndarray) or bgr.ndim != 3 or
                bgr.size == 0 or bgr.shape[2] != 3):
            self.last_quality = ROIQuality(False, 0.0, ("FRAME_INVALID",))
            return None, (0, 0, 0, 0)
        h, w = bgr.shape[:2]
        box = None
        if self.backend == "mediapipe":
            rgb = self.cv2.cvtColor(bgr, self.cv2.COLOR_BGR2RGB)
            try:
                result = self.mp.process(rgb)
            except Exception:
                self.last_quality = ROIQuality(False, 0.0, ("FACE_DETECT_ERROR",))
                return None, (0, 0, 0, 0)
            if result.detections:
                r = result.detections[0].location_data.relative_bounding_box
                box = (int(r.xmin*w), int(r.ymin*h), int(r.width*w), int(r.height*h))
        elif self.backend == "haar":
            gray = self.cv2.cvtColor(bgr, self.cv2.COLOR_BGR2GRAY)
            faces = self.haar.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
            if len(faces):
                box = tuple(max(faces, key=lambda item: item[2]*item[3]))
        else:
            self.last_quality = ROIQuality(False, 0.0, ("DETECTOR_UNAVAILABLE",))
            return None, (0, 0, 0, 0)
        if box is None:
            self.last_quality = ROIQuality(False, 0.0, ("NO_FACE",))
            return None, (0, 0, 0, 0)
        x, y, bw, bh = box
        if bw <= 0 or bh <= 0:
            self.last_quality = ROIQuality(False, 0.0, ("ROI_INVALID_GEOMETRY",))
            return None, (0, 0, 0, 0)
        mx, my = int(bw*self.margin), int(bh*self.margin)
        x1, y1 = max(0, x-mx), max(0, y-my)
        x2, y2 = min(w, x+bw+mx), min(h, y+bh+my)
        crop = bgr[y1:y2, x1:x2]
        if crop.size == 0:
            self.last_quality = ROIQuality(False, 0.0, ("ROI_EMPTY",))
            return None, (0, 0, 0, 0)
        interpolation = self.cv2.INTER_AREA if crop.shape[0] > self.height else self.cv2.INTER_LINEAR
        crop = self.cv2.resize(crop, (self.width, self.height), interpolation=interpolation)
        rgb = self.cv2.cvtColor(crop, self.cv2.COLOR_BGR2RGB)
        self.last_quality = self.quality_gate.evaluate(rgb)
        return rgb, (x1, y1, x2-x1, y2-y1)

    def close(self) -> None:
        if self.mp is not None:
            self.mp.close()


class CameraWorker:
    """Latest-frame capture with v1.4-style backend selection and reconnection."""

    def __init__(self, cfg: dict, capture_factory=None):
        import cv2
        self.cv2 = cv2
        self.capture_factory = capture_factory or cv2.VideoCapture
        self._custom_capture_factory = capture_factory is not None
        self.cfg = cfg
        self.source = parse_camera_source(cfg.get("source", cfg.get("index", 0)))
        self.stop_event = threading.Event()
        self.latest: queue.Queue[tuple[np.ndarray, int]] = queue.Queue(maxsize=max(1, cfg.get("queue_depth", 1)))
        self.thread: Optional[threading.Thread] = None
        self.error = ""
        self.backend_name = "unknown"
        self.reconnect_count = 0
        self.network_source = isinstance(self.source, str) and self.source.lower().startswith(("http://", "https://", "rtsp://"))

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.error = ""
        self.thread = threading.Thread(target=self._run, name="camera", daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.stop_event.set()
        if self.thread:
            timeout = max(2.0, (self.cfg.get("open_timeout_ms", 3000) + self.cfg.get("read_timeout_ms", 1000)) / 1000.0 + 1.0)
            self.thread.join(timeout=timeout)
            if self.thread.is_alive():
                self.error = "camera shutdown timed out"

    def _candidate_backends(self):
        if isinstance(self.source, int) and sys.platform.startswith("win"):
            return (self.cv2.CAP_DSHOW, self.cv2.CAP_MSMF, self.cv2.CAP_ANY)
        if self.network_source:
            # CAP_ANY may choose a backend which ignores open/read deadlines.
            return (self.cv2.CAP_FFMPEG,)
        return (self.cv2.CAP_ANY,)

    def _make_capture(self, backend):
        if self.network_source and not self._custom_capture_factory:
            return self.capture_factory(self.source, backend, [
                self.cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, max(1, int(self.cfg.get("open_timeout_ms", 3000))),
                self.cv2.CAP_PROP_READ_TIMEOUT_MSEC, max(1, int(self.cfg.get("read_timeout_ms", 1000)))])
        try:
            return self.capture_factory(self.source, backend)
        except TypeError:
            return self.capture_factory(self.source)

    def _open(self):
        for backend in self._candidate_backends():
            cap = self._make_capture(backend)
            if not cap.isOpened():
                cap.release()
                continue
            if isinstance(self.source, int):
                cap.set(self.cv2.CAP_PROP_FOURCC, self.cv2.VideoWriter_fourcc(*"MJPG"))
                cap.set(self.cv2.CAP_PROP_FRAME_WIDTH, self.cfg.get("width", 640))
                cap.set(self.cv2.CAP_PROP_FRAME_HEIGHT, self.cfg.get("height", 480))
                cap.set(self.cv2.CAP_PROP_FPS, self.cfg.get("target_fps", 30))
            cap.set(self.cv2.CAP_PROP_BUFFERSIZE, self.cfg.get("queue_depth", 1))
            try: self.backend_name = cap.getBackendName()
            except (AttributeError, self.cv2.error): self.backend_name = str(backend)
            return cap
        return None

    def _run(self) -> None:
        cap = None
        try:
            cap = self._open()
            if cap is None:
                self.error = "camera unavailable"
                if not self.network_source:
                    return
            failures = 0
            reconnect_after = max(1, int(self.cfg.get("reconnect_after_failures", 20)))
            reconnect_delay = max(0.05, float(self.cfg.get("reconnect_delay_s", 0.5)))
            while not self.stop_event.is_set():
                if cap is None:
                    self.stop_event.wait(reconnect_delay)
                    if self.stop_event.is_set():
                        break
                    cap = self._open()
                    if cap is None:
                        self.error = "camera reconnect failed"
                        continue
                    self.reconnect_count += 1
                    failures = 0
                ok, frame = cap.read()
                if not ok or frame is None or frame.ndim != 3:
                    failures += 1
                    self.error = "camera read failed"
                    if failures >= reconnect_after:
                        cap.release()
                        self.stop_event.wait(reconnect_delay)
                        if self.stop_event.is_set(): break
                        cap = self._open()
                        if cap is None:
                            self.error = "camera reconnect failed"
                            continue
                        self.reconnect_count += 1
                        failures = 0
                    else:
                        self.stop_event.wait(0.01)
                    continue
                failures = 0
                self.error = ""
                item = CapturedFrame(frame, now_us(), time.monotonic())
                try: self.latest.put_nowait(item)
                except queue.Full:
                    try: self.latest.get_nowait()
                    except queue.Empty: pass
                    self.latest.put_nowait(item)
        except Exception as exc:
            self.error = f"camera failure: {exc}"
        finally:
            if cap is not None:
                cap.release()
