
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import sys
import unittest
from unittest.mock import patch
import numpy as np
import cv2
import run_gui
from app.vision_pipeline import CameraWorker


class LiveLaunchTests(unittest.TestCase):
    def test_local_webcam_zero_reaches_live_session_and_autostart(self):
        with patch.object(sys,'argv',['run_gui.py','--live','--autostart','--camera','0']), \
             patch.object(run_gui,'launch_application',return_value=0) as launch:
            self.assertEqual(run_gui.main(),0)
            options=launch.call_args.kwargs
            self.assertEqual(options['session'].mode,'live')
            self.assertEqual(options['session'].source,'local_camera')
            self.assertEqual(options['session'].camera_source,0)
            self.assertTrue(options['auto_start'])

    def test_live_url_and_autostart_reach_real_session(self):
        with patch.object(sys, 'argv', ['run_gui.py', '--live', '--autostart', '--camera-url',
                                      'rtsp://camera.example/stream', '--board-host', '192.168.1.10']), \
             patch.object(run_gui, 'launch_application', return_value=0) as launch:
            self.assertEqual(run_gui.main(), 0)
            options = launch.call_args.kwargs
            self.assertTrue(options['auto_start'])
            self.assertEqual(options['session'].mode, 'live')
            self.assertEqual(options['session'].camera_source, 'rtsp://camera.example/stream')

    def test_live_and_demo_or_setup_autostart_are_rejected(self):
        for args in (['--demo', '--live'], ['--demo', '--autostart'], ['--setup', '--autostart'],
                     ['--live', '--camera-url', 'file:///secret'], ['--live', '--camera-url', 'rtsp://camera:bad/live']):
            with patch.object(sys, 'argv', ['run_gui.py', *args]), self.assertRaises(SystemExit) as caught:
                run_gui.main()
            self.assertEqual(caught.exception.code, 2)

    def test_network_capture_uses_open_and_read_deadlines(self):
        with patch.object(cv2, 'VideoCapture') as factory:
            cam = CameraWorker({'source': 'rtsp://camera/live'})
            cam._make_capture(cv2.CAP_FFMPEG)
            self.assertEqual(factory.call_args.args[1], cv2.CAP_FFMPEG)
            params = dict(zip(factory.call_args.args[2][::2], factory.call_args.args[2][1::2]))
            self.assertEqual(params[cv2.CAP_PROP_OPEN_TIMEOUT_MSEC], 3000)
            self.assertEqual(params[cv2.CAP_PROP_READ_TIMEOUT_MSEC], 1000)
            self.assertEqual(cam._candidate_backends(), (cv2.CAP_FFMPEG,))

    def test_network_camera_recovers_after_initial_open_failure(self):
        captures = []
        class Capture:
            def __init__(self, opened): self.opened = opened; self.released = False
            def isOpened(self): return self.opened
            def release(self): self.released = True
            def set(self, *_): pass
            def getBackendName(self): return 'test'
            def read(self):
                cam.stop_event.set()
                return True, np.ones((32, 32, 3), dtype=np.uint8)
        def factory(*_):
            cap = Capture(bool(captures)); captures.append(cap); return cap
        cam = CameraWorker({'source': 'http://camera/video', 'reconnect_delay_s': 0.05}, capture_factory=factory)
        cam.start(); cam.thread.join(2); cam.close()
        self.assertFalse(cam.thread.is_alive())
        self.assertEqual(cam.reconnect_count, 1)
        self.assertTrue(all(cap.released for cap in captures))
        self.assertEqual(cam.error, '')
        self.assertEqual(cam.latest.qsize(), 1)


if __name__ == '__main__': unittest.main()
