from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import json
import hashlib
import queue
import struct
import sys
import time
import zlib
import threading
from collections import deque
from functools import wraps
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np

from app.host_protocol import HostClient, MessageType, decode_json
from app.host_storage import AsyncStorage
from app.vision_pipeline import CameraWorker, FaceROI, ROIQuality
from app.model_bundle import verify_qcfg_manifest


def serialized(method):
    @wraps(method)
    def call(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return call


@dataclass
class DashboardState:
    connection: str = "DISCONNECTED"
    camera_state: str = "STARTING"
    roi_state: str = "NO_FACE"
    active_config: str = "—"
    active_model: str = "—"
    session_id: int = 0
    frame_id: int = 0
    job_id: Optional[int] = None
    predicted_class: str = "—"
    validity: str = "ERROR"
    logits: list[int] = field(default_factory=list)
    probabilities: list[float] = field(default_factory=list)
    score: Optional[float] = None
    level: str = "—"
    confidence: Optional[float] = None
    trend: Optional[float] = None
    fps: float = 0.0
    fpga_latency_ms: Optional[float] = None
    e2e_latency_ms: Optional[float] = None
    roi_quality: Optional[float] = None
    roi_flags: str = ""
    error: str = ""
    trend_history: list[float] = field(default_factory=list)

    def apply_result(self, result: dict, max_points: int = 120) -> None:
        validity = str(result.get("validity", "ERROR")).upper()
        self.validity = validity
        self.job_id = result.get("job_id")
        self.logits = [int(x) for x in result.get("logits", [])]
        self.probabilities = [float(x) for x in result.get("probabilities", [])]
        self.predicted_class = str(result.get("predicted_class", "—"))
        self.fpga_latency_ms = result.get("fpga_latency_ms")
        self.e2e_latency_ms = result.get("e2e_latency_ms")
        if validity != "VALID":
            self.score = self.confidence = self.trend = None
            self.level = "—"
            self.error = str(result.get("error", result.get("reason", validity)))
            return
        self.score = float(result.get("score", 0.0))
        self.level = str(result.get("level", "—"))
        self.confidence = float(result.get("confidence", 0.0))
        self.trend = float(result.get("trend", 0.0))
        self.error = ""
        self.trend_history.append(self.score)
        del self.trend_history[:-max_points]

    def invalidate(self, validity: str, reason: str) -> None:
        self.apply_result({"validity": validity, "error": reason})
        self.fps = 0.0


QCFG_HEADER = struct.Struct("<4sHHIIIIII")


def load_qcfg(path: str | Path) -> tuple[int, bytes]:
    config_path = Path(path)
    blob = config_path.read_bytes()
    if len(blob) < QCFG_HEADER.size:
        raise ValueError(f"truncated accelerator config: {config_path}")
    magic, format_version, desc_bytes, config_version, total_bytes, crc, layers, r0, r1 = QCFG_HEADER.unpack(
        blob[:QCFG_HEADER.size]
    )
    if magic != b"QCFG" or format_version != 1 or desc_bytes != 32 or layers != 4 or (r0, r1) != (0, 0):
        raise ValueError(f"unsupported accelerator config: {config_path}")
    if config_version <= 0 or total_bytes != len(blob):
        raise ValueError(f"invalid accelerator config size/version: {config_path}")
    if (zlib.crc32(blob[QCFG_HEADER.size:]) & 0xFFFFFFFF) != crc:
        raise ValueError(f"accelerator config CRC mismatch: {config_path}")
    return config_version, blob


class HostRuntime:
    def __init__(self, config_path: str | Path, *, camera_source=None,
                 camera_overrides: Optional[dict] = None,
                 board_host: Optional[str] = None, board_port: Optional[int] = None):
        self.config_path = Path(config_path).resolve()
        self.base = self.config_path.parent.parent
        self.cfg = json.loads(self.config_path.read_text(encoding="utf-8"))
        if camera_source is not None:
            self.cfg["camera"]["source"] = camera_source
        if camera_overrides:
            self.cfg["camera"].update(camera_overrides)
        if board_host is not None:
            self.cfg["network"]["board_ip"] = board_host
        if board_port is not None:
            self.cfg["network"]["port"] = int(board_port)
        self.release = json.loads(self._resolve(self.cfg["release_config"]).read_text(encoding="utf-8"))
        self.manifest_path = self._resolve(self.cfg["model_manifest"])
        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self._validate_release_metadata()
        self.state = DashboardState()
        self.state.active_config = f"v{self.release['model']['config_version']}"
        self.state.active_model = f"{self.manifest['model_id']} / {self.manifest['model_version']}"
        self.messages: queue.Queue = queue.Queue(maxsize=256)
        n = self.cfg["network"]
        self.client = HostClient(
            n["board_ip"], n["port"], max_payload=n["max_payload_bytes"],
            connect_timeout=n["connect_timeout_s"], send_timeout=n["command_timeout_s"],
            heartbeat_s=n["heartbeat_s"],
            missed_heartbeats_dead=n["missed_heartbeats_dead"],
            reconnect_backoff=tuple(n["reconnect_backoff_s"]),
            on_message=self._on_message, on_state=self._on_state,
        )
        db_path = self.base / self.cfg["storage"]["path"]
        self.storage = AsyncStorage(db_path, self.cfg["storage"]["queue_depth"])
        self.camera = CameraWorker(self.cfg["camera"])
        c = self.cfg["camera"]
        self.roi = FaceROI(c["roi_width"], c["roi_height"], c["face_margin"],
                           self.cfg.get("vision_quality"))
        self.session_id = 0
        self.config_version = int(self.release["model"]["config_version"])
        self.frame_id = 0
        self.last_result_frame_id = 0
        self.pending_frames: dict[int, int] = {}
        self._config_request_id = 0
        self._start_request_id = 0
        self._stop_request_id = 0
        self._start_after_config = False
        self._disconnect_pending = False
        self.config_loaded = False
        self.preview: Optional[np.ndarray] = None
        self.inference_roi: Optional[np.ndarray] = None
        self.roi_geometry = (0, 0, 0, 0)
        self._storage_started = False
        self._client_started = False
        self._camera_started = False
        self.started = False
        self._init_control()

    def _init_control(self) -> None:
        self._lock = threading.RLock()
        self._worker_stop = threading.Event()
        self._worker = None
        self._deadlines = {}
        self._last_valid_at = None
        self._valid_times = deque()
        self._message_overflow = False
        self._capture_times = {}
        self._roi_worker = None
        self._roi_results = queue.Queue(maxsize=1)
        self._roi_generation = 0

    def _start_worker(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        self._worker_stop.clear()
        if not self._roi_worker or not self._roi_worker.is_alive():
            self._roi_worker = threading.Thread(target=self._run_roi, name="host-roi", daemon=True)
            self._roi_worker.start()
        self._worker = threading.Thread(target=self._run_pipeline, name="host-pipeline", daemon=True)
        self._worker.start()

    def _run_roi(self) -> None:
        while not self._worker_stop.is_set():
            try:
                captured = self.camera.latest.get(timeout=.05)
            except queue.Empty:
                continue
            generation = self._roi_generation
            frame, ts = captured
            captured_at = getattr(captured, "monotonic_s", time.monotonic())
            try:
                rgb, geometry = self.roi.extract(frame)
                quality = self.roi.last_quality
            except Exception as exc:
                rgb, geometry = None, (0, 0, 0, 0)
                quality = ROIQuality(False, 0.0, (f"ROI_ERROR: {exc}",))
            with self._lock:
                if generation != self._roi_generation or self._worker_stop.is_set():
                    continue
                item = frame, ts, captured_at, rgb, geometry, quality
                try: self._roi_results.put_nowait(item)
                except queue.Full:
                    try: self._roi_results.get_nowait()
                    except queue.Empty: pass
                    self._roi_results.put_nowait(item)

    def _run_pipeline(self) -> None:
        while not self._worker_stop.is_set():
            try:
                self.pump()
            except Exception as exc:
                with self._lock:
                    self.state.invalidate("ERROR", f"Pipeline failed: {exc}")
                self.client.request_reconnect()
                return
            self._worker_stop.wait(0.005)

    def _track_command(self, name: str) -> None:
        self._deadlines[name] = time.monotonic() + float(
            self.cfg.get("network", {}).get(f"{name}_timeout_s",
                self.cfg.get("network", {}).get("command_timeout_s", 2.0)))

    def _watchdogs(self) -> None:
        now = time.monotonic()
        expired = [name for name, deadline in self._deadlines.items() if now >= deadline]
        if expired or self._message_overflow:
            reason = "Command timeout: " + ", ".join(expired) if expired else "Host message queue overflow"
            if self.session_id:
                self.storage.end_session(self.session_id, complete=False)
            self.config_loaded = False
            self._clear_session()
            self.state.invalidate("ERROR", reason)
            self.storage.add_event(None, "ERROR", "HOST_RECONNECT", {"reason": reason})
            self.client.request_reconnect()
            self._message_overflow = False
            while not self.messages.empty():
                try: self.messages.get_nowait()
                except queue.Empty: break
        stale_ms = float(self.cfg.get("temporal_display", {}).get("stale_after_ms", 500))
        if (self.state.validity == "VALID" and self._last_valid_at is not None and
                now - self._last_valid_at >= stale_ms / 1000):
            self.state.invalidate("STALE", "No fresh valid result")
        while self._valid_times and now - self._valid_times[0] > 1.0:
            self._valid_times.popleft()
        self.state.fps = float(len(self._valid_times)) if self.state.validity == "VALID" else 0.0
        storage_error = getattr(self.storage, "last_error", None)
        dropped = getattr(self.storage, "dropped_writes", 0)
        if storage_error or dropped:
            self.state.error = f"History storage failed: {storage_error or str(dropped) + ' dropped writes'}"

    def _resolve(self, value: str | Path) -> Path:
        path = Path(value)
        return path.resolve() if path.is_absolute() else (self.base / path).resolve()

    @property
    def network_started(self) -> bool:
        return self._client_started

    @property
    def camera_running(self) -> bool:
        return bool(self._camera_started and self.camera.thread and self.camera.thread.is_alive())

    @property
    def config_loading(self) -> bool:
        return bool(self._config_request_id)

    @property
    def session_starting(self) -> bool:
        return bool(self._start_request_id or self._start_after_config)

    def _validate_release_metadata(self) -> None:
        protocol = self.release["protocol"]
        if (protocol["magic"], protocol["major"], protocol["minor"], protocol["header_bytes"]) != (
                "ZQNN", 1, 0, 64):
            raise ValueError("release protocol metadata does not match ZQNN v1")
        camera = self.cfg["camera"]
        expected_shape = [camera["roi_height"], camera["roi_width"], camera["roi_channels"]]
        model_input = self.manifest["input"]
        if (model_input["shape"] != expected_shape or model_input["dtype"] != "uint8" or
                model_input["pixel_format"] != "RGB" or model_input["layout"] != "HWC"):
            raise ValueError("model manifest input does not match the deployed RGB U8/HWC ROI contract")
        if self.manifest["classes"] != ["alert", "low_vigilant", "drowsy"]:
            raise ValueError("model manifest class order does not match the application contract")
        weights = (self.manifest_path.parent / self.manifest["weights_file"]).read_bytes()
        if hashlib.sha256(weights).hexdigest() != self.manifest["weights_sha256"]:
            raise ValueError("model weights SHA256 does not match the active manifest")

    def start(self) -> None:
        """Start the legacy all-in-one live path."""
        self.connect()
        self.start_camera()

    @serialized
    def connect(self) -> bool:
        """Start persistence and the production HostClient connection manager."""
        if not self._storage_started:
            self.storage.start()
            self._storage_started = True
        if not self._client_started:
            self.client.set_session(0)
            self.client.start()
            self._client_started = True
        self.started = True
        self._start_worker()
        return True

    @serialized
    def start_camera(self) -> bool:
        """Start the existing camera worker without changing the inference path."""
        if self._camera_started and self.camera.thread and self.camera.thread.is_alive():
            return True
        self.camera.error = ""
        self.camera.start()
        self._camera_started = True
        self.started = True
        self._start_worker()
        return True

    @serialized
    def stop_camera(self) -> None:
        """Release the selected camera without closing unrelated live resources."""
        if not self._camera_started:
            return
        self._roi_generation += 1
        self.state.invalidate("STALE", "Camera stopped")
        while not self._roi_results.empty():
            try: self._roi_results.get_nowait()
            except queue.Empty: break
        self.camera.close()
        self._camera_started = False
        while True:
            try:
                self.camera.latest.get_nowait()
            except queue.Empty:
                break
        self.state.camera_state = "STOPPED"
        self.state.invalidate("STALE", "Camera stopped")

    def stop(self) -> None:
        self._worker_stop.set()
        if self._worker:
            self._worker.join(timeout=5.0)
            if self._worker.is_alive():
                raise RuntimeError("Host pipeline did not stop; resources remain owned by worker")
        if self._roi_worker:
            self._roi_worker.join(timeout=5.0)
            if self._roi_worker.is_alive():
                raise RuntimeError("ROI worker did not stop; detector remains owned by worker")
        if self.session_id:
            self.storage.end_session(self.session_id, complete=False)
        if self._camera_started:
            self.camera.close()
        self.roi.close()
        if self._client_started:
            self.client.close()
        if self._storage_started:
            saved = self.storage.flush()
            closed = self.storage.close()
            if not saved or not closed:
                self.state.error = f"History not fully saved: {self.storage.last_error or 'dropped writes'}"
        self.started = False

    @serialized
    def load_config(self, *, start_after: bool = False) -> bool:
        """Validate and send QCFG through HostClient, optionally chaining START."""
        if not self.client.connected:
            self.state.error = "Cannot load config: board is disconnected"
            return False
        if self.session_id or self._start_request_id:
            self.state.error = "Cannot load config while a session is active or starting"
            return False
        if self._config_request_id:
            self._start_after_config = self._start_after_config or start_after
            return True
        try:
            self.config_version, config_blob = load_qcfg(self._resolve(self.cfg["accelerator_config"]))
            expected = int(self.release["model"]["config_version"])
            if self.config_version != expected:
                raise ValueError(f"QCFG version {self.config_version} does not match release version {expected}")
            verify_qcfg_manifest(self.manifest_path, config_blob, self.config_version)
            self._config_request_id = self.client.send_binary(
                MessageType.CONFIG_SET, config_blob, config_version=self.config_version, priority=0,
            )
            self._start_after_config = start_after
            self.config_loaded = False
            self._track_command("config")
        except (OSError, KeyError, ValueError, RuntimeError) as exc:
            self.state.error = f"Config load failed: {exc}"
            self._config_request_id = 0
            self._start_after_config = False
            return False
        self.state.validity = "STALE"
        self.state.error = "Waiting for ARM CONFIG_RESPONSE"
        return True

    @serialized
    def start_session(self) -> bool:
        if not self.client.connected:
            self.state.error = "Cannot start: board is disconnected"
            return False
        if self.session_id or self._start_request_id:
            self.state.error = "A session is already active or starting"
            return False
        if self._config_request_id:
            self._start_after_config = True
            self.state.error = "Waiting for ARM CONFIG_RESPONSE"
            return True
        if self.config_loaded:
            try:
                self._start_request_id = self.client.send_json(
                    MessageType.START_REQUEST, {"config_version": self.config_version}, priority=0,
                )
                self._track_command("start")
            except (OSError, RuntimeError) as exc:
                self.state.error = f"Start failed: {exc}"
                return False
            self.state.validity = "STALE"
            self.state.error = "Waiting for ARM START_ACCEPTED"
            return True
        return self.load_config(start_after=True)

    @serialized
    def stop_session(self) -> bool:
        if not self.client.connected or not self.session_id:
            self.state.error = "Cannot stop: no connected active session"
            return False
        try:
            if self._stop_request_id:
                return True
            self._stop_request_id = self.client.send_json(MessageType.STOP_REQUEST, {}, priority=0)
            self._track_command("stop")
            self.state.invalidate("STALE", "Stopping session")
        except (OSError, RuntimeError) as exc:
            self.state.error = f"Stop failed: {exc}"
            return False
        return True

    @serialized
    def pump(self) -> None:
        # GUI repaint never drives acquisition or inference once the worker starts.
        if self._worker and self._worker.is_alive() and threading.current_thread() is not self._worker:
            return
        if self._disconnect_pending:
            self._disconnect_pending = False
            self.config_loaded = False
            if self.session_id:
                self.storage.end_session(self.session_id, complete=False)
            self._clear_session()
        self._watchdogs()
        while True:
            try: msg = self.messages.get_nowait()
            except queue.Empty: break
            try:
                self._process_message(msg)
            except (OSError, KeyError, TypeError, ValueError) as exc:
                self.state.invalidate("ERROR", f"Protocol message error: {exc}")
                self.storage.add_event(self.session_id or None, "ERROR", "host_protocol", {"error": str(exc)})
        self.state.camera_state = self.camera.error or (
            f"READY ({self.camera.backend_name})" if self.camera.thread and self.camera.thread.is_alive() else "STOPPED"
        )
        try:
            if self._roi_worker and self._roi_worker.is_alive():
                frame, ts, captured_at, rgb, geom, quality = self._roi_results.get_nowait()
            else:
                captured = self.camera.latest.get_nowait()
                frame, ts = captured
                captured_at = getattr(captured, "monotonic_s", time.monotonic())
                rgb, geom = self.roi.extract(frame)
                quality = self.roi.last_quality
        except queue.Empty:
            frame = None
        if frame is not None:
            self.preview = frame
            self.roi_geometry = geom
            self.state.roi_quality = quality.score
            self.state.roi_flags = " | ".join(quality.flags)
            self.state.roi_state = "VALID" if quality.valid else (quality.flags[0] if quality.flags else "INVALID")
            reject_low_quality = bool(self.cfg.get("vision_quality", {}).get("reject_invalid", True))
            self.inference_roi = (
                rgb.copy() if rgb is not None and (quality.valid or not reject_low_quality) else None
            )
            if (rgb is not None and (quality.valid or not reject_low_quality) and
                    self.client.connected and self.session_id and not self._stop_request_id):
                next_frame_id = self.frame_id + 1
                try:
                    self.client.queue_visual(
                        rgb.tobytes(), frame_id=next_frame_id, config_version=self.config_version,
                        width=rgb.shape[1], height=rgb.shape[0], channels=rgb.shape[2],
                        roi_geometry=geom, capture_timestamp_us=ts,
                    )
                    self.frame_id = next_frame_id
                    self.state.frame_id = next_frame_id
                    self.pending_frames[next_frame_id] = ts
                    self._capture_times[next_frame_id] = captured_at
                    while len(self.pending_frames) > 128:
                        expired_frame = next(iter(self.pending_frames))
                        self.pending_frames.pop(expired_frame)
                        self._capture_times.pop(expired_frame, None)
                except (OSError, ValueError, RuntimeError) as exc:
                    self.state.error = f"Frame queue failed: {exc}"
            elif self.session_id and (rgb is None or (reject_low_quality and not quality.valid)):
                self.state.apply_result({
                    "validity": "INVALID",
                    "error": ",".join(quality.flags) or "ROI_REJECTED",
                }, self.cfg["ui"]["trend_points"])
        self._watchdogs()

    def _process_message(self, msg) -> None:
        mt = msg.header.message_type
        if mt == MessageType.START_ACCEPTED:
            body = decode_json(msg)
            if not self._start_request_id or msg.header.request_id != self._start_request_id:
                self.client.set_session(self.session_id)
                return
            version = msg.header.config_version or int(body.get("config_version", 0))
            if not msg.header.session_id or version != self.config_version:
                self.client.set_session(0)
                raise ValueError("START_ACCEPTED session/config mismatch")
            self.session_id = msg.header.session_id
            self.client.set_session(self.session_id)
            self._deadlines.pop("start", None)
            self.frame_id = self.last_result_frame_id = 0
            self.pending_frames.clear()
            self.state.session_id = self.session_id
            self.state.frame_id = 0
            self.state.active_config = f"v{self.config_version}"
            self.state.error = ""
            self._start_request_id = 0
            self.storage.start_session(self.session_id, self.config_version, msg.header.timestamp_us)
        elif mt == MessageType.CONFIG_RESPONSE:
            body = decode_json(msg)
            if not self._config_request_id or msg.header.request_id != self._config_request_id:
                return
            self._config_request_id = 0
            self._deadlines.pop("config", None)
            if body.get("accepted") is False:
                self.config_loaded = False
                self._start_after_config = False
                self.state.validity = "ERROR"
                self.state.error = str(body.get("reason", "CONFIG_REJECTED"))
            else:
                if (msg.header.config_version or int(body.get("config_version", 0))) != self.config_version:
                    raise ValueError("CONFIG_RESPONSE version mismatch")
                self.config_loaded = True
                self.state.error = ""
                if self._start_after_config:
                    self._start_after_config = False
                    self._start_request_id = self.client.send_json(
                        MessageType.START_REQUEST, {"config_version": self.config_version}, priority=0,
                    )
                    self._track_command("start")
                    self.state.error = "Waiting for ARM START_ACCEPTED"
        elif mt == MessageType.START_REJECTED:
            body = decode_json(msg)
            if msg.header.request_id == self._start_request_id:
                self._start_request_id = 0
                self._deadlines.pop("start", None)
                self.state.validity = "ERROR"
                self.state.error = str(body.get("reason", "START_REJECTED"))
        elif mt == MessageType.STOP_COMPLETED:
            if (self.session_id and msg.header.session_id == self.session_id and
                    self._stop_request_id and msg.header.request_id == self._stop_request_id):
                self.storage.end_session(self.session_id, complete=True, ended_us=msg.header.timestamp_us)
                self._clear_session()
        elif mt == MessageType.STOP_FAILED:
            body = decode_json(msg)
            if self._stop_request_id and msg.header.request_id == self._stop_request_id:
                self.state.error = str(body.get("reason", "STOP_FAILED"))
                self._stop_request_id = 0
                self._deadlines.pop("stop", None)
                self.state.invalidate("ERROR", self.state.error)
                self.client.request_reconnect()
        elif mt == MessageType.SESSION_STATE:
            body = decode_json(msg)
            if str(body.get("state", "")).upper() in ("RECOVERING", "ERROR", "IDLE", "READY") and self.session_id:
                self.storage.end_session(self.session_id, complete=False)
                self._clear_session()
                self.state.invalidate("ERROR" if body.get("state") == "ERROR" else "STALE",
                                      f"ARM session ended: {body.get('state')}")
        elif mt in (MessageType.APPLICATION_RESULT, MessageType.RESULT_INVALID, MessageType.FRAME_REJECTED):
            if msg.header.session_id != self.session_id or not self.session_id:
                return
            self._process_result(msg)
        elif mt in (MessageType.PROTOCOL_ERROR, MessageType.WARNING_EVENT, MessageType.ERROR_EVENT):
            if msg.header.session_id and msg.header.session_id != self.session_id:
                return
            body = decode_json(msg)
            severity = "WARNING" if mt == MessageType.WARNING_EVENT else "ERROR"
            event_name = MessageType(mt).name
            self.state.error = str(body.get("error", body.get("reason", event_name)))
            if severity == "ERROR":
                self.state.invalidate("ERROR", self.state.error)
            self.storage.add_event(msg.header.session_id or None, severity, event_name, body)

    def _process_result(self, msg) -> None:
        if (not self.session_id or msg.header.session_id != self.session_id or
                msg.header.config_version != self.config_version):
            raise ValueError("result session/config mismatch")
        if not msg.header.frame_id or msg.header.frame_id > self.frame_id:
            raise ValueError("result frame_id was not sent by this session")
        body = decode_json(msg)
        validity = str(body.get("validity", "ERROR")).upper()
        if msg.header.frame_id < self.last_result_frame_id or (
                msg.header.frame_id == self.last_result_frame_id and validity != "STALE"):
            raise ValueError("stale or duplicate result frame_id")
        if "error" not in body and "reason" in body:
            body["error"] = body["reason"]
        if "logits" in body and len(body["logits"]) != len(self.manifest["classes"]):
            raise ValueError("result logits length does not match model classes")
        if "probabilities" in body:
            probabilities = np.asarray(body["probabilities"], dtype=np.float64)
            if (probabilities.shape != (len(self.manifest["classes"]),) or
                    not np.all(np.isfinite(probabilities)) or np.any(probabilities < 0.0)):
                raise ValueError("invalid result probabilities")
        if "class_id" in body:
            class_id = int(body["class_id"])
            if class_id not in range(len(self.manifest["classes"])):
                raise ValueError("result class_id outside model classes")
            body["predicted_class"] = self.manifest["classes"][class_id]
        received_us = time.time_ns() // 1000
        captured_us = self.pending_frames.pop(msg.header.frame_id, None)
        captured_at = self._capture_times.pop(msg.header.frame_id, None)
        if captured_us is not None and body.get("e2e_latency_ms") is None:
            body["e2e_latency_ms"] = max(0.0, (time.monotonic() - captured_at) * 1000.0) if captured_at is not None else max(0.0, (received_us - captured_us) / 1000.0)
        if validity == "VALID" and captured_at is not None and time.monotonic() - captured_at >= float(self.cfg.get("temporal_display", {}).get("stale_after_ms", 500)) / 1000:
            validity = body["validity"] = "STALE"
            body["error"] = "CAPTURE_TOO_OLD"
        self.state.apply_result(body, self.cfg["ui"]["trend_points"])
        if validity == "VALID":
            self._last_valid_at = time.monotonic()
            self._valid_times.append(self._last_valid_at)
        if msg.header.frame_id == self.last_result_frame_id:
            self.storage.add_event(self.session_id, "INFO", "TEMPORAL_STALE", body, received_us)
            return
        self.last_result_frame_id = msg.header.frame_id
        for frame_id in [x for x in self.pending_frames if x <= msg.header.frame_id]:
            self.pending_frames.pop(frame_id, None)
            self._capture_times.pop(frame_id, None)
        self.storage.add_sample(
            msg.header.session_id, msg.header.frame_id, msg.header.timestamp_us, body,
            config_version=self.config_version, capture_timestamp_us=captured_us,
            received_timestamp_us=received_us,
        )

    def _clear_session(self) -> None:
        self.session_id = 0
        self.frame_id = 0
        self.last_result_frame_id = 0
        self.pending_frames.clear()
        self._capture_times.clear()
        self._config_request_id = self._start_request_id = self._stop_request_id = 0
        self._start_after_config = False
        self._deadlines.clear()
        self._last_valid_at = None
        self._valid_times.clear()
        self.client.set_session(0)
        self.state.session_id = 0
        self.state.frame_id = 0
        self.state.invalidate("STALE", "Session ended")

    def _on_message(self, msg) -> None:
        try: self.messages.put_nowait(msg)
        except queue.Full:
            self._message_overflow = True

    def _on_state(self, state: str) -> None:
        self.state.connection = state
        if state.startswith("DISCONNECTED"):
            self._disconnect_pending = True
            with self._lock:
                self.state.invalidate("ERROR", state)
                while not self.messages.empty():
                    try: self.messages.get_nowait()
                    except queue.Empty: break


def run_gui(config_path: str) -> None:
    import tkinter as tk
    from PIL import Image, ImageTk

    runtime = HostRuntime(config_path)
    runtime.start()
    root = tk.Tk(); root.title("Zynq QNN Host")
    video = tk.Label(root)
    labels = {}
    keys = ["connection", "camera_state", "roi_state", "active_config", "active_model",
            "session_id", "frame_id", "job_id", "validity", "predicted_class", "logits", "probabilities",
            "score", "level", "confidence", "trend", "fps", "roi_quality", "roi_flags",
            "fpga_latency_ms", "e2e_latency_ms", "error"]
    video.grid(row=0, column=0, rowspan=len(keys), padx=8, pady=8)
    for row, key in enumerate(keys):
        tk.Label(root, text=key.replace("_", " ").title()+":", anchor="e", width=18).grid(row=row, column=1, sticky="e")
        labels[key] = tk.Label(root, text="—", anchor="w", width=28)
        labels[key].grid(row=row, column=2, sticky="w")
    controls_row = len(keys)
    canvas = tk.Canvas(root, width=380, height=120, bg="white")
    canvas.grid(row=controls_row, column=0, columnspan=3, padx=8, pady=8)
    tk.Button(root, text="START", command=runtime.start_session).grid(row=controls_row + 1, column=1)
    tk.Button(root, text="STOP", command=runtime.stop_session).grid(row=controls_row + 1, column=2)

    def tick():
        runtime.pump()
        if runtime.preview is not None:
            import cv2
            rgb = cv2.cvtColor(runtime.preview, cv2.COLOR_BGR2RGB)
            im = Image.fromarray(rgb); im.thumbnail((640, 420))
            photo = ImageTk.PhotoImage(im); video.configure(image=photo); video.image = photo
        for key, lab in labels.items():
            value = getattr(runtime.state, key)
            lab.configure(text="—" if value is None else (f"{value:.2f}" if isinstance(value, float) else str(value)))
        points = runtime.state.trend_history
        canvas.delete("all")
        if len(points) > 1:
            w, h = 380, 120; lo, hi = min(points), max(points); span = max(hi-lo, 1e-6)
            xy = []
            for i, v in enumerate(points):
                xy += [i*(w-10)/(len(points)-1)+5, h-5-(v-lo)*(h-10)/span]
            canvas.create_line(*xy, width=2)
        root.after(runtime.cfg["ui"]["refresh_ms"], tick)

    def close():
        runtime.stop(); root.destroy()
    root.protocol("WM_DELETE_WINDOW", close)
    tick(); root.mainloop()


if __name__ == "__main__":
    config = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).parents[1] / "config" / "project_config.json")
    run_gui(config)
