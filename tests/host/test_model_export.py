
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import json
import tempfile
import unittest
from pathlib import Path

try:
    import torch
except ImportError:
    torch = None

from model.model_pipeline import TinyFatigueCNN, export_quantized, calibrate_activation_scales
from golden.golden_int8 import run_manifest
import numpy as np

@unittest.skipIf(torch is None, "PyTorch not installed")
class ModelExportTests(unittest.TestCase):
    def test_calibration_includes_later_batches(self):
        class IdentityNetwork(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.features = torch.nn.Sequential(*[torch.nn.Identity() for _ in range(8)])
                self.fc = torch.nn.Identity()
            def forward(self, x): return self.fc(self.features(x))
        model = IdentityNetwork()
        loader = [(torch.zeros(512, 1), None), (torch.full((512, 1), 100.), None)]
        scales = calibrate_activation_scales(model, loader, max_batches=2, sample_limit=16)
        self.assertTrue(all(scale > .7 for scale in scales))
        self.assertEqual(model._zqnn_calibration_stats['samples'], 1024)
        self.assertEqual(model._zqnn_calibration_stats['batches'], 2)
    def test_export_manifest_and_weights(self):
        with tempfile.TemporaryDirectory() as d:
            torch.manual_seed(1)
            manifest, weights = export_quantized(TinyFatigueCNN().eval(), d)
            self.assertTrue(manifest.exists() and weights.exists())
            m = json.loads(manifest.read_text())
            self.assertEqual(m["input"]["shape"], [64,64,3])
            self.assertEqual([l["op"] for l in m["layers"]], ["conv2d","conv2d","conv2d","gap","fc"])
            self.assertGreater(weights.stat().st_size, 20000)
            pixels = (np.arange(64*64*3, dtype=np.uint32).reshape(64,64,3) % 256).astype(np.uint8)
            y1 = run_manifest(pixels, manifest)
            y2 = run_manifest(pixels, manifest)
            self.assertTrue(np.array_equal(y1, y2))
            self.assertEqual(y1.shape, (3,))
            self.assertEqual(m["calibration"]["method"], "fixed-demo-scales")

    def test_export_accepts_calibrated_scales(self):
        with tempfile.TemporaryDirectory() as d:
            torch.manual_seed(2)
            manifest, _ = export_quantized(
                TinyFatigueCNN().eval(), d, activation_scales=[0.01, 0.02, 0.03, 1/32],
                calibration={"method": "unit-test", "dataset_calibrated": True},
            )
            data = json.loads(manifest.read_text())
            numeric = [x for x in data["layers"] if x["op"] in ("conv2d", "fc")]
            self.assertEqual([x["quant"]["output_scale"] for x in numeric], [0.01, 0.02, 0.03, 1/32])
            self.assertTrue(data["calibration"]["dataset_calibrated"])

    def test_export_rejects_output_scale_incompatible_with_arm(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, "output scale"):
                export_quantized(
                    TinyFatigueCNN().eval(), d,
                    activation_scales=[0.01, 0.02, 0.03, 0.04],
                )

if __name__ == "__main__": unittest.main()
