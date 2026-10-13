from pathlib import Path
import subprocess
import sys

import cv2
import numpy as np

ROOT = Path(r"D:\Zynq_QNN_Build_4Stage")
HOST = ROOT / "01_host"
WORK = ROOT / "03_fpga_pl" / "generated" / "final_e2e"

sys.path.insert(0, str(HOST))

from app.vision_pipeline import FaceROI
from golden.golden_int8 import run_manifest

manifest = (
    ROOT / "03_fpga_pl" / "tests" /
    "vectors" / "model_a" / "model_manifest.json"
)

temporal_exe = WORK / "temporal_e2e.exe"

print("===== FINAL HARDWARE-FREE E2E =====")

if not temporal_exe.exists():
    raise RuntimeError("TEMPORAL executable missing")

cam = cv2.VideoCapture(0)

if not cam.isOpened():
    raise RuntimeError("FINAL E2E: FAIL - camera unavailable")

roi = FaceROI(64, 64, 0.2)

rgb = None
quality = None
geom = None

try:
    for _ in range(150):
        ok, frame = cam.read()

        if not ok or frame is None:
            continue

        sample, g = roi.extract(frame)

        if sample is None:
            continue

        q = roi.last_quality

        if (
            sample.shape == (64, 64, 3)
            and sample.dtype == np.uint8
            and q.valid
        ):
            rgb = sample
            quality = q
            geom = g
            break

finally:
    cam.release()
    roi.close()

if rgb is None:
    raise RuntimeError(
        "FINAL E2E: FAIL - no valid face ROI captured"
    )

print("PASS real camera frame")
print("PASS FaceROI")
print("PASS RGB contract: 64x64x3 uint8")
print("ROI geometry =", geom)
print("ROI quality =", quality.score)

logits = np.asarray(
    run_manifest(rgb, manifest),
    dtype=np.float64
).reshape(-1)

if logits.size != 3:
    raise RuntimeError(
        f"FINAL E2E: FAIL - expected 3 logits, got {logits.size}"
    )

if not np.all(np.isfinite(logits)):
    raise RuntimeError("FINAL E2E: FAIL - invalid logits")

print("PASS Golden INT8 CNN")
print("logits =", logits.astype(np.int64).tolist())

# Stable softmax
z = logits - np.max(logits)
probabilities = np.exp(z)
probabilities /= probabilities.sum()

if (
    not np.all(np.isfinite(probabilities))
    or abs(float(probabilities.sum()) - 1.0) > 1e-6
):
    raise RuntimeError("FINAL E2E: FAIL - softmax")

print("PASS probability conversion")
print("probabilities =", probabilities.tolist())

result = subprocess.run(
    [
        str(temporal_exe),
        f"{probabilities[0]:.9f}",
        f"{probabilities[1]:.9f}",
        f"{probabilities[2]:.9f}",
    ],
    text=True,
    capture_output=True,
)

if result.stdout:
    print(result.stdout.strip())

if result.returncode != 0:
    if result.stderr:
        print(result.stderr)
    raise RuntimeError("FINAL E2E: FAIL - ARM temporal")

print("PASS ARM temporal logic")
print()
print("FINAL HARDWARE-FREE E2E: PASS")
print(
    "camera -> FaceROI -> INT8 Golden CNN -> "
    "probabilities -> ARM temporal decision"
)
