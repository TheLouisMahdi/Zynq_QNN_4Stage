
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import unittest
import json

from app.host_app import DashboardState, HostRuntime
from app.host_protocol import Header, Message, MessageType


class MemoryStorage:
    def __init__(self):
        self.samples = []
        self.events = []

    def add_sample(self, *args, **kwargs):
        self.samples.append((args, kwargs))

    def add_event(self, *args, **kwargs):
        self.events.append((args, kwargs))


class MemoryClient:
    def __init__(self):
        self.sent = []
        self.connected = True

    def send_json(self, message_type, body, **kwargs):
        self.sent.append((message_type, body, kwargs))
        return 13

    def set_session(self, _session_id):
        pass

class DashboardStateTests(unittest.TestCase):
    def test_invalid_never_keeps_valid_result(self):
        s = DashboardState()
        s.apply_result({"validity":"VALID","score":0.7,"level":"DROWSY","confidence":0.9,"trend":0.2})
        self.assertEqual(s.level, "DROWSY")
        s.apply_result({"validity":"STALE"})
        self.assertIsNone(s.score); self.assertEqual(s.level, "—"); self.assertEqual(s.validity, "STALE")

    def test_valid_result_keeps_raw_inference_fields(self):
        s = DashboardState()
        s.apply_result({"validity": "VALID", "score": 10, "level": "NORMAL",
                        "confidence": .8, "trend": .1, "job_id": 4,
                        "logits": [1, 2, 3], "probabilities": [.1, .2, .7]})
        self.assertEqual(s.job_id, 4)
        self.assertEqual(s.logits, [1, 2, 3])
        self.assertEqual(s.probabilities, [.1, .2, .7])

    def test_runtime_rejects_old_or_wrong_session_results(self):
        runtime = HostRuntime.__new__(HostRuntime)
        runtime._init_control()
        runtime.session_id = 10
        runtime.config_version = 1
        runtime.frame_id = 3
        runtime.last_result_frame_id = 2
        runtime.pending_frames = {3: 1}
        runtime.state = DashboardState()
        runtime.cfg = {"ui": {"trend_points": 10}}
        runtime.storage = MemoryStorage()
        payload = json.dumps({"validity": "VALID", "score": 1, "level": "NORMAL",
                              "confidence": .5, "trend": 0}).encode()
        wrong = Message(Header(MessageType.APPLICATION_RESULT, session_id=11, frame_id=3,
                               config_version=1), payload)
        with self.assertRaisesRegex(ValueError, "session/config"):
            runtime._process_result(wrong)
        old = Message(Header(MessageType.APPLICATION_RESULT, session_id=10, frame_id=1,
                             config_version=1), payload)
        with self.assertRaisesRegex(ValueError, "stale or duplicate"):
            runtime._process_result(old)
        self.assertEqual(runtime.state.validity, "ERROR")
        self.assertEqual(runtime.storage.samples, [])

    def test_start_is_sent_only_after_config_is_accepted(self):
        runtime = HostRuntime.__new__(HostRuntime)
        runtime._init_control()
        runtime._config_request_id = 12
        runtime.cfg = {}
        runtime._start_request_id = 0
        runtime._start_after_config = True
        runtime.config_version = 1
        runtime.client = MemoryClient()
        runtime.state = DashboardState()
        response = Message(
            Header(MessageType.CONFIG_RESPONSE, request_id=12, config_version=1),
            b'{"accepted":true,"config_version":1}',
        )
        runtime._process_message(response)
        self.assertEqual(runtime._config_request_id, 0)
        self.assertEqual(runtime._start_request_id, 13)
        self.assertEqual(runtime.client.sent[0][0], MessageType.START_REQUEST)

    def test_start_uses_already_accepted_config_without_resending_it(self):
        runtime = HostRuntime.__new__(HostRuntime)
        runtime._init_control()
        runtime.cfg = {}
        runtime.client = MemoryClient()
        runtime.state = DashboardState()
        runtime.session_id = 0
        runtime.config_version = 1
        runtime.config_loaded = True
        runtime._config_request_id = 0
        runtime._start_request_id = 0
        runtime._start_after_config = False
        self.assertTrue(runtime.start_session())
        self.assertEqual(runtime._start_request_id, 13)
        self.assertEqual([item[0] for item in runtime.client.sent], [MessageType.START_REQUEST])

if __name__ == "__main__": unittest.main()
