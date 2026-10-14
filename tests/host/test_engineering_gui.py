
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import math
import os
import queue
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel

from app.demo_backend import DEMO_LOGITS, DemoBackend
from app.engineering_dashboard import (
    EngineeringDashboard,
    SessionOptions,
    SessionStartupWindow,
    build_http_camera_url,
    build_result_view,
    discover_local_cameras,
)
from app.host_protocol import HostClient
from app.vision_pipeline import ROIQuality


CAMERA_CONFIG = {"roi_width": 64, "roi_height": 64, "face_margin": 0.2}


class StubROI:
    def __init__(self, roi):
        self.roi = roi
        self.last_quality = ROIQuality(roi is not None, 0.9 if roi is not None else 0.0,
                                       () if roi is not None else ("NO_FACE",))

    def extract(self, _image):
        return self.roi, (10, 12, 80, 80) if self.roi is not None else (0, 0, 0, 0)

    def close(self):
        pass


class ProbeCapture:
    instances = []

    def __init__(self, index, usable=(1, 3)):
        self.index = index
        self.usable = index in usable
        self.released = False
        self.__class__.instances.append(self)

    def isOpened(self):
        return self.usable

    def read(self):
        return (True, np.ones((2, 2, 3), dtype=np.uint8)) if self.usable else (False, None)

    def release(self):
        self.released = True


class DummyStorage:
    def __init__(self, *_args, **_kwargs):
        self.dropped_writes = 0

    def start(self): pass
    def close(self): pass
    def flush(self): return True
    def end_session(self, *_args, **_kwargs): pass


class FakeThread:
    def __init__(self):
        self.alive = False

    def is_alive(self):
        return self.alive


class FakeCamera:
    def __init__(self, source=0):
        self.source = source
        self.latest = queue.Queue(maxsize=1)
        self.thread = FakeThread()
        self.error = ""
        self.backend_name = "test"
        self.reconnect_count = 0
        self.close_calls = 0

    def start(self):
        self.thread.alive = True

    def close(self):
        self.thread.alive = False
        self.close_calls += 1


class EngineeringGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_demo_result_is_deterministic_and_explicitly_simulated(self):
        roi = np.full((64, 64, 3), 127, dtype=np.uint8)
        backend = DemoBackend(CAMERA_CONFIG, roi_extractor=StubROI(roi))
        backend.process_image(np.zeros((120, 160, 3), dtype=np.uint8))
        first = backend.generate_result()
        second = backend.generate_result()
        self.assertEqual(first["logits"], list(DEMO_LOGITS))
        self.assertEqual(first["probabilities"], second["probabilities"])
        self.assertEqual(first["source"], "demo")
        self.assertIs(first["simulated"], True)
        self.assertEqual(first["predicted_class"], "low_vigilant")
        self.assertEqual(first["temporal_state"], "LOW VIGILANT")
        self.assertEqual(first["frame_id"], 1)
        self.assertEqual(second["frame_id"], 2)
        expected = [math.exp(value) / sum(math.exp(x) for x in DEMO_LOGITS) for value in DEMO_LOGITS]
        np.testing.assert_allclose(first["probabilities"], expected, rtol=0, atol=1e-12)

    def test_no_face_produces_no_roi_and_no_result(self):
        backend = DemoBackend(CAMERA_CONFIG, roi_extractor=StubROI(None))
        item = backend.process_image(np.zeros((120, 160, 3), dtype=np.uint8))
        self.assertFalse(item.has_face)
        self.assertIsNone(item.roi_rgb)
        with self.assertRaisesRegex(RuntimeError, "NO FACE DETECTED"):
            backend.generate_result()

    def test_live_and_demo_use_the_same_result_view(self):
        base = {
            "validity": "VALID",
            "logits": [0, 3, -2],
            "probabilities": [0.0471234165, 0.9464991226, 0.0063774609],
            "predicted_class": "low_vigilant",
            "level": "LOW VIGILANT",
        }
        live = build_result_view({**base, "source": "live", "simulated": False})
        demo = build_result_view({**base, "source": "demo", "simulated": True})
        self.assertEqual(live.probabilities, demo.probabilities)
        self.assertEqual(live.raw_class, demo.raw_class)
        self.assertFalse(live.simulated)
        self.assertTrue(demo.simulated)

    def test_renderer_rejects_unmarked_simulation(self):
        with self.assertRaisesRegex(ValueError, "source=demo"):
            build_result_view({
                "source": "live", "simulated": True, "logits": [0, 3, -2],
                "probabilities": [0.0471234165, 0.9464991226, 0.0063774609],
            })

    def test_camera_discovery_is_bounded_and_releases_every_probe(self):
        ProbeCapture.instances.clear()
        cameras = discover_local_cameras(lambda index: ProbeCapture(index), max_index=25)
        self.assertEqual(cameras, [1, 3])
        self.assertEqual([item.index for item in ProbeCapture.instances], list(range(10)))
        self.assertTrue(all(item.released for item in ProbeCapture.instances))
        self.assertEqual(discover_local_cameras(lambda index: ProbeCapture(index, usable=()), 2), [])

    def test_http_camera_url_validation_and_normalization(self):
        self.assertEqual(
            build_http_camera_url("192.168.1.50", 8080, "/video/"),
            "http://192.168.1.50:8080/video",
        )
        self.assertEqual(build_http_camera_url("camera.local", "80", ""), "http://camera.local:80/")
        for args in (("", 80, "video"), ("http://bad", 80, "video"), ("host", 0, "video"),
                     ("host", 80, "../video")):
            with self.assertRaises(ValueError):
                build_http_camera_url(*args)

    def test_startup_mode_and_source_fields_are_unambiguous(self):
        config = (_PROJECT_ROOT / 'code/01_host') / "config" / "project_config.json"
        window = SessionStartupWindow(config, auto_discover=False)
        self.assertFalse(hasattr(window, "runtime"))
        window.mode_combo.setCurrentIndex(0)
        self.assertTrue(window.board_host.isEnabled())
        window.source_combo.setCurrentIndex(0)
        self.assertTrue(window.camera_combo.isEnabled())
        self.assertEqual(window.camera_combo.currentData(), 0)
        self.assertFalse(window.http_host.isEnabled())
        window.source_combo.setCurrentIndex(1)
        self.assertFalse(window.camera_combo.isEnabled())
        self.assertTrue(window.http_host.isEnabled())
        window.mode_combo.setCurrentIndex(1)
        self.assertFalse(window.board_host.isEnabled())
        window.mode_combo.setCurrentIndex(2)
        self.assertFalse(window.source_combo.isEnabled())
        self.assertFalse(window.camera_combo.isEnabled())
        self.assertFalse(window.http_host.isEnabled())
        window.show(); self.app.processEvents(); window.close(); self.app.processEvents()

    def test_one_click_live_start_and_ui_error_containment(self):
        window = self._dashboard(None)
        window.runtime.connect = lambda: True
        window._start_live()
        self.assertTrue(window._live_start_pending)
        self.assertTrue(window.runtime.camera_running)

        window._tick = lambda: (_ for _ in ()).throw(RuntimeError("render failed"))
        window._safe_tick()
        self.assertIn("render failed", window.runtime.state.error)
        self.assertIn("recovered", window.log_view.toPlainText())
        window.close()

    def _dashboard(self, roi):
        config = (_PROJECT_ROOT / 'code/01_host') / "config" / "project_config.json"
        patches = (
            patch("app.host_app.AsyncStorage", DummyStorage),
            patch("app.host_app.FaceROI", lambda *_args, **_kwargs: StubROI(None)),
            patch("app.demo_backend.FaceROI", lambda *_args, **_kwargs: StubROI(None)),
        )
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        window = EngineeringDashboard(
            config, session=SessionOptions(mode="demo", source="image")
        )
        window.runtime.camera = FakeCamera(0)
        window.demo_backend.close()
        window.demo_backend = DemoBackend(CAMERA_CONFIG, roi_extractor=StubROI(roi))
        window.source_kind = "local_camera"
        window.mode_label = "DEMO / WEBCAM / CAMERA 0 / SIMULATED"
        return window

    def test_demo_webcam_never_starts_hostclient_and_releases_capture(self):
        roi = np.full((64, 64, 3), 127, dtype=np.uint8)
        window = self._dashboard(roi)
        window._start_demo_stream()
        self.assertFalse(window.runtime.network_started)
        self.assertIsInstance(window.runtime.client, HostClient)
        window.runtime.camera.latest.put_nowait((np.ones((120, 160, 3), dtype=np.uint8), 1))
        window._pump_demo_stream()
        self.assertEqual(window.demo_backend.frame_id, 1)
        self.assertTrue(window._demo_result["simulated"])
        window._stop_demo_stream()
        self.assertEqual(window.runtime.camera.close_calls, 1)
        window.close()

    def test_demo_webcam_no_face_does_not_advance_frame_id(self):
        window = self._dashboard(None)
        window._start_demo_stream()
        window.runtime.camera.latest.put_nowait((np.ones((120, 160, 3), dtype=np.uint8), 1))
        window._pump_demo_stream()
        self.assertEqual(window.demo_backend.frame_id, 0)
        self.assertIsNone(window._demo_result)
        window.close()

    def test_demo_stream_error_stops_and_releases_capture(self):
        roi = np.full((64, 64, 3), 127, dtype=np.uint8)
        for thread_alive in (False, True):
            window = self._dashboard(roi)
            window._start_demo_stream()
            window.runtime.camera.error = "camera unavailable" if not thread_alive else "camera read failed"
            window.runtime.camera.thread.alive = thread_alive
            window._pump_demo_stream()
            self.assertFalse(window._demo_stream_active)
            self.assertEqual(window.runtime.camera.close_calls, 1)
            self.assertIn("SOURCE ERROR", window.image_status.text())
            window.close()

    def test_dashboard_constructs_without_starting_live_resources(self):
        config = (_PROJECT_ROOT / 'code/01_host') / "config" / "project_config.json"
        with patch("app.host_app.AsyncStorage", DummyStorage), \
                patch("app.host_app.FaceROI", lambda *_args, **_kwargs: StubROI(None)), \
                patch("app.demo_backend.FaceROI", lambda *_args, **_kwargs: StubROI(None)):
            window = EngineeringDashboard(
                config, session=SessionOptions(mode="live", source="local_camera", camera_source=0,
                                               board_host="127.0.0.1", board_port=5000)
            )
            self.assertFalse(window.runtime.network_started)
            self.assertFalse(window.runtime.camera_running)
            self.assertEqual((window.runtime.client.host, window.runtime.client.port), ("127.0.0.1", 5000))
            window.show(); self.app.processEvents(); window.close(); self.app.processEvents()

    def test_dashboard_has_no_floating_labels_or_run_hint(self):
        window = self._dashboard(None)
        window.show(); self.app.processEvents()

        floating_labels = [
            label for label in window.findChildren(QLabel)
            if label.isVisible() and label.geometry().x() == 0 and label.geometry().y() == 0
        ]
        self.assertEqual(floating_labels, [])
        self.assertFalse(window.run_hint.isVisible())
        self.assertEqual(window.run_hint.text(), "")
        for key in ("ARM", "FPGA", "QCFG", "Model", "Frame ID"):
            self.assertGreaterEqual(window.system_values[key].minimumHeight(), 20)

        window.close(); self.app.processEvents()

    def test_pyw_launcher_delegates_to_cli_main(self):
        launcher = ((_PROJECT_ROOT / 'code/01_host') / "run_gui.pyw").read_text(encoding="utf-8")
        self.assertIn("from run_gui import main", launcher)
        self.assertNotIn("EngineeringDashboard", launcher)


if __name__ == "__main__":
    unittest.main()
