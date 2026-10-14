# Zynq QNN - Current Project Guide

**[شروع و مسیرهای اصلی پروژه](START_HERE_FA.md)**

**Program with power + JTAG:** double-click [PROGRAM_BOARD.cmd](PROGRAM_BOARD.cmd).
This loads the frozen AX7Z020B FPGA image and ARM firmware into volatile memory.
No Ethernet, camera or administrator access is needed for programming.
Run `powershell -NoProfile -ExecutionPolicy Bypass -File tools/program_board.ps1 -CheckOnly`
for offline checks, or use `-Probe` for read-only JTAG discovery.
See [the Persian programming/error guide](docs/guides/program_board_FA.md).
CPU resume does not certify a working TCP application or inference.
Offline coverage: 16 programming-tool tests, 16 mocked target/failure scenarios
in the installed XSCT interpreter, and the real frozen PS7 script with mock
registers. Physical programming and inference remain unverified.

| Area | Entry |
| --- | --- |
| Vivado projects | [vivado](vivado/README_FA.md) |
| FPGA source/builds | [fpga](fpga/README_FA.md) |
| Models/training | [models](models/README_FA.md) |
| Tests/results | [tests](tests/README_FA.md) |




**Open the hardware design:** double-click [OPEN_VIVADO.cmd](OPEN_VIVADO.cmd),

or in Vivado 2023.2 choose **Open Project** and select

[the main zqnn_pl.xpr](vivado/main/zqnn_pl.xpr).

Then choose **IP Integrator → Open Block Design → zqnn_system**.

The Tcl launcher resolves paths from its own location and restores the HLS IP repository.





**شروع سریع فارسی: [نقشهٔ پروژه، فایل Vivado و مدل فعال](PROJECT_MAP_FA.md).**



Optional ready-made eye/mouth webcam application (laptop CPU):

[Pretrained demo](docs/guides/pretrained_demo.txt).

Run `python code/01_host/run_pretrained_demo.py --camera 0`.

This is separate from the FPGA demonstration below.



Run the current FPGA demonstration with the laptop webcam, JTAG, and Ethernet:

[Run today](docs/guides/run_today.txt).

For the guarded deployment command and common errors, use

[Safe board deployment](docs/guides/board_deployment_safe.txt).



The active `test-a` model is untrained. Expect a live image, face crop, connection

status, classifier outputs, and charts. Reliable eye, mouth, or fatigue detection

is not delivered by this model. Physical board operation remains unverified.



## Main folders



- `code/01_host/`: laptop camera, face preprocessing, TCP client, dashboard,

  SQLite storage, model tools, and software Golden reference.

- `code/02_arm_ps/`: bare-metal Cortex-A9 firmware, TCP protocol, DMA, cache

  handling, accelerator control, and result processing.

- `fpga/source/`: HLS accelerator, Vivado design, constraints, and PL tools.

- `code/04_system/`: build, JTAG launcher, integration checks, and release tools.

- `docs/guides/`: operator and technical deployment instructions.

- `design/`: architecture, constraints, and engineering evidence.

- `artifacts/`: FPGA/ARM build outputs, models, reports, logs, and runtime data.

- `tools/`: independent project utilities.



## Deployment



Follow [the three operator commands](docs/guides/run_today.txt).

The launcher programs the existing FPGA bitstream and REAL ARM ELF, waits for

the board at `192.168.1.10:5000`, and starts webcam 0 and the dashboard.

The laptop Ethernet adapter uses `192.168.1.20/24`. Repeat the launcher after

board power loss. Programming logs are in `artifacts/logs/program_board`.



Tools are Vivado/Vitis/Vitis HLS 2023.2. The frozen accelerator is P8 idx32 at

100 MHz with 64-bit AXI streams. Input is 64x64x3 RGB UINT8; FPGA computation

uses INT8 weights/activations and INT32 accumulation. ARM manages data/results;

the laptop prepares images and displays results.



## Technical references



- [Preparation sequence](docs/guides/project_preparation_plan.txt)

- [Complete project walkthrough](docs/guides/project_master_walkthrough.txt)

- [Board bring-up](docs/guides/board_bringup.txt)

- [Build and final run instructions](docs/guides/final_run_instructions.txt)

- [Current architecture](design/architecture/offline_system_architecture_2026-10-13.txt)

- [Known limitations](docs/guides/limitations.txt)



Keep source in `code/`, design decisions in `design/`, guides in `docs/`, and

reproducible outputs in `artifacts/`. Keep matching BIT/XSA/ELF/model/configuration

together. Existing software checks do not replace physical hardware evidence.



## Repository snapshot and restoration



Private engineering snapshot, 2026-10-13. Sources, designs, model candidates,

bundles, deployment BIT/XSA/ELF, reports, logs and historical backups are retained.

Large files use Git LFS. Disposable caches, intermediate objects/waveforms and

live SQLite history are excluded by .gitignore.



```powershell

git lfs install

git clone https://github.com/TheLouisMahdi/Zynq_QNN_4Stage.git

Set-Location Zynq_QNN_4Stage

git lfs pull

python -m pip install -r code/01_host/requirements.txt

python code/04_system/final/launch_live.py --camera 0 --allow-untrained --preflight

```



Install Vivado/Vitis/HLS 2023.2 separately. Historical XPR/BSP/manifests may contain

absolute original paths; relocation can require rebuilding and repackaging.

Preflight verifies provenance hashes. See [Persian map](PROJECT_MAP_FA.md).



## Work completed and paths explored



- Four-stage laptop / Cortex-A9 / FPGA / system architecture; persistent TCP,

  CRC, session/frame/job/config correlation, flow control and STOP/START handling.

- Host webcam/ROI, dashboard, SQLite storage and bit-accurate INT8 Golden reference.

- ARM/lwIP firmware, DMA/cache/IRQ handling, bounded reset/recovery and watchdogs.

- Fixed Conv16/32/64 + Pool + GAP + FC3 topology with runtime-loaded INT8 weights,

  INT32 accumulation and per-layer requantization. Topology is not runtime programmable.

- Earlier system/system_p8 builds led to frozen P8 idx32 at 100 MHz with 64-bit

  streams. BIT/XSA and REAL ARM ELF were produced; DMA loopback, numerical,

  backpressure and recovery experiments are retained separately.

- Training/export: subject-separated splits, leakage checks, deterministic seed,

  validation Macro-F1 selection, calibration and Float/INT8 evaluation.

- Eye/mouth v1-v4 experiments led to v6 bundle; reviewed/distilled, preserved-eye,

  mouth-calibration and gray/chroma experiments produced v7-v10 candidates and

  v9 calibrated bundle. Default Host configuration still selects untrained test-a.

- Intel eye + VSDLM mouth ONNX CPU demo implemented. HippoYD imported as reference;

  OCEC shortlisted. No direct compatibility with fixed FPGA QCFG was established.

- Guarded PowerShell/JTAG deployment, offline package/provenance checks, physical

  evidence collection and final acceptance reporting implemented.



Evidence: [implementation map](design/architecture/paper_implementation_map.txt),

[compatibility changes](artifacts/reports/system/compatibility_report.json),

[research gaps](design/architecture/paper_gap_plan.md),

[v6 status](artifacts/deployment/eye_mouth_stage1/candidate_pointer.json),

[v9 status](artifacts/deployment/eye_mouth_calibrated/candidate_pointer.json).



## Recorded test results



Software/stub release regression was rerun successfully after layout separation on 2026-10-14. Timing and resources remain the recorded implementation reports; physical-board acceptance is separate.

Recorded software run PASS and final acceptance BLOCKED refer to different scopes.



| Check | Recorded result | Scope / evidence |

| --- | --- | --- |

| Integer Golden | PASS; required mismatch count 0 | [portable P8/vector comparison](artifacts/reports/system/numerical_results.json) |

| Post-route timing | PASS; WNS +0.209 ns at 100 MHz | [summary](artifacts/reports/system/timing_summary.txt) |

| Resources | LUT 22,113 (41.57%); FF 19,621 (18.44%); BRAM tile 38.5 (27.50%); DSP 77 (35%) | [utilization](artifacts/reports/system/resource_utilization.txt) |

| Integration/regressions | Recorded return codes 0; run PASS | [manifest](artifacts/reports/system/run_manifest.json); logs retained |

| TCP stub performance | 364.435 inference/s; e2e p95 3.790 ms; STOP ACK 1.321 ms | [CSV](artifacts/reports/system/performance_summary.csv); synthetic, not FPGA speed |

| Soak smoke | 5.062 seconds; 1,686 valid frames; 0 correlation mismatches | [report](artifacts/reports/system/soak_summary.json); synthetic, not one-hour board soak |

| Fault checks | Software checks PASS; hardware qualification pending | [fault CSV](artifacts/reports/system/fault_injection_results.csv) |

| Pretrained CPU models | Load/inference PASS; accuracy NOT_MEASURED; board NOT_RUN | [smoke report](artifacts/reports/system/pretrained_models_smoke.json) |

| Final acceptance | BLOCKED | [acceptance](artifacts/reports/system/acceptance_report.txt), [trace](artifacts/reports/system/requirements_trace.csv) |



Owner reports deployment. Saved JTAG log ends with no targets found and does not

substantiate successful physical operation. Board latency, same-model ARM/FPGA

speedup, power/energy, final trained accuracy and one-hour board soak need evidence.



## Literature reviewed and documented use



This list reflects saved project investigation records; related-work review does

not mean upstream implementations were imported or performance reproduced.



| Source | Role |

| --- | --- |

| [Soukupova & Cech, Real-Time Eye Blink Detection using Facial Landmarks, 2016](https://cmp.felk.cvut.cz/ftp/articles/cech/Soukupova-CVWW-2016.pdf) | EAR and relative eye-opening interpretation |

| [MediaPipe Blendshape V2 model card](https://storage.googleapis.com/mediapipe-assets/Model%20Card%20Blendshape%20V2.pdf) | Output semantics/limitations; model card, not paper |

| [Angel-Eye](https://doi.org/10.1109/TCAD.2017.2705069) | Embedded FPGA flow and quantization related work |

| [Going Deeper with Embedded FPGA Platform for CNN](https://doi.org/10.1145/2847263.2847265) | Embedded Zynq comparison |

| [Optimizing FPGA-based Accelerator Design for Deep CNNs](https://doi.org/10.1145/2684746.2689060) | Design-space/bandwidth comparison |

| [DNNWeaver](https://doi.org/10.1109/MICRO.2016.7783720) | Automated mapping and programmability |

| [FP-DNN](https://doi.org/10.1109/FCCM.2017.25) | RTL/HLS hybrid framework |

| [fpgaConvNet](https://doi.org/10.1109/FCCM.2016.22) | Streaming/dataflow comparison |

| [FINN](https://arxiv.org/abs/1612.07119) | Binarized inference; different precision from this INT8 project |

| [hls4ml / Fast inference of deep neural networks in FPGAs](https://arxiv.org/abs/1804.06913) | HLS inference comparison |



Details: [related-work review](design/reports/related_work_comparison_2026-09-28.txt),

[eye/mouth references](docs/references/eye_mouth/README.md). UTA-RLDD official

label/use/protocol review remains pending in the research gap plan.



## Imported repositories, artifacts and licenses



| Upstream | Actual use | License / provenance |

| --- | --- | --- |

| [Intel Open Model Zoo](https://github.com/openvinotoolkit/open_model_zoo/tree/master/models/public/open-closed-eye-0001) | intel_eye.onnx in CPU demo | Apache-2.0 linked by official model metadata; [hashes](models/pretrained/pretrained_eye_mouth/model_sources.json) |

| [PINTO0309/VSDLM](https://github.com/PINTO0309/VSDLM) | Reference code/ONNX variants; P model in CPU demo | MIT, Katsuya Hyodo; [original license](models/reference/pretrained_mouth_vsdlm/LICENSE), [pinned provenance](models/reference/pretrained_mouth_vsdlm/provenance.json) |

| [iglaweb/HippoYD](https://github.com/iglaweb/HippoYD) | Full/lite ONNX and sources; reference candidate, not deployed | Apache-2.0 declared in [imported README](models/reference/pretrained_mouth_hippoyd/README.md); [provenance](models/reference/pretrained_mouth_hippoyd/provenance.json) |

| [PINTO0309/OCEC](https://github.com/PINTO0309/OCEC) | Shortlisted only; import not established | MIT upstream; [notes](docs/references/eye_mouth/pretrained_candidates.md) |

| [MediaPipe](https://github.com/google-ai-edge/mediapipe) | Installed dependency; landmark processing | Apache-2.0 upstream |

| AMD/Xilinx BSP, drivers, generated IP | Firmware/IP inputs and outputs | Preserve original headers; vendor/tool terms apply |

| lwIP 2.1.3 | Network stack in BSP | [bundled COPYING](artifacts/vitis/arm_ps_p8_idx32/headless_bsp/ps7_cortexa9_0/libsrc/lwip213_v1_1/src/lwip-2.1.3/COPYING) |



See [third-party notices](THIRD_PARTY_NOTICES.md) and `docs/licenses` for full texts.

Original project code remains private; no new blanket redistribution license is

granted. Third-party rights remain separate, including paper and dataset rights.

Dependencies in requirements.txt retain their upstream package licenses.



## Workspace relocation and Vivado validation (2026-10-13)



The current Windows workspace is `D:\Zynq_QNN_Build_4Stage`. The GitHub repository

is `TheLouisMahdi/Zynq_QNN_4Stage`. Vivado 2023.2 opened the main XPR and forced

block-design validation successfully after relocation. Use OPEN_VIVADO.cmd.

Legacy build-path metadata was normalized, including archive members. ARM ELF

executable sections and the deployed BIT bytes were preserved; debug-byte hashes

were rebound with [normalization evidence](artifacts/reports/system/workspace_normalization.json).

This validation does not substitute for physical-board execution.



Latest relocation regression: 22 recorded steps completed with return code 0; Host suite: 88 tests PASS. Run evidence: [run manifest](artifacts/reports/system/run_manifest.json).


## Separated layout (2026-10-14)

Use START_HERE_FA.md for the current folder map. Tests are under tests/, FPGA
source and generated builds under fpga/, XPR projects under vivado/, and training
and model assets under models/. The current software/stub release regression
passed after relocation. Historical ZIPs retain their original dated layout;
the offline deployment ZIP is rebuilt for the current paths.
