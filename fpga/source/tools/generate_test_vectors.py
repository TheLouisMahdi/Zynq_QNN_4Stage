#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve()
DEFAULT_HOST = _PROJECT_ROOT / "code/01_host"


def import_host(host_dir: Path):
    sys.path.insert(0, str(host_dir))
    from model.model_pipeline import TinyFatigueCNN, export_quantized
    from golden.golden_int8 import (
        conv2d_same_hwc, maxpool2x2, quantize_input_rgb_u8, requantize, run_manifest,
    )
    return TinyFatigueCNN, export_quantized, conv2d_same_hwc, maxpool2x2, quantize_input_rgb_u8, requantize, run_manifest


def array_from_blob(blob: bytes, desc: dict, dtype: str, shape: list[int]) -> np.ndarray:
    start, size = int(desc["offset"]), int(desc["size"])
    return np.frombuffer(blob[start:start + size], dtype=np.dtype(dtype)).reshape(shape).copy()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--host-dir", type=Path, default=DEFAULT_HOST)
    p.add_argument("--out", type=Path, default=_PROJECT_ROOT / "tests/fpga/vectors")
    args = p.parse_args()
    TinyCNN, export_quantized, conv2d, pool, quantize, requantize, run_manifest = import_host(args.host_dir)
    from pack_model import pack

    args.out.mkdir(parents=True, exist_ok=True)
    pixels = ((np.arange(64 * 64 * 3, dtype=np.uint32) * 37 + 11) % 256).astype(np.uint8).reshape(64, 64, 3)
    qinput = quantize(pixels)
    (args.out / "input.bin").write_bytes(qinput.tobytes())

    for name, seed, version in (("a", 11, 1), ("b", 29, 2)):
        model_dir = args.out / f"model_{name}"
        torch.manual_seed(seed)
        model = TinyCNN().eval()
        manifest_path, weights_path = export_quantized(model, model_dir, model_version=f"test-{name}")
        config_path = args.out / f"config_{name}.qcfg"
        pack(manifest_path, config_path, version)
        expected = run_manifest(pixels, manifest_path).astype("<i4")
        (args.out / f"expected_{name}.bin").write_bytes(expected.tobytes())

        manifest = json.loads(manifest_path.read_text())
        blob = weights_path.read_bytes()
        layer = manifest["layers"][0]
        w = array_from_blob(blob, layer["weight"], "i1", layer["weight_shape"])
        b = array_from_blob(blob, layer["bias"], "<i4", [16])
        first = conv2d(qinput, w, b)
        q = layer["quant"]
        first = pool(requantize(first, q["multiplier"], q["shift"], relu=True))
        (args.out / f"conv1_expected_{name}.bin").write_bytes(first.tobytes())

    print(f"vectors written under {args.out}")


if __name__ == "__main__":
    main()
