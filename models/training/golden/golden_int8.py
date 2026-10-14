from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import json
from pathlib import Path

import numpy as np

INT8_MIN, INT8_MAX = -128, 127


def round_half_away_from_zero(x: np.ndarray | float) -> np.ndarray:
    a = np.asarray(x, dtype=np.float64)
    return np.where(a >= 0, np.floor(a + 0.5), np.ceil(a - 0.5))


def saturate_int8(x: np.ndarray) -> np.ndarray:
    return np.clip(x, INT8_MIN, INT8_MAX).astype(np.int8)


def quantize_input_rgb_u8(pixels: np.ndarray) -> np.ndarray:
    if pixels.dtype != np.uint8:
        raise TypeError("input pixels must be uint8")
    normalized = pixels.astype(np.float64) * (2.0 / 255.0) - 1.0
    return np.clip(round_half_away_from_zero(normalized * 127.0), -127, 127).astype(np.int8)


def round_shift(x: np.ndarray, shift: int) -> np.ndarray:
    a = np.asarray(x, dtype=np.int64)
    if shift <= 0:
        return a << (-shift)
    offset = 1 << (shift - 1)
    return np.where(a >= 0, (a + offset) >> shift, -(((-a) + offset) >> shift))


def requantize(acc: np.ndarray, multiplier: int, shift: int, relu: bool = True) -> np.ndarray:
    scaled = round_shift(np.asarray(acc, dtype=np.int64) * int(multiplier), int(shift))
    if relu:
        scaled = np.maximum(scaled, 0)
    return saturate_int8(scaled)


def conv2d_same_hwc(x: np.ndarray, w_ohwi: np.ndarray, bias: np.ndarray) -> np.ndarray:
    if x.dtype != np.int8 or w_ohwi.dtype != np.int8:
        raise TypeError("conv inputs and weights must be int8")
    cout, kh, kw, cin = w_ohwi.shape
    if x.ndim != 3 or x.shape[2] != cin or (kh, kw) != (3, 3):
        raise ValueError("expected HWC input and OHWI 3x3 weights")
    pad = np.pad(x.astype(np.int32), ((1, 1), (1, 1), (0, 0)))
    win = np.lib.stride_tricks.sliding_window_view(pad, (kh, kw, cin)).squeeze(axis=2)
    acc = np.tensordot(win, w_ohwi.astype(np.int32), axes=((2, 3, 4), (1, 2, 3)))
    return acc.astype(np.int64) + bias.astype(np.int64).reshape(1, 1, cout)


def maxpool2x2(x: np.ndarray) -> np.ndarray:
    h, w, c = x.shape
    if h % 2 or w % 2:
        raise ValueError("pool input dimensions must be even")
    return x.reshape(h // 2, 2, w // 2, 2, c).max(axis=(1, 3)).astype(np.int8)


def gap_round(x: np.ndarray) -> np.ndarray:
    sums = x.astype(np.int64).sum(axis=(0, 1))
    n = x.shape[0] * x.shape[1]
    out = np.where(sums >= 0, (sums + n // 2) // n, -(((-sums) + n // 2) // n))
    return saturate_int8(out)


def fully_connected(x: np.ndarray, w_oc: np.ndarray, bias: np.ndarray) -> np.ndarray:
    return w_oc.astype(np.int64) @ x.astype(np.int64) + bias.astype(np.int64)


def _read_array(blob: bytes, desc: dict, dtype: str, shape: list[int]) -> np.ndarray:
    offset, size = int(desc["offset"]), int(desc["size"])
    raw = blob[offset:offset + size]
    np_dtype = np.dtype(dtype)
    arr = np.frombuffer(raw, dtype=np_dtype)
    return arr.reshape(shape).copy()


def run_manifest(pixels_rgb_u8: np.ndarray, manifest_path: str | Path) -> np.ndarray:
    manifest_path = Path(manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    blob = (manifest_path.parent / manifest["weights_file"]).read_bytes()
    x = quantize_input_rgb_u8(pixels_rgb_u8)
    for layer in manifest["layers"]:
        op = layer["op"]
        if op == "conv2d":
            w = _read_array(blob, layer["weight"], "i1", layer["weight_shape"])
            b = _read_array(blob, layer["bias"], "<i4", [layer["weight_shape"][0]])
            x = conv2d_same_hwc(x, w, b)
            q = layer["quant"]
            x = requantize(x, q["multiplier"], q["shift"], relu=True)
            x = maxpool2x2(x)
        elif op == "gap":
            x = gap_round(x)
        elif op == "fc":
            w = _read_array(blob, layer["weight"], "i1", layer["weight_shape"])
            b = _read_array(blob, layer["bias"], "<i4", [layer["weight_shape"][0]])
            acc = fully_connected(x, w, b)
            q = layer["quant"]
            x = requantize(acc, q["multiplier"], q["shift"], relu=False)
        else:
            raise ValueError(f"unsupported op: {op}")
    return x
