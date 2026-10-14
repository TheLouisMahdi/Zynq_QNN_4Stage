
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import unittest
import numpy as np

from golden.golden_int8 import gap_round, maxpool2x2, quantize_input_rgb_u8, requantize, round_shift, saturate_int8

class GoldenTests(unittest.TestCase):
    def test_input_quantization_endpoints(self):
        x = np.array([0, 127, 128, 255], dtype=np.uint8)
        q = quantize_input_rgb_u8(x)
        self.assertEqual(q[0], -127); self.assertEqual(q[-1], 127)

    def test_rounding_is_explicit_and_symmetric(self):
        x = np.array([1,3,-1,-3], dtype=np.int64)
        self.assertEqual(round_shift(x,1).tolist(), [1,2,-1,-2])

    def test_requant_saturation_relu(self):
        a = np.array([-1000, 10, 1000], dtype=np.int64)
        self.assertEqual(requantize(a, 1, 0, True).tolist(), [0,10,127])

    def test_pool_and_gap(self):
        x = np.arange(16, dtype=np.int8).reshape(4,4,1)
        p = maxpool2x2(x)
        self.assertEqual(p[:,:,0].tolist(), [[5,7],[13,15]])
        self.assertEqual(gap_round(p).tolist(), [10])

if __name__ == "__main__": unittest.main()
