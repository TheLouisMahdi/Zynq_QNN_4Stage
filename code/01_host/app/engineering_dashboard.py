from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import json
import queue
import re
import sys
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import cv2
import numpy as np
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.demo_backend import DemoBackend
from app.host_app import DashboardState, HostRuntime


CLASS_LABELS = ("Alert", "Low Vigilant", "Drowsy")


@dataclass(frozen=True)
class SessionOptions:
    mode: str
    source: str
    camera_source: int | str | None = None
    camera_width: int = 640
    camera_height: int = 480
    camera_fps: int = 30
    board_host: Optional[str] = None
    board_port: Optional[int] = None
    image_path: Optional[Path] = None

    @property
    def label(self) -> str:
        if self.mode == "live":
            source = f"CAMERA {self.camera_source}" if isinstance(self.camera_source, int) else "NETWORK CAMERA"
            return f"LIVE / FPGA / {source}"
        if self.source == "image":
            return "DEMO / IMAGE / SIMULATED"
        if self.source == "http_camera":
            return "DEMO / HTTP CAMERA / SIMULATED"
        return f"DEMO / WEBCAM / CAMERA {self.camera_source} / SIMULATED"


def build_http_camera_url(host: str, port: int | str, path: str = "") -> str:
    host = str(host).strip()
    if (not host or re.search(r"\s", host) or "://" in host or "/" in host or
            host.startswith(".") or host.endswith(".")):
        raise ValueError("Enter a valid HTTP camera IP address or host name")
    try:
        port_number = int(port)
    except (TypeError, ValueError) as exc:
        raise ValueError("HTTP camera port must be a number") from exc
    if port_number not in range(1, 65536):
        raise ValueError("HTTP camera port must be between 1 and 65535")
    raw_parts = [part for part in str(path).strip().replace("\\", "/").split("/") if part and part != "."]
    if ".." in raw_parts:
        raise ValueError("HTTP camera path cannot contain '..'")
    normalized = quote("/".join(raw_parts), safe="/?=&%:@+._~-")
    return f"http://{host}:{port_number}/{normalized}" if normalized else f"http://{host}:{port_number}/"


def discover_local_cameras(capture_factory=None, max_index: int = 9,
                           should_stop=None) -> list[int]:
    """Probe only camera indices 0..9 and release every temporary capture."""
    factory = capture_factory or cv2.VideoCapture
    upper = min(max(int(max_index), 0), 9)
    available: list[int] = []
    for index in range(upper + 1):
        if should_stop and should_stop():
            break
        capture = None
        try:
            capture = factory(index)
            if capture is not None and capture.isOpened():
                ok, frame = capture.read()
                if ok and frame is not None and getattr(frame, "size", 0):
                    available.append(index)
        except (OSError, cv2.error):
            pass
        finally:
            if capture is not None:
                capture.release()
    return available


class CameraDiscoveryThread(QThread):
    cameras_ready = Signal(list)

    def run(self) -> None:
        cameras = discover_local_cameras(
            max_index=9, should_stop=self.isInterruptionRequested
        )
        self.cameras_ready.emit(cameras)


@dataclass(frozen=True)
class ResultView:
    probabilities: tuple[float, float, float]
    logits: tuple[int, int, int]
    raw_class: str
    temporal_state: str
    validity: str
    source: str
    simulated: bool


def build_result_view(result: dict) -> ResultView:
    """Normalize the one result shape used by both live and demo rendering."""
    probabilities = tuple(float(value) for value in result.get("probabilities", ()))
    logits = tuple(int(value) for value in result.get("logits", ()))
    if len(probabilities) != 3 or len(logits) != 3:
        raise ValueError("result must contain three probabilities and three logits")
    if (not all(np.isfinite(probabilities)) or any(value < 0.0 for value in probabilities) or
            not np.isclose(sum(probabilities), 1.0, atol=1e-3)):
        raise ValueError("result probabilities are invalid")
    source = str(result.get("source", "live")).lower()
    simulated = bool(result.get("simulated", False))
    if simulated and source != "demo":
        raise ValueError("simulated results must identify source=demo")
    return ResultView(
        probabilities=probabilities,
        logits=logits,
        raw_class=str(result.get("raw_class", result.get("predicted_class", "—"))),
        temporal_state=str(result.get("temporal_state", result.get("level", "—"))),
        validity=str(result.get("validity", "ERROR")).upper(),
        source=source,
        simulated=simulated,
    )


def live_result_from_state(state: DashboardState) -> dict:
    return {
        "source": "live",
        "simulated": False,
        "validity": state.validity,
        "job_id": state.job_id,
        "frame_id": state.frame_id,
        "logits": list(state.logits),
        "probabilities": list(state.probabilities),
        "predicted_class": state.predicted_class,
        "raw_class": state.predicted_class,
        "level": state.level,
        "temporal_state": state.level,
        "fpga_latency_ms": state.fpga_latency_ms,
        "e2e_latency_ms": state.e2e_latency_ms,
    }


class ImagePanel(QLabel):
    def __init__(self, placeholder: str, parent: Optional[QWidget] = None):
        super().__init__(placeholder, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(520, 330)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setStyleSheet("background:#101318; border:1px solid #303640; color:#7f8996;")
        self._rgb: Optional[np.ndarray] = None
        self._bbox = (0, 0, 0, 0)

    def set_image(self, image: Optional[np.ndarray], *, color_order: str = "BGR",
                  bbox: tuple[int, int, int, int] = (0, 0, 0, 0)) -> None:
        if image is None:
            self._rgb = None
            self._bbox = (0, 0, 0, 0)
            self.clear()
            self.setText("NO IMAGE")
            return
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB) if color_order == "BGR" else image
        self._rgb = np.ascontiguousarray(rgb).copy()
        self._bbox = bbox
        self._render()

    def _render(self) -> None:
        if self._rgb is None:
            return
        height, width = self._rgb.shape[:2]
        qimage = QImage(self._rgb.data, width, height, self._rgb.strides[0], QImage.Format.Format_RGB888).copy()
        pixmap = QPixmap.fromImage(qimage)
        x, y, box_w, box_h = self._bbox
        if box_w > 0 and box_h > 0:
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor("#45b97c"), max(2, width // 320)))
            painter.drawRect(x, y, box_w, box_h)
            painter.end()
        self.setPixmap(pixmap.scaled(
            max(1, self.width() - 12), max(1, self.height() - 12),
            Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation,
        ))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._render()


class StatusPill(QLabel):
    COLORS = {
        "DISCONNECTED": ("#737d89", "#20252c"),
        "CONNECTING": ("#d7a94a", "#332b1d"),
        "READY": ("#66c98d", "#193126"),
        "RUNNING": ("#66c98d", "#193126"),
        "ERROR": ("#ef767a", "#3b2024"),
        "SIMULATED": ("#76a9e8", "#1c2b3d"),
    }

    def __init__(self, name: str):
        super().__init__()
        self.name = name
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumWidth(92)
        self.set_state("DISCONNECTED")

    def set_state(self, state: str) -> None:
        normalized = state if state in self.COLORS else "ERROR"
        foreground, background = self.COLORS[normalized]
        self.setText(f"{self.name}\n{normalized}")
        self.setStyleSheet(
            f"padding:5px 9px; border-radius:5px; background:{background}; color:{foreground};"
            f"border:1px solid {foreground}; font-size:10px; font-weight:600;"
        )


def _card(title: str) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(14, 12, 14, 14)
    layout.setSpacing(9)
    heading = QLabel(title)
    heading.setObjectName("sectionHeading")
    layout.addWidget(heading)
    return frame, layout


class SessionStartupWindow(QMainWindow):
    session_requested = Signal(object)

    def __init__(self, config_path: str | Path, *, auto_discover: bool = False):
        super().__init__()
        self.config_path = Path(config_path).resolve()
        self.config = json.loads(self.config_path.read_text(encoding="utf-8"))
        self._discovery: Optional[CameraDiscoveryThread] = None
        self.setWindowTitle("Zynq QNN — Start Session")
        self.setFixedSize(720, 720)
        self._build_ui()
        self._apply_state()
        if auto_discover:
            QTimer.singleShot(0, self.refresh_cameras)

    def _build_ui(self) -> None:
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.setSpacing(14)
        self.setCentralWidget(root)

        title = QLabel("ZYNQ QNN — START SESSION")
        title.setObjectName("title")
        outer.addWidget(title)
        subtitle = QLabel("Select an input source and execution mode. No stream or board connection starts until Start Session.")
        subtitle.setWordWrap(True)
        subtitle.setObjectName("muted")
        outer.addWidget(subtitle)

        mode_card, mode_layout = _card("A. MODE")
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("LIVE / FPGA", "live")
        self.mode_combo.addItem("DEMO / WEBCAM", "demo_camera")
        self.mode_combo.addItem("DEMO / IMAGE", "demo_image")
        self.mode_combo.currentIndexChanged.connect(self._apply_state)
        mode_layout.addWidget(self.mode_combo)
        outer.addWidget(mode_card)

        source_card, source_layout = _card("B. CAMERA SOURCE")
        source_grid = QGridLayout()
        source_grid.addWidget(QLabel("SOURCE TYPE"), 0, 0)
        self.source_combo = QComboBox()
        self.source_combo.addItem("Local camera", "local_camera")
        self.source_combo.addItem("HTTP / IP camera", "http_camera")
        self.source_combo.currentIndexChanged.connect(self._apply_state)
        source_grid.addWidget(self.source_combo, 0, 1, 1, 2)
        source_grid.addWidget(QLabel("LOCAL CAMERA"), 1, 0)
        self.camera_combo = QComboBox()
        configured_source = self.config["camera"].get("source", self.config["camera"].get("index", 0))
        if isinstance(configured_source, int):
            self.camera_combo.addItem(f"Camera {configured_source} (configured)", configured_source)
        else:
            self.camera_combo.addItem("Camera 0", 0)
        source_grid.addWidget(self.camera_combo, 1, 1)
        self.refresh_button = QPushButton("Refresh Cameras")
        self.refresh_button.clicked.connect(self.refresh_cameras)
        source_grid.addWidget(self.refresh_button, 1, 2)
        source_grid.addWidget(QLabel("IP / HOST"), 2, 0)
        self.http_host = QLineEdit()
        self.http_host.setPlaceholderText("192.168.1.50")
        source_grid.addWidget(self.http_host, 2, 1, 1, 2)
        source_grid.addWidget(QLabel("PORT"), 3, 0)
        self.http_port = QSpinBox()
        self.http_port.setRange(1, 65535)
        self.http_port.setValue(8080)
        source_grid.addWidget(self.http_port, 3, 1, 1, 2)
        source_grid.addWidget(QLabel("PATH (OPTIONAL)"), 4, 0)
        self.http_path = QLineEdit("video")
        source_grid.addWidget(self.http_path, 4, 1, 1, 2)
        source_layout.addLayout(source_grid)
        outer.addWidget(source_card)

        settings_card, settings_layout = _card("C. CAMERA SETTINGS")
        settings_grid = QGridLayout()
        camera_cfg = self.config["camera"]
        self.width_spin = QSpinBox(); self.width_spin.setRange(160, 3840); self.width_spin.setValue(int(camera_cfg["width"]))
        self.height_spin = QSpinBox(); self.height_spin.setRange(120, 2160); self.height_spin.setValue(int(camera_cfg["height"]))
        self.fps_spin = QSpinBox(); self.fps_spin.setRange(1, 120); self.fps_spin.setValue(int(camera_cfg["target_fps"]))
        for column, (name, widget) in enumerate((("WIDTH", self.width_spin), ("HEIGHT", self.height_spin), ("TARGET FPS", self.fps_spin))):
            settings_grid.addWidget(QLabel(name), 0, column)
            settings_grid.addWidget(widget, 1, column)
        settings_layout.addLayout(settings_grid)
        outer.addWidget(settings_card)

        board_card, board_layout = _card("D. BOARD CONNECTION")
        board_grid = QGridLayout()
        board_grid.addWidget(QLabel("BOARD IP"), 0, 0)
        self.board_host = QLineEdit(str(self.config["network"]["board_ip"]))
        board_grid.addWidget(self.board_host, 0, 1)
        board_grid.addWidget(QLabel("BOARD TCP PORT"), 1, 0)
        self.board_port = QSpinBox()
        self.board_port.setRange(1, 65535)
        self.board_port.setValue(int(self.config["network"]["port"]))
        board_grid.addWidget(self.board_port, 1, 1)
        self.board_note = QLabel("Raw TCP HostClient endpoint — separate from the HTTP camera source")
        self.board_note.setObjectName("muted")
        board_layout.addLayout(board_grid)
        board_layout.addWidget(self.board_note)
        outer.addWidget(board_card)

        start_card, start_layout = _card("E. START SESSION")
        row = QHBoxLayout()
        self.start_status = QLabel("Ready")
        self.start_status.setObjectName("muted")
        row.addWidget(self.start_status, 1)
        self.start_button = QPushButton("Start Session")
        self.start_button.setObjectName("primaryButton")
        self.start_button.clicked.connect(self._start_session)
        row.addWidget(self.start_button)
        start_layout.addLayout(row)
        outer.addWidget(start_card)

        self.setStyleSheet("""
            QMainWindow, QWidget { background:#171a1f; color:#e5e8ec; font-size:12px; }
            QFrame#card { background:#20242b; border:1px solid #303640; border-radius:7px; }
            QLabel#title { font-size:22px; font-weight:700; letter-spacing:1px; color:#f4f6f8; }
            QLabel#muted { color:#8f99a6; }
            QLabel#sectionHeading { color:#aeb7c2; font-size:11px; font-weight:700; letter-spacing:1px; }
            QComboBox, QLineEdit, QSpinBox { background:#15191e; border:1px solid #3b434d; border-radius:4px; padding:6px; }
            QPushButton { background:#2a3038; border:1px solid #414a56; border-radius:5px; padding:8px 12px; }
            QPushButton:hover { background:#343c46; border-color:#6688b0; }
            QPushButton:disabled { color:#69727d; background:#20242a; border-color:#2b3037; }
            QPushButton#primaryButton { background:#315b80; border-color:#5f8eb7; font-weight:700; }
        """)

    def refresh_cameras(self) -> None:
        if self._discovery and self._discovery.isRunning():
            return
        if self._discovery:
            self._discovery.deleteLater()
        preferred = self.config["camera"].get("source", self.config["camera"].get("index", 0))
        self.camera_combo.clear()
        self.camera_combo.addItem("Scanning cameras…", None)
        self.camera_combo.setEnabled(False)
        self.refresh_button.setEnabled(False)
        self.start_status.setText("Discovering local cameras 0..9…")
        self._discovery = CameraDiscoveryThread(self)
        self._discovery.cameras_ready.connect(lambda cameras: self._camera_discovery_complete(cameras, preferred))
        self._discovery.finished.connect(self._apply_state)
        self._discovery.start()

    def _camera_discovery_complete(self, cameras: list[int], preferred) -> None:
        self.camera_combo.clear()
        for index in cameras:
            self.camera_combo.addItem(f"Camera {index}", index)
        if not cameras:
            self.camera_combo.addItem("No local camera detected", None)
        elif isinstance(preferred, int) and preferred in cameras:
            self.camera_combo.setCurrentIndex(cameras.index(preferred))
        self.refresh_button.setEnabled(True)
        self.start_status.setText(f"{len(cameras)} local camera(s) detected" if cameras else "No local camera detected")
        self._apply_state()

    def _apply_state(self) -> None:
        mode = self.mode_combo.currentData()
        image_mode = mode == "demo_image"
        live_mode = mode == "live"
        local_source = self.source_combo.currentData() == "local_camera"
        self.source_combo.setEnabled(not image_mode)
        self.camera_combo.setEnabled(not image_mode and local_source and not (
            self._discovery and self._discovery.isRunning()
        ))
        self.refresh_button.setEnabled(not image_mode and local_source and not (
            self._discovery and self._discovery.isRunning()
        ))
        for widget in (self.http_host, self.http_port, self.http_path):
            widget.setEnabled(not image_mode and not local_source)
        for widget in (self.width_spin, self.height_spin, self.fps_spin):
            widget.setEnabled(not image_mode)
        self.board_host.setEnabled(live_mode)
        self.board_port.setEnabled(live_mode)
        self.board_note.setText(
            "Raw TCP HostClient endpoint — separate from the HTTP camera source"
            if live_mode else "Not required in DEMO mode"
        )

    def _start_session(self) -> None:
        mode_choice = self.mode_combo.currentData()
        if mode_choice == "demo_image":
            options = SessionOptions(mode="demo", source="image")
            self.session_requested.emit(options)
            return
        source = self.source_combo.currentData()
        if source == "local_camera":
            camera_source = self.camera_combo.currentData()
            if camera_source is None:
                self.start_status.setText("Select a usable local camera or refresh discovery")
                return
        else:
            try:
                camera_source = build_http_camera_url(
                    self.http_host.text(), self.http_port.value(), self.http_path.text()
                )
            except ValueError as exc:
                self.start_status.setText(str(exc))
                return
        live = mode_choice == "live"
        board_host = self.board_host.text().strip() if live else None
        if live and (not board_host or re.search(r"\s", board_host) or "://" in board_host):
            self.start_status.setText("Enter a valid board IP address or host name")
            return
        self.session_requested.emit(SessionOptions(
            mode="live" if live else "demo",
            source=source,
            camera_source=camera_source,
            camera_width=self.width_spin.value(),
            camera_height=self.height_spin.value(),
            camera_fps=self.fps_spin.value(),
            board_host=board_host,
            board_port=self.board_port.value() if live else None,
        ))

    def closeEvent(self, event) -> None:
        if self._discovery and self._discovery.isRunning():
            self._discovery.requestInterruption()
            if not self._discovery.wait(3000):
                self.start_status.setText("Waiting for camera discovery probe to release…")
                self._discovery.finished.connect(self.close)
                event.ignore()
                return
        event.accept()


class EngineeringDashboard(QMainWindow):
    def __init__(self, config_path: str | Path, *, demo: bool = False,
                 image_path: Optional[str | Path] = None,
                 session: Optional[SessionOptions] = None):
        super().__init__()
        if session is None:
            defaults = json.loads(Path(config_path).resolve().read_text(encoding="utf-8"))
            default_source = defaults["camera"].get("source", defaults["camera"].get("index", 0))
            session = SessionOptions(
                mode="demo" if demo else "live",
                source="image" if demo else "local_camera",
                camera_source=None if demo else default_source,
                image_path=Path(image_path) if image_path else None,
            )
        camera_overrides = {
            "width": session.camera_width,
            "height": session.camera_height,
            "target_fps": session.camera_fps,
        }
        self.runtime = HostRuntime(
            config_path,
            camera_source=session.camera_source,
            camera_overrides=camera_overrides,
            board_host=session.board_host,
            board_port=session.board_port,
        )
        self.demo_backend = DemoBackend(self.runtime.cfg["camera"], self.runtime.cfg.get("vision_quality"))
        self.session_options = session
        self.mode = session.mode
        self.source_kind = session.source
        self.mode_label = session.label
        self._demo_result: Optional[dict] = None
        self._demo_stream_active = False
        self._demo_inference_enabled = False
        self._last_demo_face_state: Optional[bool] = None
        self._last_logged_demo_frame = 0
        self._last_connection = self.runtime.state.connection
        self._last_error = ""
        self._last_result_key: Optional[tuple[int, Optional[int]]] = None
        self._last_logged_frame = 0
        self._last_config_loaded = False
        self._tcp_connected_once = False
        self._tcp_reconnects = 0
        self._timeout_count = 0
        self._result_times: deque[float] = deque(maxlen=120)
        self._closing = False
        self._live_start_pending = False
        self._last_ui_exception = ""

        self.setWindowTitle("Zynq QNN Fatigue Monitor")
        self.resize(1180, 780)
        self.setMinimumSize(900, 640)
        self._build_ui()
        self._apply_style()
        self._set_mode(self.mode)
        self._update_metadata()
        self._update_all()

        self.timer = QTimer(self)
        self.timer.setInterval(int(self.runtime.cfg["ui"]["refresh_ms"]))
        self.timer.timeout.connect(self._safe_tick)
        self.timer.start()
        self._log("Dashboard ready; live hardware path is idle")
        self._log(f"Session mode: {self.mode_label}")
        selected_image = session.image_path or (Path(image_path) if image_path else None)
        if selected_image:
            QTimer.singleShot(0, lambda: self.load_demo_path(selected_image))
        elif self.mode == "demo" and self.source_kind in ("local_camera", "http_camera"):
            QTimer.singleShot(0, self._start_demo_stream)

    def _build_ui(self) -> None:
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)
        self.setCentralWidget(root)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("ZYNQ QNN MONITOR")
        title.setObjectName("title")
        subtitle = QLabel("Camera → FPGA inference → fatigue state")
        subtitle.setObjectName("subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch(1)
        self.mode_badge = QLabel()
        self.mode_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.addWidget(self.mode_badge)
        self.status_pills = {name: StatusPill(name) for name in ("HOST", "TCP", "ARM", "FPGA", "DMA", "QCFG")}
        for name in ("TCP", "FPGA", "QCFG"):
            header.addWidget(self.status_pills[name])
        outer.addLayout(header)

        body = QHBoxLayout()
        body.setSpacing(10)
        left = QVBoxLayout()
        left.setSpacing(10)
        image_card, image_layout = _card("CAMERA")
        self.image_panel = ImagePanel("NO IMAGE")
        self.image_panel.setMinimumSize(480, 300)
        image_layout.addWidget(self.image_panel, 1)
        self.image_status = QLabel("Waiting for input")
        self.image_status.setObjectName("muted")
        image_layout.addWidget(self.image_status)
        left.addWidget(image_card, 5)

        roi_card, roi_layout = _card("FACE ROI — 64×64 RGB")
        roi_row = QHBoxLayout()
        self.roi_panel = ImagePanel("NO FACE ROI")
        self.roi_panel.setMinimumSize(170, 120)
        self.roi_panel.setMaximumHeight(150)
        roi_row.addWidget(self.roi_panel, 1)
        self.roi_details = QLabel("Exact RGB tensor preview\nNo ROI available")
        self.roi_details.setObjectName("muted")
        self.roi_details.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        roi_row.addWidget(self.roi_details)
        roi_layout.addLayout(roi_row)
        left.addWidget(roi_card, 2)
        body.addLayout(left, 6)

        right = QVBoxLayout()
        right.setSpacing(10)

        result_card, result_layout = _card("CURRENT RESULT")
        self.result_source = QLabel("NO RESULT")
        self.result_source.setObjectName("resultSource")
        result_layout.addWidget(self.result_source)
        self.probability_bars: list[QProgressBar] = []
        for label in CLASS_LABELS:
            row = QHBoxLayout()
            name = QLabel(label)
            name.setMinimumWidth(96)
            bar = QProgressBar()
            bar.setRange(0, 1000)
            bar.setValue(0)
            bar.setFormat("0.0%")
            row.addWidget(name)
            row.addWidget(bar, 1)
            result_layout.addLayout(row)
            self.probability_bars.append(bar)
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        result_layout.addWidget(divider)
        result_grid = QGridLayout()
        result_grid.addWidget(QLabel("RAW CNN CLASS"), 0, 0)
        self.raw_class = QLabel("—")
        self.raw_class.setObjectName("rawResult")
        result_grid.addWidget(self.raw_class, 0, 1)
        result_grid.addWidget(QLabel("TEMPORAL STATE"), 1, 0)
        self.temporal_state = QLabel("—")
        self.temporal_state.setObjectName("temporalResult")
        result_grid.addWidget(self.temporal_state, 1, 1)
        result_grid.addWidget(QLabel("RAW LOGITS"), 2, 0)
        self.raw_logits = QLabel("—")
        result_grid.addWidget(self.raw_logits, 2, 1)
        result_layout.addLayout(result_grid)
        right.addWidget(result_card, 3)

        status_card, status_layout = _card("STATUS")
        status_grid = QGridLayout()
        status_grid.setColumnStretch(1, 1)
        system_keys = ("Host", "ARM", "FPGA", "DMA", "QCFG", "Model", "Model Ver",
                       "QCFG Format", "Input", "FPGA Baseline", "Clock", "Frame ID")
        visible_system = ("ARM", "FPGA", "QCFG", "Model", "Frame ID")
        self.system_values: dict[str, QLabel] = {key: QLabel("N/A") for key in system_keys}
        for row, key in enumerate(visible_system):
            key_label = QLabel(key.upper())
            key_label.setObjectName("fieldKey")
            value_label = self.system_values[key]
            value_label.setObjectName("fieldValue")
            key_label.setMinimumHeight(20)
            value_label.setMinimumHeight(20)
            value_label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
            value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            status_grid.addWidget(key_label, row, 0)
            status_grid.addWidget(value_label, row, 1)

        status_grid.addWidget(QLabel("—"), len(visible_system), 0, 1, 2)
        self.performance_values: dict[str, QLabel] = {}
        perf_keys = ("FPGA latency", "E2E latency", "Inference/s", "Frame count",
                     "Dropped frames", "Timeout count", "Reconnect count")
        visible_perf = ("FPGA latency", "E2E latency", "Inference/s", "Timeout count")
        for key in perf_keys:
            self.performance_values[key] = QLabel("N/A")
        for offset, key in enumerate(visible_perf, start=len(visible_system) + 1):
            label = QLabel(key.upper())
            label.setObjectName("fieldKey")
            value = self.performance_values[key]
            value.setObjectName("fieldValue")
            label.setMinimumHeight(20)
            value.setMinimumHeight(20)
            value.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
            status_grid.addWidget(label, offset, 0)
            status_grid.addWidget(value, offset, 1)
        status_layout.addLayout(status_grid)
        right.addWidget(status_card, 2)
        right.addStretch(1)
        body.addLayout(right, 4)
        outer.addLayout(body, 1)

        controls_card, controls_layout = _card("RUN")
        controls = QHBoxLayout()
        self.buttons: dict[str, QPushButton] = {}
        hidden_handlers = (
            ("Connect", self._connect_live),
            ("Load Config", self._load_config),
            ("Start Camera", self._start_camera),
            ("Start Inference", self._start_inference),
        )
        for text, handler in hidden_handlers:
            button = QPushButton(text, root)
            button.clicked.connect(handler)
            button.hide()
            self.buttons[text] = button
        visible_handlers = (
            ("Start Live", "Start Live", self._start_live),
            ("Stop", "Stop", self._stop_inference),
            ("Load Demo Image", "Open Image", self._choose_demo_image),
            ("Start Demo", "Run Demo", self._start_demo),
            ("Reset Demo", "Reset", self._reset_demo),
        )
        for key, label, handler in visible_handlers:
            button = QPushButton(label)
            if key == "Start Live":
                button.setObjectName("primaryButton")
            button.clicked.connect(handler)
            controls.addWidget(button)
            self.buttons[key] = button
        controls.addStretch(1)
        self.run_hint = QLabel("", root)
        self.run_hint.hide()
        controls_layout.addLayout(controls)
        outer.addWidget(controls_card)

        log_card, log_layout = _card("EVENTS")
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(250)
        self.log_view.setMaximumHeight(90)
        self.log_view.setFont(QFont("Consolas", 9))
        log_layout.addWidget(self.log_view)
        outer.addWidget(log_card)

    def _apply_style(self) -> None:
        self.setStyleSheet("""
            QMainWindow, QWidget { background:#171a1f; color:#e5e8ec; font-size:12px; }
            QFrame#card { background:#20242b; border:1px solid #303640; border-radius:7px; }
            QLabel#title { font-size:22px; font-weight:700; letter-spacing:1px; color:#f4f6f8; }
            QLabel#subtitle, QLabel#muted { color:#8f99a6; }
            QLabel#sectionHeading { color:#aeb7c2; font-size:11px; font-weight:700; letter-spacing:1px; }
            QLabel#fieldKey { color:#7f8996; font-size:10px; font-weight:600; }
            QLabel#fieldValue { color:#eef1f4; font-weight:600; }
            QLabel#resultSource { color:#8f99a6; font-size:10px; font-weight:700; }
            QLabel#rawResult { color:#d9dee5; font-size:14px; font-weight:650; }
            QLabel#temporalResult { color:#66c98d; font-size:16px; font-weight:750; }
            QPushButton { background:#2a3038; border:1px solid #414a56; border-radius:5px; padding:8px 12px; color:#e4e8ed; }
            QPushButton:hover { background:#343c46; border-color:#6688b0; }
            QPushButton:pressed { background:#22272e; }
            QPushButton:disabled { color:#69727d; background:#20242a; border-color:#2b3037; }
            QPushButton#primaryButton { background:#315b80; border-color:#6d9bc3; font-weight:700; }
            QProgressBar { background:#15191e; border:1px solid #343a43; border-radius:4px; height:16px; color:#e8ebef; text-align:center; }
            QProgressBar::chunk { background:#4d779f; border-radius:3px; }
            QPlainTextEdit { background:#111419; border:1px solid #303640; color:#bcc5cf; selection-background-color:#34506b; }
        """)

    def _set_mode(self, mode: str) -> None:
        self.mode = mode
        if mode == "demo":
            self.mode_badge.setText(self.mode_label)
            self.mode_badge.setStyleSheet(
                "padding:9px 14px; border-radius:5px; background:#1c2b3d; color:#8bb9ef;"
                "border:1px solid #5a89bd; font-weight:700;"
            )
            self.run_hint.setText("")
        else:
            self.mode_badge.setText(self.mode_label)
            self.mode_badge.setStyleSheet(
                "padding:9px 18px; border-radius:5px; background:#1d3027; color:#79ce9a;"
                "border:1px solid #4d9b6c; font-weight:700;"
            )
            self.run_hint.setText("")

    def _log(self, message: str) -> None:
        self.log_view.appendPlainText(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] {message}")

    def _start_live(self) -> None:
        """Start the complete live path without requiring four ordered button clicks."""
        try:
            self._activate_live()
            self.runtime.connect()
            self.runtime.start_camera()
        except Exception as exc:
            self._live_start_pending = False
            self.runtime.state.error = f"Live start failed: {exc}"
            self._log(self.runtime.state.error)
            self._update_all()
            return
        self._live_start_pending = True
        self.run_hint.setText("Connecting to the board; QCFG and inference will start automatically…")
        self._log(f"Live start requested: {self.runtime.client.host}:{self.runtime.client.port}")
        self._update_all()

    def _connect_live(self) -> None:
        self._activate_live()
        self.runtime.connect()
        self._log(f"TCP connect requested: {self.runtime.client.host}:{self.runtime.client.port}")
        self._update_all()

    def _load_config(self) -> None:
        self._activate_live()
        if self.runtime.load_config():
            self._log("QCFG validation passed; CONFIG_SET queued")
        else:
            self._log(self.runtime.state.error)

    def _start_camera(self) -> None:
        self._activate_live()
        if self.runtime.start_camera():
            self._log("Camera worker started")

    def _start_inference(self) -> None:
        self._activate_live()
        if self.runtime.start_session():
            self._log("Live inference START requested through HostClient")
        else:
            self._log(self.runtime.state.error)

    def _stop_inference(self) -> None:
        self._live_start_pending = False
        self.run_hint.setText("Stopped. Press Start Live to run again.")
        if self.mode == "demo":
            self._reset_demo()
        elif self.runtime.stop_session():
            self._log("Live inference STOP requested")
        else:
            if self.runtime.camera_running:
                self.runtime.stop_camera()
                self.runtime.state.error = ""
                self._log("Live startup cancelled and camera stopped")
            else:
                self._log(self.runtime.state.error)

    def _activate_live(self) -> None:
        if self.mode == "demo":
            self._stop_demo_stream()
            self._demo_result = None
            self.image_panel.set_image(None)
            self.roi_panel.set_image(None)
            self.image_status.setText("Waiting for live camera")
            self.roi_details.setText("Exact RGB tensor preview\nNo live ROI available")
            self._clear_result("NO LIVE RESULT")
        source = self.runtime.camera.source
        source_label = f"CAMERA {source}" if isinstance(source, int) else "HTTP CAMERA"
        self.mode_label = f"LIVE / FPGA / {source_label}"
        self._set_mode("live")

    def _choose_demo_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Demo Image", "", "Images (*.jpg *.jpeg *.png);;All files (*)"
        )
        if path:
            self.load_demo_path(path)

    def load_demo_path(self, path: str | Path) -> bool:
        if self.runtime.session_id or self.runtime.session_starting:
            self._log("Stop live inference before entering demo mode")
            return False
        self._stop_demo_stream()
        if self.runtime.camera_running:
            self.runtime.stop_camera()
        try:
            item = self.demo_backend.load_image(path)
        except (OSError, ValueError) as exc:
            self._log(f"Demo image load failed: {exc}")
            QMessageBox.warning(self, "Demo image", str(exc))
            return False
        self.source_kind = "image"
        self.mode_label = "DEMO / IMAGE / SIMULATED"
        self._set_mode("demo")
        self._demo_result = None
        self.image_panel.set_image(item.image_bgr, color_order="BGR", bbox=item.bbox)
        self._log(f"Demo image loaded: {item.path}")
        if not item.has_face:
            self.roi_panel.set_image(None)
            self.image_status.setText("NO FACE DETECTED — select another image")
            self.roi_details.setText("NO FACE DETECTED\nDemo inference disabled")
            self._clear_result("NO FACE DETECTED")
            self._log("NO FACE DETECTED; no ROI or result fabricated")
        else:
            self.roi_panel.set_image(item.roi_rgb, color_order="RGB")
            self.image_status.setText("Face detected — ready for simulated inference")
            flags = " | ".join(item.quality.flags) or "NONE"
            self.roi_details.setText(
                f"Exact RGB tensor preview\nShape  {item.roi_rgb.shape}\n"
                f"Quality {item.quality.score:.3f}\nFlags  {flags}"
            )
            self._clear_result("DEMO READY — RESULT NOT GENERATED")
        self._update_all()
        return True

    def _start_demo(self) -> None:
        if self.source_kind in ("local_camera", "http_camera"):
            if not self._demo_stream_active:
                self._start_demo_stream()
            else:
                self._demo_inference_enabled = True
                self._log("Demo inference enabled; waiting for a valid face ROI")
            return
        try:
            result = self.demo_backend.generate_result()
        except RuntimeError as exc:
            self._log(str(exc))
            return
        self._set_mode("demo")
        self._demo_result = result
        self._render_result(result)
        self._render_demo_performance(result)
        self._log(f"Demo inference generated — frame {result['frame_id']} — SIMULATED")
        self._update_all()

    def _reset_demo(self) -> None:
        self._stop_demo_stream()
        self.demo_backend.reset()
        self._demo_result = None
        self.image_panel.set_image(None)
        self.roi_panel.set_image(None)
        self.image_status.setText("Demo stream stopped" if self.source_kind != "image" else "Waiting for demo image")
        self.roi_details.setText("Exact RGB tensor preview\nNo ROI available")
        self._clear_result("NO RESULT")
        self._log("Demo state reset")
        self._update_all()

    def _start_demo_stream(self) -> None:
        if self.mode != "demo" or self.source_kind not in ("local_camera", "http_camera"):
            return
        if self.runtime.network_started:
            self._log("Demo stream refused because HostClient is active")
            return
        self.demo_backend.reset()
        self._demo_result = None
        self._last_demo_face_state = None
        self._demo_inference_enabled = True
        if self.runtime.start_camera():
            self._demo_stream_active = True
            source = self.runtime.camera.source
            self._log(f"Demo camera opened in worker thread: {source} — SIMULATED results only")
            self.image_status.setText("Opening demo camera stream…")
            self._clear_result("WAITING FOR FACE — SIMULATED MODE")

    def _stop_demo_stream(self) -> None:
        if self._demo_stream_active or self.runtime.camera_running:
            self.runtime.stop_camera()
        self._demo_stream_active = False
        self._demo_inference_enabled = False

    def _pump_demo_stream(self) -> None:
        try:
            frame, _timestamp_us = self.runtime.camera.latest.get_nowait()
        except queue.Empty:
            frame = None
        if self.runtime.camera.error:
            error = self.runtime.camera.error
            self._stop_demo_stream()
            self._demo_result = None
            self.image_status.setText(f"SOURCE ERROR — {error}")
            self._clear_result("DEMO SOURCE ERROR — NO RESULT")
            self._log(f"Demo camera source error: {error}; capture released")
            return
        if frame is None:
            thread = self.runtime.camera.thread
            if self._demo_stream_active and thread is not None and not thread.is_alive():
                error = self.runtime.camera.error or "camera stream stopped"
                self._stop_demo_stream()
                self._demo_result = None
                self.image_status.setText(f"SOURCE ERROR — {error}")
                self._clear_result("DEMO SOURCE ERROR — NO RESULT")
                self._log(f"Demo camera source error: {error}; capture released")
            return
        try:
            item = self.demo_backend.process_image(frame)
        except Exception as exc:
            self._stop_demo_stream()
            self._demo_result = None
            self.image_status.setText("DEMO PROCESSING ERROR")
            self._clear_result("DEMO ERROR — NO RESULT")
            self._log(f"Demo frame rejected safely: {exc}")
            return
        self.image_panel.set_image(item.image_bgr, color_order="BGR", bbox=item.bbox)
        if not item.has_face:
            self._demo_result = None
            self.roi_panel.set_image(None)
            self.image_status.setText("NO FACE DETECTED — stream remains active")
            self.roi_details.setText("NO FACE DETECTED\nNo ROI submitted; no result generated")
            self._clear_result("NO FACE DETECTED — NO SIMULATED INFERENCE")
            if self._last_demo_face_state is not False:
                self._log("NO FACE DETECTED; demo inference paused without fabricating a result")
            self._last_demo_face_state = False
            return
        self._last_demo_face_state = True
        self.roi_panel.set_image(item.roi_rgb, color_order="RGB")
        flags = " | ".join(item.quality.flags) or "NONE"
        self.roi_details.setText(
            f"Exact RGB tensor preview\nShape  {item.roi_rgb.shape}\n"
            f"Quality {item.quality.score:.3f}\nFlags  {flags}"
        )
        self.image_status.setText("Face detected — deterministic demo inference active")
        if not self._demo_inference_enabled:
            return
        try:
            result = self.demo_backend.generate_result()
        except (RuntimeError, ValueError) as exc:
            self._demo_result = None
            self._clear_result("DEMO ERROR — NO RESULT")
            self._log(f"Demo inference rejected safely: {exc}")
            return
        self._demo_result = result
        self._render_result(result)
        self._render_demo_performance(result)
        if result["frame_id"] == 1 or result["frame_id"] - self._last_logged_demo_frame >= 30:
            self._last_logged_demo_frame = result["frame_id"]
            self._log(f"Demo inference generated — frame {result['frame_id']} — SIMULATED")

    def _clear_result(self, source_text: str) -> None:
        self.result_source.setText(source_text)
        for bar in self.probability_bars:
            bar.setValue(0)
            bar.setFormat("0.0%")
        self.raw_class.setText("—")
        self.temporal_state.setText("—")
        self.raw_logits.setText("—")

    def _render_result(self, result: dict) -> None:
        view = build_result_view(result)
        marker = "DEMO / SIMULATED" if view.simulated else "LIVE / MEASURED RETURN"
        self.result_source.setText(f"{marker}  •  {view.validity}")
        for bar, probability in zip(self.probability_bars, view.probabilities):
            bar.setValue(round(probability * 1000))
            bar.setFormat(f"{probability * 100:.1f}%")
        self.raw_class.setText(view.raw_class.replace("_", " ").upper())
        self.temporal_state.setText(view.temporal_state.upper())
        self.raw_logits.setText("[" + ", ".join(str(value) for value in view.logits) + "]")

    def _render_demo_performance(self, result: dict) -> None:
        suffix = " (SIMULATED)"
        values = {
            "FPGA latency": f"{float(result['fpga_latency_ms']):.1f} ms{suffix}",
            "E2E latency": f"{float(result['e2e_latency_ms']):.1f} ms{suffix}",
            "Inference/s": f"{float(result['inference_per_s']):.1f}{suffix}",
            "Frame count": f"{int(result['frame_id'])}{suffix}",
            "Dropped frames": f"{int(result['dropped_frames'])}{suffix}",
            "Timeout count": f"{int(result['timeout_count'])}{suffix}",
            "Reconnect count": f"{int(result['reconnect_count'])}{suffix}",
        }
        for key, value in values.items():
            self.performance_values[key].setText(value)

    def _render_live_performance(self) -> None:
        state = self.runtime.state
        now = time.monotonic()
        while self._result_times and now - self._result_times[0] > 5.0:
            self._result_times.popleft()
        rate = state.fps
        values = {
            "FPGA latency": "N/A" if state.fpga_latency_ms is None else f"{state.fpga_latency_ms:.2f} ms",
            "E2E latency": "N/A" if state.e2e_latency_ms is None else f"{state.e2e_latency_ms:.2f} ms",
            "Inference/s": "N/A" if rate is None else f"{rate:.1f}",
            "Frame count": str(state.frame_id) if self.runtime.session_id else "N/A",
            "Dropped frames": "N/A",
            "Timeout count": str(self._timeout_count),
            "Reconnect count": str(self._tcp_reconnects + self.runtime.camera.reconnect_count),
        }
        for key, value in values.items():
            self.performance_values[key].setText(value)

    def _safe_tick(self) -> None:
        try:
            self._tick()
        except Exception as exc:
            message = f"UI update recovered from error: {type(exc).__name__}: {exc}"
            self.runtime.state.error = message
            if message != self._last_ui_exception:
                self._last_ui_exception = message
                self._log(message)

    def _tick(self) -> None:
        if self._closing:
            return
        if self.mode == "demo" and self.source_kind in ("local_camera", "http_camera"):
            if self._demo_stream_active:
                self._pump_demo_stream()
        elif self.mode == "live" and self.runtime.started:
            self.runtime.pump()
        if self.mode == "live":
            self._observe_live_events()
            if self._live_start_pending and self.runtime.client.connected and not (
                    self.runtime.session_id or self.runtime.session_starting):
                if not self.runtime.start_session():
                    self._live_start_pending = False
                    self.run_hint.setText(self.runtime.state.error or "Unable to start live inference")
            if self._live_start_pending and self.runtime.session_id:
                self._live_start_pending = False
                self.run_hint.setText("Live inference is running.")
                self._log("Live inference is running")
            fatal_start_error = any(token in self.runtime.state.error for token in (
                "Config load failed", "CONFIG_REJECTED", "START_REJECTED"
            ))
            if self._live_start_pending and fatal_start_error:
                self._live_start_pending = False
                self.run_hint.setText(self.runtime.state.error)
            if self.runtime.preview is not None:
                self.image_panel.set_image(
                    self.runtime.preview, color_order="BGR", bbox=self.runtime.roi_geometry
                )
                self.image_status.setText(self.runtime.state.roi_state)
            if self.runtime.inference_roi is not None:
                self.roi_panel.set_image(self.runtime.inference_roi, color_order="RGB")
                quality = self.runtime.state.roi_quality
                self.roi_details.setText(
                    "Exact RGB tensor preview\n"
                    f"Shape  {self.runtime.inference_roi.shape}\n"
                    f"Quality {'N/A' if quality is None else f'{quality:.3f}'}\n"
                    f"Flags  {self.runtime.state.roi_flags or 'NONE'}"
                )
            key = (self.runtime.last_result_frame_id, self.runtime.state.job_id, self.runtime.state.validity)
            if not self.runtime.state.probabilities:
                self._clear_result(f"LIVE / {self.runtime.state.validity}")
            if key != self._last_result_key and self.runtime.state.probabilities:
                result = live_result_from_state(self.runtime.state)
                try:
                    self._render_result(result)
                except ValueError as exc:
                    self._log(f"Live result display rejected: {exc}")
                else:
                    self._last_result_key = key
                    self._result_times.append(time.monotonic())
                    self._log(f"Result received — frame {self.runtime.last_result_frame_id}")
            self._render_live_performance()
        self._update_all()

    def _observe_live_events(self) -> None:
        connection = self.runtime.state.connection
        if connection != self._last_connection:
            if connection == "READY":
                if self._tcp_connected_once:
                    self._tcp_reconnects += 1
                    self._log("TCP reconnected")
                else:
                    self._tcp_connected_once = True
                    self._log("TCP connected and HELLO acknowledged")
            else:
                self._log(connection)
            if "timeout" in connection.lower():
                self._timeout_count += 1
            self._last_connection = connection
        error = self.runtime.state.error
        if error and error != self._last_error:
            if "timeout" in error.lower() and "timeout" not in connection.lower():
                self._timeout_count += 1
            self._log(error)
        self._last_error = error
        if self.runtime.config_loaded and not self._last_config_loaded:
            self._log(f"QCFG v{self.runtime.config_version} loaded and accepted")
        self._last_config_loaded = self.runtime.config_loaded
        if self.runtime.state.frame_id and (
                self.runtime.state.frame_id == 1 or self.runtime.state.frame_id - self._last_logged_frame >= 30):
            self._last_logged_frame = self.runtime.state.frame_id
            self._log(f"Frame sent — #{self.runtime.state.frame_id}")

    @staticmethod
    def _connection_state(raw: str) -> str:
        if raw == "READY":
            return "READY"
        if raw == "CONNECTING":
            return "CONNECTING"
        if raw.startswith("DISCONNECTED"):
            return "DISCONNECTED"
        return "ERROR"

    def _update_status_pills(self) -> None:
        self.status_pills["HOST"].set_state("READY")
        tcp_state = self._connection_state(self.runtime.state.connection)
        self.status_pills["TCP"].set_state(tcp_state)
        if self.mode == "demo":
            for name in ("ARM", "FPGA", "DMA", "QCFG"):
                self.status_pills[name].set_state("SIMULATED")
            return
        self.status_pills["ARM"].set_state(
            "RUNNING" if self.runtime.session_id else ("READY" if self.runtime.client.connected else tcp_state)
        )
        if self.runtime.session_id:
            self.status_pills["FPGA"].set_state("RUNNING")
            self.status_pills["DMA"].set_state("RUNNING")
        elif self.runtime.config_loaded:
            self.status_pills["FPGA"].set_state("READY")
            self.status_pills["DMA"].set_state("READY")
        else:
            self.status_pills["FPGA"].set_state("DISCONNECTED")
            self.status_pills["DMA"].set_state("DISCONNECTED")
        qcfg = "READY" if self.runtime.config_loaded else (
            "CONNECTING" if self.runtime.config_loading else "DISCONNECTED"
        )
        self.status_pills["QCFG"].set_state(qcfg)

    def _update_metadata(self) -> None:
        release = self.runtime.release
        manifest = self.runtime.manifest
        self.system_values["Model"].setText(str(manifest["model_id"]))
        version = str(manifest["model_version"])
        self.system_values["Model Ver"].setText(version + (" (UNTRAINED)" if version.startswith(("test-", "demo")) else ""))
        self.system_values["QCFG Format"].setText(f"v{release['model']['qcfg_format_version']}")
        shape = manifest["input"]["shape"]
        self.system_values["Input"].setText(f"{shape[1]}×{shape[0]} RGB {manifest['input']['dtype'].upper()}")
        self.system_values["FPGA Baseline"].setText(
            f"P{release['hardware']['par_mac']} idx32 / {release['model']['bias_accumulator'].upper()}"
        )
        self.system_values["Clock"].setText(f"{release['hardware']['pl_clock_mhz']} MHz")

    def _update_system(self) -> None:
        if self.mode == "demo":
            self.system_values["Host"].setText("OFFLINE DEMO")
            for key in ("ARM", "FPGA", "DMA", "QCFG"):
                self.system_values[key].setText("SIMULATED")
            frame = self.demo_backend.frame_id
            self.system_values["Frame ID"].setText(f"{frame} (DEMO)")
        else:
            connection = self._connection_state(self.runtime.state.connection)
            self.system_values["Host"].setText("READY")
            self.system_values["ARM"].setText("RUNNING" if self.runtime.session_id else connection)
            self.system_values["FPGA"].setText("RUNNING" if self.runtime.session_id else "N/A")
            self.system_values["DMA"].setText("RUNNING" if self.runtime.session_id else "N/A")
            self.system_values["QCFG"].setText(
                f"v{self.runtime.config_version} READY" if self.runtime.config_loaded else "NOT LOADED"
            )
            self.system_values["Frame ID"].setText(
                str(self.runtime.state.frame_id) if self.runtime.session_id else "N/A"
            )

    def _update_controls(self) -> None:
        connected = self.runtime.client.connected
        live_busy = bool(self.runtime.session_id or self.runtime.session_starting)
        current = self.demo_backend.current
        if self.mode == "demo":
            self.buttons["Start Live"].setEnabled(True)
            for name in ("Connect", "Load Config", "Start Camera", "Start Inference"):
                self.buttons[name].setEnabled(False)
            self.buttons["Stop"].setEnabled(self._demo_stream_active or current is not None)
            self.buttons["Load Demo Image"].setEnabled(not self._demo_stream_active)
            if self.source_kind == "image":
                can_start = current is not None and current.has_face
            else:
                can_start = not self._demo_stream_active
            self.buttons["Start Demo"].setEnabled(can_start)
            self.buttons["Reset Demo"].setEnabled(
                self._demo_stream_active or current is not None or self._demo_result is not None
            )
            return
        self.buttons["Start Live"].setEnabled(not self._live_start_pending and not self.runtime.session_id)
        self.buttons["Connect"].setEnabled(not self.runtime.network_started)
        self.buttons["Load Config"].setEnabled(
            connected and not live_busy and not self.runtime.config_loading
        )
        self.buttons["Start Camera"].setEnabled(not self.runtime.camera_running and not live_busy)
        self.buttons["Start Inference"].setEnabled(
            connected and self.runtime.config_loaded and self.runtime.camera_running and not live_busy
        )
        self.buttons["Stop"].setEnabled(
            bool(self.runtime.session_id) or self._live_start_pending or self.runtime.camera_running
        )
        self.buttons["Load Demo Image"].setEnabled(False)
        self.buttons["Start Demo"].setEnabled(False)
        self.buttons["Reset Demo"].setEnabled(False)

    def _update_all(self) -> None:
        self._update_status_pills()
        self._update_system()
        self._update_controls()
        if self.mode == "demo" and self._demo_result is None:
            for value in self.performance_values.values():
                value.setText("N/A (SIMULATED MODE)")

    def closeEvent(self, event) -> None:
        self._closing = True
        self.timer.stop()
        try:
            self.demo_backend.close()
        except Exception as exc:
            self._log(f"Demo shutdown warning: {exc}")
        try:
            self.runtime.stop()
        except Exception as exc:
            self._log(f"Runtime shutdown warning: {exc}")
        event.accept()


def launch_dashboard(config_path: str | Path, *, demo: bool = False,
                     image_path: Optional[str | Path] = None,
                     session: Optional[SessionOptions] = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Zynq QNN Fatigue Monitor")
    window = EngineeringDashboard(config_path, demo=demo, image_path=image_path, session=session)
    window.show()
    return app.exec()


def launch_application(config_path: str | Path, *, session: Optional[SessionOptions] = None,
                       show_startup: bool = False, auto_start: bool = False) -> int:
    """Authoritative GUI entry point for both the CLI and Windows .pyw launcher."""
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Zynq QNN Fatigue Monitor")
    windows: list[QMainWindow] = []

    if session is None and not show_startup:
        config = json.loads(Path(config_path).resolve().read_text(encoding="utf-8"))
        camera = config["camera"]
        session = SessionOptions(
            mode="live",
            source="local_camera" if isinstance(camera.get("source", camera.get("index", 0)), int)
            else "http_camera",
            camera_source=camera.get("source", camera.get("index", 0)),
            camera_width=int(camera["width"]),
            camera_height=int(camera["height"]),
            camera_fps=int(camera["target_fps"]),
            board_host=str(config["network"]["board_ip"]),
            board_port=int(config["network"]["port"]),
        )

    if session is not None:
        dashboard = EngineeringDashboard(config_path, session=session)
        windows.append(dashboard)
        dashboard.show()
        if auto_start and session.mode == "live":
            QTimer.singleShot(0, dashboard._start_live)
    else:
        startup = SessionStartupWindow(config_path)
        windows.append(startup)

        def begin(selected: SessionOptions) -> None:
            try:
                dashboard = EngineeringDashboard(config_path, session=selected)
            except Exception as exc:
                QMessageBox.critical(startup, "Unable to start session", str(exc))
                return
            windows.append(dashboard)
            dashboard.show()
            startup.close()
            if not startup.isVisible() and startup in windows:
                windows.remove(startup)

        startup.session_requested.connect(begin)
        startup.show()
    return app.exec()
