"""Package a verified off-board release; physical/model acceptance stays separate."""

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import hashlib
import json
import zipfile
from pathlib import Path
from evidence import RUN, sha, source_fingerprint
from finalize_reports import arm_build_status

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT/'artifacts/deployment/offline_release'

def main():
    run = json.loads(RUN.read_text())
    if run['status'] != 'PASS' or run['source_sha256'] != source_fingerprint() or arm_build_status() != 'PASS':
        raise SystemExit('Current source regression and REAL ARM build must pass before packaging')
    OUT.mkdir(parents=True, exist_ok=True)
    frozen = json.loads((ROOT/'artifacts/reports/system/dma_recovery_fix/frozen_integrity.json').read_text())
    integrity = [{**record, 'sha256_current': sha(ROOT/record['path']),
                  'unchanged': sha(ROOT/record['path']) == record['sha256_before']} for record in frozen]
    if not all(row['unchanged'] for row in integrity): raise SystemExit('Frozen baseline changed')
    selected = []
    for directory in ('code', 'docs', 'design', 'fpga/source', 'tests', 'models/training'):
        selected.extend(p for p in (ROOT/directory).rglob('*') if p.is_file() and
                        '__pycache__' not in p.parts and p.suffix not in {'.pyc', '.o', '.exe', '.sqlite3'}
                        and 'datasets' not in p.parts)
    selected.extend(ROOT/path for path in ('README.md', 'START_HERE_FA.md', 'PROJECT_MAP_FA.md',
                    'PROGRAM_BOARD.cmd', 'tools/program_board.ps1', 'tools/deploy_board.ps1'))
    selected.extend(p for p in (ROOT/'fpga/builds/hls_project_p8/solution1/impl/ip').rglob('*') if p.is_file())
    selected.extend(p for p in (ROOT/'fpga/builds/dma_loopback').glob('*.bit') if p.is_file())
    selected.extend(ROOT/record['path'] for record in frozen if record['path'].startswith(('artifacts/', 'fpga/builds/')))
    selected.extend(ROOT/path for path in (
        'fpga/builds/dma_loopback/ps7_init.tcl',
        'fpga/builds/dma_loopback/vitis_ws/dma_loopback/Debug/dma_loopback.elf',
        'fpga/builds/system_p8_idx32/ps7_init.tcl',
        'artifacts/vitis/arm_ps_p8_idx32/zqnn_arm_ps/Debug/zqnn_arm_ps.elf',
        'artifacts/vitis/arm_ps_p8_idx32/zqnn_arm_ps/Debug/build_manifest.json',
        'artifacts/reports/system/run_manifest.json', 'artifacts/reports/system/requirements_trace.csv',
        'artifacts/reports/system/acceptance_report.txt', 'artifacts/reports/system/rtl_stream_watchdog/result.json'))
    selected.extend((ROOT/'artifacts/deployment/first_board_case').glob('*'))
    selected.extend(p for p in (ROOT/'models/reference/v1_4').rglob('*') if p.is_file())
    inventory = ROOT/'artifacts/reports/system/deployment_readiness_2026_10_13'
    selected.extend(inventory/name for name in ('legacy_model_inspection.json', 'file_inventory.csv',
                    'file_inventory.txt', 'folder_inventory.txt', 'inventory_summary.json'))
    files = {str(path.relative_to(ROOT)).replace('\\', '/'): sha(path) for path in sorted(set(selected)) if path.is_file()}
    info = {'offline_status': 'PASS', 'project_acceptance': 'BLOCKED', 'run_id': run['run_id'],
            'source_sha256': run['source_sha256'], 'frozen_integrity': integrity,
            'limitations': ['Physical inference/latency/reset/soak not measured',
                            'Active test-a model has no final training accuracy',
                            'Legacy eye/mouth TFLite models are incompatible with this fixed-topology accelerator and not integrated',
                            'Frozen CoSim inference ~60.36 ms exceeds the 50 ms performance target'],
            'files': files}
    manifest = OUT/'package_manifest.json'; manifest.write_text(json.dumps(info, indent=2)+'\n')
    archive = OUT/'zynq_qnn_offline_release.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as zip:
        for file in files: zip.write(ROOT/file, file)
        zip.write(manifest, 'package_manifest.json')
    (OUT/'SHA256.txt').write_text(f'{sha(archive)}  {archive.name}\n')
    print(f'PACKAGED: {archive}; files={len(files)}; frozen_unchanged={len(integrity)}')

if __name__ == '__main__': main()
