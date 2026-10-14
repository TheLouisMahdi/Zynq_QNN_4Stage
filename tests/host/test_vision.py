
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import unittest
import numpy as np

from app.host_app import CameraWorker, DashboardState, FaceROI
from app.vision_pipeline import ROIQualityGate, parse_camera_source

class ClosedCapture:
    def set(self, *_): return False
    def isOpened(self): return False
    def release(self): pass

class VisionTests(unittest.TestCase):
    def test_blank_frame_is_cleanly_rejected(self):
        roi = FaceROI(64, 64, 0.2)
        sample, geom = roi.extract(np.zeros((240, 320, 3), dtype=np.uint8))
        self.assertIsNone(sample)
        self.assertEqual(geom, (0, 0, 0, 0))

    def test_unavailable_camera_reports_error(self):
        cam = CameraWorker(
            {"index": 0, "width": 64, "height": 64, "queue_depth": 1},
            capture_factory=lambda _: ClosedCapture(),
        )
        cam.start(); cam.thread.join(timeout=1); cam.close()
        self.assertEqual(cam.error, "camera unavailable")

    def test_camera_backend_exception_is_contained(self):
        def broken_capture(*_args):
            raise RuntimeError("driver failed")

        cam = CameraWorker(
            {"index": 0, "width": 64, "height": 64, "queue_depth": 1},
            capture_factory=broken_capture,
        )
        cam.start(); cam.thread.join(timeout=1); cam.close()
        self.assertIn("camera failure", cam.error)

    def test_dashboard_has_disconnected_state(self):
        self.assertEqual(DashboardState().connection, "DISCONNECTED")

    def test_camera_sources_support_index_path_and_stream(self):
        self.assertEqual(parse_camera_source("2"), 2)
        self.assertEqual(parse_camera_source(1), 1)
        self.assertEqual(parse_camera_source("rtsp://camera/live"), "rtsp://camera/live")
        self.assertEqual(parse_camera_source("sample.mp4"), "sample.mp4")

    def test_quality_gate_rejects_blank_and_accepts_textured_roi(self):
        gate = ROIQualityGate()
        blank = gate.evaluate(np.zeros((64, 64, 3), dtype=np.uint8))
        self.assertFalse(blank.valid)
        self.assertIn("ROI_UNDEREXPOSED", blank.flags)
        rng = np.random.default_rng(7)
        textured = gate.evaluate(rng.integers(30, 225, size=(64, 64, 3), dtype=np.uint8))
        self.assertTrue(textured.valid)
        self.assertGreaterEqual(textured.score, 0.45)

if __name__ == "__main__": unittest.main()
