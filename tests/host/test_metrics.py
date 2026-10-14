
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import tempfile
import unittest
from pathlib import Path

from model.metrics import classification_metrics, write_metrics_bundle
from model.model_pipeline import Record, split_records, subject_independent_folds


class MetricsTests(unittest.TestCase):
    def test_multiclass_metrics_and_artifacts(self):
        metrics = classification_metrics([0, 0, 1, 1, 2, 2], [0, 1, 1, 1, 2, 0], ["a", "b", "c"])
        self.assertAlmostEqual(metrics["accuracy"], 4 / 6)
        self.assertEqual(metrics["confusion_matrix"], [[1, 1, 0], [0, 2, 0], [1, 0, 1]])
        self.assertEqual(metrics["samples"], 6)
        with tempfile.TemporaryDirectory() as tmp:
            write_metrics_bundle(metrics, tmp, "test")
            self.assertTrue((Path(tmp) / "test_metrics.json").is_file())
            self.assertTrue((Path(tmp) / "test_confusion_matrix.csv").is_file())
            self.assertTrue((Path(tmp) / "test_per_class.csv").is_file())

    def test_subject_split_has_no_leakage(self):
        records = [Record(f"{subject}-{label}.jpg", label, subject)
                   for subject in ("s1", "s2", "s3", "s4", "s5") for label in range(3)]
        self.assertEqual(len(subject_independent_folds(records, 5)), 5)
        train, val, test = split_records(records, test_fold=0, val_fold=1, folds=5)
        sets = [{r.subject for r in part} for part in (train, val, test)]
        self.assertFalse(sets[0] & sets[1])
        self.assertFalse(sets[0] & sets[2])
        self.assertFalse(sets[1] & sets[2])

    def test_too_few_subjects_fails_loudly(self):
        records = [Record("a.jpg", 0, "s1"), Record("b.jpg", 1, "s2")]
        with self.assertRaises(ValueError):
            subject_independent_folds(records, 5)


if __name__ == "__main__":
    unittest.main()
