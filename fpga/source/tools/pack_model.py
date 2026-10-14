#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import argparse
import json
import struct
import zlib
import hashlib
import math
from pathlib import Path

MAGIC = b"QCFG"
FORMAT_VERSION = 1
HEADER_BYTES = 32
DESC_BYTES = 32
LAYER_COUNT = 4
FLAG_RELU = 1
FLAG_POOL2 = 2
OP_CONV_POOL = 1
OP_FC = 2

EXPECTED = [
    ("conv2d", 64, 64, 3, 16, 3, FLAG_RELU | FLAG_POOL2),
    ("conv2d", 32, 32, 16, 32, 3, FLAG_RELU | FLAG_POOL2),
    ("conv2d", 16, 16, 32, 64, 3, FLAG_RELU | FLAG_POOL2),
    ("fc", 1, 1, 64, 3, 1, 0),
]


def _numeric_layers(manifest: dict) -> list[dict]:
    return [layer for layer in manifest["layers"] if layer["op"] in ("conv2d", "fc")]


def pack(manifest_path: Path, output_path: Path, config_version: int) -> None:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    weights = (manifest_path.parent / manifest["weights_file"]).read_bytes()
    if hashlib.sha256(weights).hexdigest() != manifest['weights_sha256']:
        raise ValueError('weights SHA256 mismatch')
    if config_version <= 0 or config_version > 0xFFFFFFFF:
        raise ValueError('config version must fit nonzero uint32')
    if manifest["input"]["shape"] != [64, 64, 3]:
        raise ValueError("only the finalized 64x64x3 baseline envelope is supported")
    layers = _numeric_layers(manifest)
    if len(layers) != LAYER_COUNT:
        raise ValueError("expected three conv layers plus one FC layer")

    descs = bytearray()
    payload = bytearray()
    cursor = 0
    for idx, (layer, expected) in enumerate(zip(layers, EXPECTED)):
        op, h, width, cin, cout, kernel, flags = expected
        if layer["op"] != op:
            raise ValueError(f"layer {idx}: expected {op}")
        shape = layer["weight_shape"]
        if op == "conv2d":
            expected_shape = [cout, 3, 3, cin]
            op_code = OP_CONV_POOL
        else:
            expected_shape = [cout, cin]
            op_code = OP_FC
        if shape != expected_shape:
            raise ValueError(f"layer {idx}: shape {shape} != {expected_shape}")
        weight_desc = layer["weight"]
        bias_desc = layer["bias"]
        if int(weight_desc["offset"]) != cursor:
            raise ValueError("weights.bin must use the Stage-1 contiguous layer order")
        w_raw = weights[weight_desc["offset"]:weight_desc["offset"] + weight_desc["size"]]
        if len(w_raw) != math.prod(expected_shape) or weight_desc['size'] != len(w_raw):
            raise ValueError('weight byte count does not match the fixed layer shape')
        cursor += len(w_raw)
        if int(bias_desc["offset"]) != cursor:
            raise ValueError("bias must immediately follow its layer weights")
        b_raw = weights[bias_desc["offset"]:bias_desc["offset"] + bias_desc["size"]]
        cursor += len(b_raw)
        if len(b_raw) != cout * 4:
            raise ValueError("bias must be little-endian int32")
        q = layer["quant"]
        if q.get("zero_point", 0) != 0 or q.get("rounding") != "nearest_ties_away_from_zero":
            raise ValueError("numeric contract mismatch")
        descs.extend(struct.pack(
            "<IHHHHHHIIii", int(op_code), int(h), int(width), int(cin), int(cout), int(kernel), int(flags),
            int(len(w_raw)), int(cout), int(q["multiplier"]), int(q["shift"])
        ))
        payload.extend(w_raw)
        payload.extend(b_raw)

    if cursor != len(weights):
        raise ValueError("unexpected trailing bytes in weights.bin")
    body = bytes(descs + payload)
    total_bytes = HEADER_BYTES + len(body)
    header = struct.pack(
        "<4sHHIIIIII", MAGIC, FORMAT_VERSION, DESC_BYTES, config_version,
        total_bytes, zlib.crc32(body) & 0xFFFFFFFF, LAYER_COUNT, 0, 0
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(header + body)
    print(f"wrote {output_path} ({total_bytes} bytes, config_version={config_version})")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("manifest", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--config-version", type=int, required=True)
    args = p.parse_args()
    if args.config_version <= 0:
        raise SystemExit("config version must be > 0")
    pack(args.manifest, args.output, args.config_version)


if __name__ == "__main__":
    main()
