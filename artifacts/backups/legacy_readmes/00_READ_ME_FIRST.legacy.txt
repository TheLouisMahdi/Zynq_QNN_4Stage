ZYNQ QNN PROJECT — 4-STAGE BUILD WORKFLOW
========================================

Purpose
-------
Implement the finalized Zynq quantized-neural-network accelerator project in
four isolated Build passes to reduce context/token usage and avoid unnecessary
repository-wide work.

Final top-level structure
-------------------------
Zynq_QNN_Project/
├── 01_host/
├── 02_arm_ps/
├── 03_fpga_pl/
└── 04_system/

Execution order
---------------
1) 01_host
2) 02_arm_ps
3) 03_fpga_pl
4) 04_system

How to use
----------
For each stage:
1. Give Build access to the project root.
2. Send ONLY the prompt inside the current stage folder.
3. Tell Build to focus on that stage and not scan/build unrelated folders.
4. Run the exact targeted commands Build returns.
5. Keep the produced code before starting the next stage.

Folder ownership
----------------
01_host:
Laptop application, camera/ROI, TCP client, dashboard, SQLite, model pipeline,
quantization/export, Golden INT8 and host-side tests.

02_arm_ps:
Cortex-A9 bare-metal application, lwIP TCP server, protocol parser, authoritative
state machine, inference/job management, temporal logic, diagnostics/recovery,
DMA/accelerator runtime abstraction.

03_fpga_pl:
Vitis HLS accelerator, AXI4-Stream/AXI4-Lite interfaces, AXI DMA/Vivado block
design, DMA loopback, qnn_accel, synthesis/implementation scripts and generated
hardware artifacts.

04_system:
Cross-folder integration, shared final configuration/manifests, end-to-end
tests, performance/fault/soak validation, reports and final demo/defense package.

Important fixed architecture
----------------------------
- Board: ALINX AX7Z020B / XC7Z020-2CLG400I
- Toolchain: Vivado 2023.1, Vitis 2023.1, Vitis HLS 2023.1.1
- PS: Cortex-A9 Core 0, Standalone/Bare-Metal, lwIP Raw TCP
- Laptop: Python 3.11.6
- Network: persistent bidirectional TCP, Laptop client, ARM server
- PS/PL control: M_AXI_GP0 -> AXI4-Lite
- Bulk data: AXI DMA Simple Mode via S_AXI_HP0
- PL data: AXI4-Stream 64-bit
- Bring-up: polling; operational path: interrupts
- Accelerator: reusable configurable quantized CNN engine in Vitis HLS
- Baseline numeric contract: INT8 weights, INT8 activations, INT32 accumulator
- Baseline model: 64x64x3 -> Conv16 -> Pool -> Conv32 -> Pool -> Conv64 -> Pool -> GAP -> FC3
- Fatigue monitoring is only the reference application, never hard-coded in FPGA.
- Minimum system acceptance: >=15 valid inference/s, FPGA job p95 <=50 ms,
  E2E p95 <=200 ms, 100 MHz timing closure, no invalid result propagation,
  one-hour stable run.

Change control
--------------
Do not silently redesign the architecture. If implementation evidence proves a
baseline choice is invalid, record:
- previous decision
- measured blocker
- smallest replacement
- affected interfaces/tests
and mark the old choice SUPERSEDED.