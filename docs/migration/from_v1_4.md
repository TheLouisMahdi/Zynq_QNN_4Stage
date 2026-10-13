# Migration from the laptop-only v1.4 prototype

Source inspected: `D:\project\projet\project v1.4\ps`.

The current four-stage architecture remains authoritative:

`Laptop host -> persistent TCP -> Cortex-A9 state machine -> AXI DMA -> runtime-loadable INT8 CNN`

No v1.4 code is allowed to bypass this path or fabricate FPGA evidence.

## Reused and adapted

- Multi-source camera handling: integer webcam indices, local video paths, HTTP,
  and RTSP sources.
- Windows/OpenCV backend selection, a one-frame/latest-frame queue, bounded retry,
  and automatic reconnect after repeated camera read failures.
- ROI quality measurements: blur, contrast, mean exposure, dark/bright clipping,
  a combined score, and explicit rejection flags.
- Safe invalidation of the laptop dashboard when no face or an unacceptable ROI
  is available, so an old valid result is not displayed for a bad current frame.
- Atomic PNG dataset collection and appendable metadata/index output.
- The useful idea of using exactly the deployed preprocessing for both live
  operation and dataset collection.

The adapted implementation lives in `app/vision_pipeline.py` and
`model/collect_dataset.py`. It produces the existing 64x64 RGB/HWC input and
therefore does not change the accelerator, QCFG, TCP, or DMA contracts.

## Intentionally not placed in the production path

- `fpga_io.py` and `/dev/uio0`: the old register map is a placeholder for a
  fixed-kernel extractor. The current design uses AXI DMA, AXI4-Stream, an
  AXI4-Lite HLS driver, and a runtime-loadable QCFG CNN.
- The old 32x32 left-eye/right-eye/mouth FPGA payload: incompatible with the
  current 64x64x3 whole-face CNN input contract.
- The old TFLite eye/mouth models: actual tensors inspected on 2026-10-13 are
  float32 32x32x1 -> 5 classes and float32 96x96x3 -> 6 classes. They require
  depthwise convolution, sigmoid/multiply (SiLU), and, for mouth, residual add,
  hard-swish and other operators absent from the frozen fixed-topology CNN.
  The supplied mouth threshold report records zero validation/test yawn F1,
  but does not identify the model hash, so it does not certify these installed
  weights. No final accuracy is established by that report.
- The old `FatigueState`, EAR/MAR/PERCLOS, blink, and yawn decisions: valuable as
  a future ablation/reference, but they require landmark/ROI signals that the
  current ARM protocol does not receive. Adding them to the authoritative path
  would be an architecture change, not a reuse-only migration.
- Calibration profiles tied to EAR/MAR and pose bins: retained in the old project
  as reference until the research protocol decides whether geometric features
  belong in the final paper.
- The v1.4 runtime, startup wizard, dashboard, CSV logger, and thread graph: these
  duplicate the current HostClient, PySide6 dashboard, SQLite traceability, and
  latest-frame networking flow.

## Provenance snapshot

Key inspected source SHA-256 values:

- `vision.py`: `3F8D33AB57486CD87B637C747292D2F2FA2E1CBDED4F0A9454518898650D0288`
- `calibration.py`: `F6033482C4F3B45E4F07EA0EDFBF03FAC4DA20C2653F80CC5C795491A9CC75A7`
- `fatigue.py`: `5E92DFD121453494C5D6FCC166AF3DE535E0C6BE6A1FB0760739BA93F30F2690`
- `inference.py`: `F665FF358AE554245016BF7A62714CC75C094E33A3F9366E013878F0637CA144`
- `runtime.py`: `BE262E93DDFD96B8398B94AE0CF8D71AF25ED6BCA63F1644FAFCCDDA5A1A13C`
- `fpga_io.py`: `8D2C6E3A5D6F7A4C472449720A51C2AA73D03EB3D55F196205B304DEEF62FD96`

This snapshot identifies the reviewed prototype without copying its conflicting
runtime or binary model assets into the current release.

## User-selected destination (2026-10-13)

FPGA performs inference. PS/ARM handles data movement, communication with the
computer, and fatigue decisions; the full eye/mouth networks must not silently
run on the ARM CPU or laptop. The old FPGA source is excluded. Reusing these
exact learned models requires a new compatible accelerator/export/protocol
path, followed by a C port of the relevant fatigue state and additional landmark
signals. This has not been implemented in the current frozen BIT/ELF. The
read-only inspection tool is `code/04_system/final/inspect_legacy_models.py`;
its report is under `artifacts/reports/system/deployment_readiness_2026_10_13/`.
