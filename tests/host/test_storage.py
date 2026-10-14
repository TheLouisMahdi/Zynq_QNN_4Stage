
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import tempfile
import unittest
from pathlib import Path

from app.host_storage import AsyncStorage

class StorageTests(unittest.TestCase):
    def test_creates_missing_parent_directory(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "new" / "runtime" / "history.sqlite3"
            storage = AsyncStorage(path, 4)
            storage.close()
            self.assertTrue(path.is_file())

    def test_session_sample_event_flow(self):
        with tempfile.TemporaryDirectory() as d:
            s = AsyncStorage(Path(d)/"test.sqlite3", 16); s.start()
            self.assertTrue(s.start_session(1, 3, 100))
            self.assertTrue(s.add_sample(
                1, 10, 200,
                {"validity":"VALID","score":0.4,"level":"ALERT","confidence":0.8,
                 "trend":0.1,"job_id":7,"logits":[1,2,3],"probabilities":[.1,.2,.7]},
                config_version=3, capture_timestamp_us=150, received_timestamp_us=250,
            ))
            self.assertTrue(s.add_event(1, "INFO", "test", {"x":1}, 250))
            self.assertTrue(s.end_session(1, True, 300)); self.assertTrue(s.flush())
            rows = s.history(1); sessions = s.sessions(); s.close()
            self.assertEqual(rows[0]["frame_id"], 10)
            self.assertEqual(rows[0]["job_id"], 7)
            self.assertEqual(rows[0]["config_version"], 3)
            self.assertEqual(rows[0]["capture_timestamp_us"], 150)
            self.assertEqual(sessions[0]["incomplete"], 0)

if __name__ == "__main__": unittest.main()
