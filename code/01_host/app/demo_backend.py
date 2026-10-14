from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Protocol

import cv2
import numpy as np

from app.vision_pipeline import FaceROI, ROIQuality


DEMO_LOGITS = (0, 3, -2)


class ROIExtractor(Protocol):
    last_quality: ROIQuality

    def extract(self, bgr: np.ndarray) -> tuple[Optional[np.ndarray], tuple[int, int, int, int]]: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class DemoImage:
    image_bgr: np.ndarray
    roi_rgb: Optional[np.ndarray]
    bbox: tuple[int, int, int, int]
    quality: ROIQuality
    path: Optional[Path] = None

    @property
    def has_face(self) -> bool:
        return self.roi_rgb is not None


def softmax(logits: tuple[int, ...] | list[int] | np.ndarray) -> list[float]:
    values = np.asarray(logits, dtype=np.float64)
    if values.ndim != 1 or values.size == 0 or not np.all(np.isfinite(values)):
        raise ValueError("logits must be a finite one-dimensional vector")
    shifted = values - np.max(values)
    exponentials = np.exp(shifted)
    return (exponentials / exponentials.sum()).tolist()


class DemoBackend:
    """Still/live-frame adapter around the deployed FaceROI preprocessing contract."""

    def __init__(self, camera_config: dict, quality_config: Optional[dict] = None,
                 roi_extractor: Optional[ROIExtractor] = None):
        self._owns_roi = roi_extractor is None
        self.roi = roi_extractor or FaceROI(
            int(camera_config["roi_width"]),
            int(camera_config["roi_height"]),
            float(camera_config.get("face_margin", 0.2)),
            quality_config,
        )
        self.current: Optional[DemoImage] = None
        self.frame_id = 0

    def load_image(self, path: str | Path) -> DemoImage:
        image_path = Path(path).expanduser().resolve()
        image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
        if image is None or image.ndim != 3 or image.shape[2] != 3:
            raise ValueError(f"Unable to read a JPG/PNG image: {image_path}")
        return self.process_image(image, image_path)

    def process_image(self, image_bgr: np.ndarray, path: Optional[Path] = None) -> DemoImage:
        if (image_bgr is None or not isinstance(image_bgr, np.ndarray) or image_bgr.ndim != 3 or
                image_bgr.size == 0 or image_bgr.shape[2] != 3):
            raise ValueError("Demo image must be a non-empty BGR image")
        roi_rgb, bbox = self.roi.extract(image_bgr)
        self.current = DemoImage(
            image_bgr=image_bgr.copy(),
            roi_rgb=None if roi_rgb is None else roi_rgb.copy(),
            bbox=bbox,
            quality=self.roi.last_quality,
            path=path,
        )
        return self.current

    def generate_result(self) -> dict:
        if self.current is None:
            raise RuntimeError("Load a demo image first")
        if not self.current.has_face:
            raise RuntimeError("NO FACE DETECTED")
        self.frame_id += 1
        probabilities = softmax(DEMO_LOGITS)
        class_id = int(np.argmax(probabilities))
        return {
            "source": "demo",
            "simulated": True,
            "validity": "VALID",
            "frame_id": self.frame_id,
            "job_id": self.frame_id,
            "logits": list(DEMO_LOGITS),
            "probabilities": probabilities,
            "class_id": class_id,
            "predicted_class": "low_vigilant",
            "raw_class": "low_vigilant",
            "temporal_state": "LOW VIGILANT",
            "level": "LOW VIGILANT",
            "score": probabilities[class_id] * 100.0,
            "confidence": probabilities[class_id],
            "trend": 0.0,
            "fpga_latency_ms": 8.4,
            "e2e_latency_ms": 42.0,
            "inference_per_s": 23.8,
            "dropped_frames": 0,
            "timeout_count": 0,
            "reconnect_count": 0,
        }

    def reset(self) -> None:
        self.current = None
        self.frame_id = 0

    def close(self) -> None:
        if self._owns_roi:
            self.roi.close()
