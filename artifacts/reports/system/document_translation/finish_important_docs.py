from pathlib import Path
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[4]
run = '''RUN TODAY - LAPTOP WEBCAM + JTAG + LAN

1. Connect board power, JTAG, and an Ethernet cable between the board and laptop.
2. Open PowerShell as administrator.
3. Run these commands in order:

Set-Location "D:\\Zynq_QNN_Build_4Stage"
netsh interface ipv4 set address name="Ethernet" source=static address=192.168.1.20 mask=255.255.255.0 gateway=none
python code/04_system/final/launch_live.py --camera 0 --allow-untrained

The Ethernet adapter name was checked on this laptop. The second command changes
that adapter's IP address. After firmware loading, the board uses 192.168.1.10,
subnet mask 255.255.255.0, TCP port 5000.

The launcher checks local prerequisites, loads the existing FPGA bitstream and
ARM firmware over JTAG, waits for the board, opens the dashboard, and starts
webcam capture and image transmission.

Face the webcam. Expect a live image, face crop, connection status, classifier
outputs, and charts. Inference runs on the FPGA; ARM handles data and results.

The active test-a model is untrained. This is a visual engineering demonstration
of the FPGA path, not reliable eye, mouth, or fatigue detection. Software files
were checked; physical board operation has not yet been verified.

After board power loss, repeat the third command.
For errors, check the last PowerShell message and artifacts/logs/live_deployment.
Do not start a second Host application while the launcher session is running.
'''
plan = '''PROJECT PREPARATION PLAN - SIMPLE CURRENT PATH

Current scope: laptop webcam, FPGA inference, ARM communication, JTAG deployment,
and a visual dashboard. New eye/mouth models are outside today's deployment.

1. Local preparation
   Keep the existing P8 idx32 bitstream, matching XSA, REAL ARM ELF, and active
   model/configuration together. Follow run_today.txt for the operator commands.
   Local software preparation is complete; this does not verify physical hardware.

2. Connect the board
   Connect power, JTAG, and Ethernet. Set laptop Ethernet to 192.168.1.20/24.
   Loaded firmware uses 192.168.1.10:5000. Use Vitis 2023.2 JTAG tools.

3. Launch
   python code/04_system/final/launch_live.py --camera 0 --allow-untrained
   The launcher programs FPGA/ARM and starts the webcam dashboard automatically.

4. Observe the result
   Expect the webcam image, face crop, connection state, classifier results,
   and charts. Missing faces, stale frames, and disconnection must not be shown
   as valid fresh results. Physical operation remains unverified until connected.

5. Finish the application later
   Reliable eye/mouth or fatigue detection requires a compatible trained model
   and matching preprocessing, output decoding, firmware, and dashboard integration.
   The current test-a model does not provide that application result.

Expected delivery today: a JTAG-loaded FPGA inference demonstration with a laptop
webcam and visual output. Power loss requires repeating the launcher command.
Performance and application accuracy cannot be promised from local checks alone.
'''
architecture = '''CURRENT OFFLINE SYSTEM ARCHITECTURE

Board: ALINX AX7Z020B / XC7Z020. Tools: Vivado/Vitis/Vitis HLS 2023.2.
Frozen accelerator: P8 idx32, 100 MHz, AXI4-Stream 64-bit, Simple AXI DMA.
Control: PS M_AXI_GP0 to AXI4-Lite. DDR data path: S_AXI_HP0.
Numeric format: INT8 weights/activations, INT32 bias/accumulation.
Input: 64 x 64 x 3 RGB UINT8. Output: three INT32 values.
Network: Conv16 -> Pool -> Conv32 -> Pool -> Conv64 -> Pool -> GAP -> FC3.

Data flow:
Laptop webcam -> latest-frame capture -> face ROI and quality checks -> TCP ->
ARM conversion/cache handling -> DMA -> FPGA inference -> DMA -> ARM result
processing -> TCP -> laptop dashboard and SQLite storage.

JTAG loads FPGA and bare-metal Cortex-A9 Core 0 firmware. It is not the image
transport. Loaded firmware uses 192.168.1.10:5000. Laptop Ethernet is 192.168.1.20/24.
ARM uses a Standalone BSP and lwIP raw TCP with main-loop timer handling.

Camera/ROI workers and storage run separately from dashboard repainting. Latest
frames replace obsolete queued frames. Session, configuration, and frame IDs
associate each result with its input. Critical gaps and results older than the
500 ms freshness deadline invalidate the displayed result.

ARM states: IDLE -> CONFIG -> READY -> RUNNING -> STOPPING -> READY.
STOP stops admission and drains current work. DMA faults clear jobs and credits,
reset/reload the accelerator, and require a fresh START after recovery. Failed
recovery leaves ERROR. A bounded PL reset handles incomplete AXI streams.
Cache flush/invalidate and aligned DDR buffers surround DMA transfers.

FPGA/DMA latency is measured using XTime; end-to-end latency starts at capture.
Dashboard repaint rate is not inference throughput. Warm-up is excluded from
performance measurements. P8 CoSim was approximately 60.36 ms; the 50 ms target
was not met. The 100 ms watchdog does not make inference faster.

Active test-a weights are untrained. Local software/build checks are available;
physical JTAG boot, LAN, DMA recovery, performance, and long-run behavior still
require the actual board. New eye/mouth model integration is outside today's run.
'''
readme = '''# Zynq QNN - Current Project Guide

Run the current FPGA demonstration with the laptop webcam, JTAG, and Ethernet:
[Run today](docs/guides/run_today.txt).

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
board power loss. Runtime logs are in `artifacts/logs/live_deployment`.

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
'''
updates = {
    'README.md': readme,
    'docs/guides/run_today.txt': run,
    'docs/guides/project_preparation_plan.txt': plan,
    'design/architecture/offline_system_architecture_2026-10-13.txt': architecture,
    'docs/guides/offline_to_board.txt': '''OFFLINE TO BOARD

For today's operator sequence, follow docs/guides/run_today.txt.
For full build and JTAG details, use docs/guides/board_bringup.txt and
docs/guides/final_run_instructions.txt. The active model is untrained test-a.

Local rebuild, only when source or artifacts have changed:
  python code/04_system/final/build_arm.py
  python tests/system/run_release.py
  python code/04_system/final/prepare_first_board_case.py

ARM output:
  artifacts/vitis/arm_ps_p8_idx32/zqnn_arm_ps/Debug/zqnn_arm_ps.elf

Diagnostic commands after JTAG loading:
  Test-NetConnection 192.168.1.10 -Port 5000
  python tests/system/check_first_board_case.py --host 192.168.1.10

The prepared Golden input is RGB UINT8, not an already quantized wire input.
Expected current Golden logits are [1, 4, -1]. Regenerate the case after model
changes. CoSim was approximately 60.36 ms; the 50 ms target was not met.
Physical board operation, accuracy, performance, and recovery are unverified.
No ZIP package is required for the current workspace launch.
''',
}
obsolete = [
    'docs/guides/eye_mouth_prepared_model.txt',
    'docs/guides/eye_mouth_stage1_results.txt',
    'docs/guides/pretrained_mouth_search_results.txt',
    'docs/guides/remaining_to_live_eye_mouth.txt',
    'docs/guides/project_deployment_walkthrough_fa.txt',
    'design/architecture/legacy_inference_integration.txt',
    'design/architecture/simple_eye_mouth_accelerator.txt',
    'design/reports/deployment_readiness_audit_2026-10-13.txt',
    'design/reports/offline_preparation_completed_2026-10-13.txt',
    'design/reports/project_audit_2026-10-12.md',
    'design/reports/stage0_preparation_completed_2026-10-12.txt',
    'design/reports/stage1_dma_recovery_completed_2026-10-12.txt',
    'design/reports/stage1_stop_start_completed_2026-10-12.txt',
]
changed, removed = [], []
for relative, content in updates.items():
    path = ROOT / relative
    path.write_text(content, encoding='utf-8')
    changed.append(relative)
for relative in obsolete:
    path = (ROOT / relative).resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise RuntimeError('Path outside workspace')
    if path.is_file():
        path.unlink()
        removed.append(relative)
report = {'translated_or_simplified': changed, 'removed_obsolete_documents': obsolete,
    'scope': 'Important operator documentation only; no binaries, models, or firmware removed.'}
(ROOT / 'artifacts/reports/system/document_translation/translation_summary.json').write_text(
    json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report, indent=2))

# Refresh documentation hashes only. Executable/model hashes remain untouched.
manifest_path = ROOT / 'artifacts/deployment/offline_release/package_manifest.json'
if manifest_path.is_file():
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    for relative in list(manifest['files']):
        path = ROOT / relative
        if path.suffix.lower() == '.zip' and not path.is_file():
            del manifest['files'][relative]
            continue
        if (relative == 'README.md' or relative.startswith(('docs/', 'design/'))
                or relative in (
                    'artifacts/reports/system/deployment_readiness_2026_10_13/file_inventory.txt',
                    'artifacts/reports/system/deployment_readiness_2026_10_13/folder_inventory.txt')):
            if not path.is_file():
                del manifest['files'][relative]
            else:
                manifest['files'][relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest['documentation_update'] = 'English essential guides; obsolete documents removed; workspace manifest only.'
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
