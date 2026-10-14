from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(r"D:\Zynq_QNN_Build_4Stage")
HOST = ROOT / "01_host"
VECTORS = ROOT / "03_fpga_pl" / "tests" / "vectors"

sys.path.insert(0, str(HOST))

from golden.golden_int8 import (
    conv2d_same_hwc,
    maxpool2x2,
    quantize_input_rgb_u8,
    requantize,
    run_manifest,
)


def array_from_blob(blob: bytes, desc: dict, dtype: str, shape: list[int]) -> np.ndarray:
    start = int(desc["offset"])
    size = int(desc["size"])
    return np.frombuffer(
        blob[start:start + size],
        dtype=np.dtype(dtype),
    ).reshape(shape).copy()


def make_input(index: int, rng: np.random.Generator) -> np.ndarray:
    shape = (64, 64, 3)

    if index == 0:
        return np.zeros(shape, dtype=np.uint8)

    if index == 1:
        return np.full(shape, 255, dtype=np.uint8)

    if index == 2:
        return np.full(shape, 127, dtype=np.uint8)

    if index == 3:
        return np.full(shape, 128, dtype=np.uint8)

    if index == 4:
        y, x = np.indices((64, 64))
        v = (((x + y) & 1) * 255).astype(np.uint8)
        return np.repeat(v[:, :, None], 3, axis=2)

    if index == 5:
        a = np.empty(shape, dtype=np.uint8)
        a[:, :, 0] = 0
        a[:, :, 1] = 127
        a[:, :, 2] = 255
        return a

    return rng.integers(
        0, 256,
        size=shape,
        dtype=np.uint8,
    )


def prepare_model(tag: str):
    model_dir = VECTORS / f"model_{tag}"
    manifest_path = model_dir / "model_manifest.json"
    weights_path = model_dir / "weights.bin"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    blob = weights_path.read_bytes()

    layer = manifest["layers"][0]

    w = array_from_blob(
        blob,
        layer["weight"],
        "i1",
        layer["weight_shape"],
    )

    b = array_from_blob(
        blob,
        layer["bias"],
        "<i4",
        [16],
    )

    return manifest_path, layer, w, b


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--conv-count", type=int, default=100)
    parser.add_argument("--seed", type=int, default=20260928)
    args = parser.parse_args()

    if args.conv_count > args.count:
        raise ValueError("conv-count cannot exceed count")

    args.out.mkdir(parents=True, exist_ok=True)

    models = {}
    for tag in ("a", "b"):
        models[tag] = prepare_model(tag)

    rng = np.random.default_rng(args.seed)

    input_file = open(args.out / "inputs_q.bin", "wb")
    full_files = {
        tag: open(args.out / f"full_{tag}.bin", "wb")
        for tag in ("a", "b")
    }
    conv_files = {
        tag: open(args.out / f"conv1_{tag}.bin", "wb")
        for tag in ("a", "b")
    }

    try:
        for i in range(args.count):
            pixels = make_input(i, rng)
            qinput = quantize_input_rgb_u8(pixels)

            input_file.write(qinput.astype(np.int8, copy=False).tobytes())

            for tag in ("a", "b"):
                manifest_path, layer, w, b = models[tag]

                full = run_manifest(
                    pixels,
                    manifest_path,
                ).astype("<i4")

                full_files[tag].write(full.tobytes())

                if i < args.conv_count:
                    first = conv2d_same_hwc(qinput, w, b)

                    q = layer["quant"]

                    first = requantize(
                        first,
                        q["multiplier"],
                        q["shift"],
                        relu=True,
                    )

                    first = maxpool2x2(first)

                    conv_files[tag].write(
                        first.astype(np.int8, copy=False).tobytes()
                    )

            if (i + 1) % 25 == 0 or i + 1 == args.count:
                print(f"Golden generated: {i + 1}/{args.count}")

    finally:
        input_file.close()

        for f in full_files.values():
            f.close()

        for f in conv_files.values():
            f.close()

    meta = {
        "count": args.count,
        "conv_count": args.conv_count,
        "seed": args.seed,
        "input_bytes_per_vector": 64 * 64 * 3,
        "conv1_bytes_per_vector": 32 * 32 * 16,
        "full_outputs_per_vector": 3,
        "configs": ["a", "b"],
    }

    (args.out / "metadata.json").write_text(
        json.dumps(meta, indent=2),
        encoding="utf-8",
    )

    print("Golden regression generation: PASS")


if __name__ == "__main__":
    main()
