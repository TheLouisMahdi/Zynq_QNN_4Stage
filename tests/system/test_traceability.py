from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = _PROJECT_ROOT / 'code'
sys.path.insert(0, str(ROOT / "01_host"))

from app.host_app import DashboardState  # noqa: E402
from app.host_protocol import Header, HostClient, Message, MessageType  # noqa: E402
from app.host_storage import AsyncStorage  # noqa: E402


class TraceabilityTests(unittest.TestCase):
    def test_host_adopts_arm_session_and_clears_on_stop(self):
        seen = []
        client = HostClient("127.0.0.1", 1, on_message=seen.append)
        client.set_session(123)
        official = 0x112233445566
        payload = json.dumps({"state": "RUNNING", "session_id": official, "config_version": 1}).encode()
        client._handle_incoming(Message(Header(MessageType.START_ACCEPTED, session_id=official, config_version=1), payload))
        self.assertEqual(client._session_id, official)
        client._handle_incoming(Message(Header(MessageType.STOP_COMPLETED, session_id=official, config_version=1), b"{}"))
        self.assertEqual(client._session_id, 0)
        self.assertEqual(len(seen), 2)

    def test_invalid_never_remains_valid_in_dashboard(self):
        state = DashboardState()
        state.apply_result({"validity": "VALID", "score": 72, "level": "DROWSY", "confidence": .9, "trend": .2})
        self.assertEqual(state.validity, "VALID")
        state.apply_result({"validity": "STALE", "error": "NO_VALID_SAMPLE"})
        self.assertEqual(state.validity, "STALE")
        self.assertIsNone(state.score)
        self.assertEqual(state.level, "—")

    def test_storage_keys_by_official_session_and_frame(self):
        with tempfile.TemporaryDirectory() as td:
            db = AsyncStorage(Path(td) / "history.sqlite3")
            db.start()
            sid = 0x123456
            self.assertTrue(db.start_session(sid, 1, 1000))
            self.assertTrue(db.add_sample(sid, 7, 2000, {"validity": "INVALID"}))
            self.assertTrue(db.end_session(sid, True, 3000))
            self.assertTrue(db.flush())
            time.sleep(0.02)
            rows = db.history(sid)
            sessions = db.sessions()
            db.close()
            self.assertEqual(rows[0]["frame_id"], 7)
            self.assertEqual(rows[0]["validity"], "INVALID")
            self.assertEqual(sessions[0]["session_id"], sid)
            self.assertEqual(sessions[0]["complete"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
