
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import csv
import tempfile
import unittest
from pathlib import Path

from model.collect_dataset import append_index


class DatasetCollectionTests(unittest.TestCase):
    def test_append_index_can_resume_prepare_dataset_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dataset_index.csv"
            with path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=["path", "label", "subject", "source_video", "source_frame"])
                writer.writeheader()
                writer.writerow({"path": "a.png", "label": 0, "subject": "s1",
                                 "source_video": "a.mp4", "source_frame": 1})
            append_index(path, [{"path": "b.png", "label": 1, "subject": "s2",
                                 "source_video": "camera:0", "source_frame": 2,
                                 "quality_score": "0.9"}])
            with path.open(newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1]["path"], "b.png")
            self.assertEqual(rows[1]["subject"], "s2")


if __name__ == "__main__":
    unittest.main()
