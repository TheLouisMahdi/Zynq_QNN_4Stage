# Conference-paper completion map

This file separates engineering work from decisions and literature-dependent
claims. A `BLOCKED` item is not a failure and must not be reported as measured.

## Implemented in software

- Subject-independent train/validation/test splitting with explicit leakage checks.
- Deterministic training seed, class-weighted loss, early stopping, and checkpoint
  selection by validation Macro-F1.
- Held-out Float and bit-accurate INT8 evaluation with accuracy, Macro-F1,
  precision/recall/F1 per class, confusion matrices, agreement, and quantization loss.
- Dataset-driven activation calibration and automatic trained-model QCFG packaging.
- Reproducible video sampling and face-ROI extraction from an explicit video manifest.
- Headless physical-board benchmark and evidence-aware final acceptance reporting.
- Power/latency evidence recorder with energy-per-inference calculation.

## Requires a project/research decision

- Freeze the primary paper claim: runtime-configurable accelerator, end-to-end
  co-design, or application accuracy. Do not try to claim all three as equal novelty.
- Choose the final evaluation protocol (one fixed subject split, five-fold
  subject-independent cross-validation, or leave-one-subject-out).
- Choose frame sampling rate and whether temporally adjacent frames may appear in
  the same partition. Subject isolation is already enforced; temporal sampling can
  still bias the effective sample count.
- Decide whether the classifier input is full face, eye/mouth ROI, or a multi-ROI
  representation. The current deployed contract is one 64x64 RGB face crop.
- Freeze the temporal decision thresholds and state labels before final testing.
- Choose the power measurement boundary (whole board, PS+PL rails, or incremental
  accelerator power) and use the same boundary for ARM-only and FPGA paths.
- Decide whether the paper reports one seed or repeated seeds with mean and standard
  deviation; repeated runs are stronger but cost training time.

## Requires literature/dataset documentation review

- Verify the official UTA-RLDD label semantics, subject count, allowed use, citation,
  and recommended subject-independent protocol from its primary publication/site.
- Build a related-work table using primary papers: device, FPGA, precision, network,
  frequency, throughput/latency, resources, power, accuracy, and whether measurements
  are end-to-end.
- Establish the novelty gap for runtime model loading on Zynq-7000; do not claim
  novelty until comparable runtime-configurable QNN accelerators are reviewed.
- Justify the selected Macro-F1 threshold and explain class imbalance using cited
  fatigue/drowsiness literature.
- Verify IKT 2026 scope, dates, template, page limit, double-blind policy, and indexing
  from the official conference source before formatting or submission.
- Select and cite a recognized reporting/statistical protocol for confidence
  intervals or repeated subject-level evaluation.

## Requires external hardware or data

- Final dataset/videos to run training, calibration, and held-out evaluation.
- Vitis HLS C-simulation/synthesis, Vivado implementation, timing, and utilization.
- AX7Z020B execution for real FPGA correctness, latency, throughput, and STOP tests.
- One-hour physical soak with live camera and no invalid-result propagation.
- ARM-only baseline built with the same trained INT8 model.
- Comparable power measurements for ARM-only and FPGA paths.
