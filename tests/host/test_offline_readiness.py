
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import json
import queue
import sqlite3
import tempfile
import threading
import time
import zlib
import struct
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from app.host_app import HostRuntime, DashboardState
from app.host_protocol import Header, Message, MessageType
from app.host_storage import AsyncStorage
from app.model_bundle import verify_qcfg_manifest


class Client:
    connected = True
    session = 10
    reconnects = 0
    def request_reconnect(self): self.reconnects += 1; self.connected = False
    def set_session(self, session): self.session = session
    def queue_visual(self, *args, **kwargs): self.frames.append(kwargs['frame_id'])
    def __init__(self): self.frames = []


def runtime():
    r = HostRuntime.__new__(HostRuntime)
    r._init_control()
    r.cfg = {'ui': {'trend_points': 10}, 'network': {'command_timeout_s': 2},
             'temporal_display': {'stale_after_ms': 500}}
    r.state = DashboardState(session_id=10)
    r.client = Client()
    r.storage = SimpleNamespace(end_session=lambda *a, **k: None,
                                add_event=lambda *a, **k: None,
                                add_sample=lambda *a, **k: None, last_error=None, dropped_writes=0)
    r.session_id = 10; r.frame_id = 3; r.last_result_frame_id = 0
    r.config_version = 1; r.config_loaded = True; r.pending_frames = {}
    r._config_request_id = r._start_request_id = r._stop_request_id = 0
    r._start_after_config = r._disconnect_pending = False
    r.messages = queue.Queue(maxsize=2)
    r.manifest = {'classes': ['alert', 'low_vigilant', 'drowsy']}
    r.camera = SimpleNamespace(error='', thread=None, backend_name='test', latest=queue.Queue(maxsize=1))
    r.roi = SimpleNamespace(extract=lambda image: (image, (0, 0, 64, 64)),
        last_quality=SimpleNamespace(valid=True, score=1, flags=()))
    return r


class OfflineReadinessTests(unittest.TestCase):
    def test_qcfg_with_valid_crc_must_match_model_descriptors(self):
        root = _PROJECT_ROOT / 'code/04_system/config'
        blob = (root/'config_v1.qcfg').read_bytes()
        verify_qcfg_manifest(root/'model_manifest.json', blob, 1)
        changed = bytearray(blob)
        changed[56] ^= 1
        struct.pack_into('<I', changed, 16, zlib.crc32(changed[32:]) & 0xFFFFFFFF)
        with self.assertRaisesRegex(ValueError, 'does not match'):
            verify_qcfg_manifest(root/'model_manifest.json', bytes(changed), 1)

    def test_old_capture_cannot_become_fresh_valid(self):
        r = runtime(); r._capture_times[1] = time.monotonic() - 1
        r._process_result(Message(Header(MessageType.APPLICATION_RESULT, session_id=10,
            config_version=1, frame_id=1), b'{"validity":"VALID","score":42}'))
        self.assertEqual(r.state.validity, 'STALE')
        self.assertIsNone(r.state.score)

    def test_error_and_disconnect_clear_inference_fields(self):
        for event in ('error', 'disconnect'):
            r = runtime()
            r.state.apply_result({'validity': 'VALID', 'score': 99, 'probabilities': [.1, .2, .7]})
            if event == 'error':
                r._process_message(Message(Header(MessageType.ERROR_EVENT), b'{"error":"DMA"}'))
            else: r._on_state('DISCONNECTED: cable')
            self.assertEqual(r.state.validity, 'ERROR')
            self.assertIsNone(r.state.score)
            self.assertEqual(r.state.probabilities, [])

    def test_monotonic_stale_and_result_rate(self):
        r = runtime()
        with patch('app.host_app.time.monotonic', return_value=10):
            r._process_result(Message(Header(MessageType.APPLICATION_RESULT, session_id=10,
                config_version=1, frame_id=1), b'{"validity":"VALID","score":42}'))
            r._watchdogs()
            self.assertEqual(r.state.fps, 1)
        with patch('app.host_app.time.monotonic', return_value=10.501): r._watchdogs()
        self.assertEqual(r.state.validity, 'STALE')
        self.assertIsNone(r.state.score)

    def test_all_command_deadlines_force_reconciliation(self):
        for name in ('config', 'start', 'stop'):
            r = runtime()
            setattr(r, '_' + name + '_request_id', 13)
            r._deadlines[name] = time.monotonic() - .01
            r._watchdogs()
            self.assertEqual(getattr(r, '_' + name + '_request_id'), 0)
            self.assertEqual(r.client.reconnects, 1)
            self.assertEqual(r.session_id, 0)
            r._process_message(Message(Header(MessageType.START_ACCEPTED, session_id=50,
                request_id=13, config_version=1), b'{}'))
            self.assertEqual(r.session_id, 0)

    def test_old_stop_does_not_end_new_session(self):
        r = runtime(); r._stop_request_id = 20
        r._process_message(Message(Header(MessageType.STOP_COMPLETED, session_id=10, request_id=19), b'{}'))
        self.assertEqual(r.session_id, 10)

    def test_recovery_state_clears_host_and_client_session(self):
        r = runtime()
        r._process_message(Message(Header(MessageType.SESSION_STATE), b'{"state":"READY"}'))
        self.assertEqual(r.session_id, 0); self.assertEqual(r.client.session, 0)

    def test_message_overflow_is_visible_and_reconnects(self):
        r = runtime()
        for _ in range(3): r._on_message(Message(Header(MessageType.HEARTBEAT_ACK), b'{}'))
        r._watchdogs()
        self.assertIn('overflow', r.state.error)
        self.assertEqual(r.client.reconnects, 1)

    def test_pipeline_runs_without_repaint(self):
        r = runtime(); r._start_worker()
        try:
            for _ in range(12):
                r.camera.latest.put((np.zeros((64, 64, 3), dtype=np.uint8), time.time_ns() // 1000))
                time.sleep(.025)
            deadline = time.monotonic() + 1
            while len(r.client.frames) < 12 and time.monotonic() < deadline: time.sleep(.01)
            self.assertEqual(len(r.client.frames), 12)
        finally:
            r._worker_stop.set(); r._worker.join(1); r._roi_worker.join(1)
        self.assertFalse(r._worker.is_alive())

    def test_slow_roi_does_not_block_freshness_watchdog(self):
        r = runtime(); entered = threading.Event(); release = threading.Event()
        def slow(image):
            entered.set(); release.wait(2); return image, (0, 0, 64, 64)
        r.roi.extract = slow
        r.state.apply_result({'validity': 'VALID', 'score': 99})
        r._last_valid_at = time.monotonic()
        r._start_worker()
        try:
            r.camera.latest.put((np.zeros((64, 64, 3), dtype=np.uint8), time.time_ns()//1000))
            self.assertTrue(entered.wait(1))
            time.sleep(.6)
            self.assertEqual(r.state.validity, 'STALE')
            self.assertIsNone(r.state.score)
        finally:
            release.set(); r._worker_stop.set(); r._worker.join(1); r._roi_worker.join(1)

    def test_sqlite_failure_and_dropped_write_are_not_successful_flush(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = AsyncStorage(Path(directory) / 'test.db', queue_depth=1)
            storage.start()
            storage._put('INSERT INTO missing_table VALUES(?)', (1,))
            self.assertFalse(storage.flush())
            self.assertIsNotNone(storage.last_error)
            self.assertFalse(storage.close())
            storage = AsyncStorage(Path(directory) / 'other.db', queue_depth=1)
            self.assertTrue(storage.add_event(None, 'INFO', 'first', {}))
            self.assertFalse(storage.add_event(None, 'INFO', 'second', {}))
            storage.start(); self.assertFalse(storage.flush()); storage.close()


if __name__ == '__main__': unittest.main()
