from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import subprocess
import shutil
import sys
import time
import json
import uuid
import re
from pathlib import Path
sys.path.insert(0, str((_PROJECT_ROOT / 'code/04_system/final')))
from evidence import source_fingerprint, sha, RUN

ROOT = _PROJECT_ROOT / 'code'
HERE = Path(__file__).resolve().parent
WORKSPACE = ROOT.parent
BUILD = WORKSPACE / "artifacts" / "bin"
LOG = WORKSPACE / "artifacts" / "reports" / "system" / "logs"
LOG.mkdir(parents=True, exist_ok=True)
BUILD.mkdir(parents=True, exist_ok=True)

CC = shutil.which("cc") or shutil.which("gcc")
CXX = shutil.which("c++") or shutil.which("g++")
if not CC or not CXX:
    raise SystemExit("gcc/g++ (or cc/c++) are required for the portable release tests")

ARM = ROOT / "02_arm_ps"
PL = _PROJECT_ROOT / 'fpga/source'
EXE = ".exe" if sys.platform == "win32" else ""
ARM_TEST = BUILD / f"stage2_test{EXE}"
ARM_SERVER = BUILD / f"stage2_server{EXE}"
PL_TEST = BUILD / f"stage3_test{EXE}"
RUNTIME_HW_TEST = BUILD / f"runtime_hardware_test{EXE}"
ARM_SOURCES = [ARM / f"src/{name}" for name in
               ("network_protocol.c", "accelerator_runtime.c", "temporal.c", "main.c")]
ARM_FLAGS = ["-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
             "-DZQNN_ACCEL_STUB=1", "-DZQNN_HOST_TEST=1", f"-I{ARM/'include'}"]

STEPS = [
    ("stage1", [sys.executable, "-m", "unittest", "discover", "-s", str(WORKSPACE/"tests/host"), "-v"], ROOT/"01_host"),
    ("stage2_build", [CC, *ARM_FLAGS, *map(str, ARM_SOURCES),
                      str(_PROJECT_ROOT / 'tests/arm/test_stage2.c'), "-lm", "-o", str(ARM_TEST)], ROOT),
    ("stage2_test", [str(ARM_TEST)], ROOT),
    ("runtime_hardware_build", [CC, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                                "-DZQNN_ACCEL_STUB=0", "-DZQNN_PLATFORM_VITIS=1",
                                f"-I{ARM/'include'}", f"-I{_PROJECT_ROOT / 'tests/arm/hardware_mock'}",
                                str(ARM/"src/accelerator_runtime.c"),
                                str(_PROJECT_ROOT / 'tests/arm/test_runtime_hardware.c'),
                                "-o", str(RUNTIME_HW_TEST)], ROOT),
    ("runtime_hardware_test", [str(RUNTIME_HW_TEST)], ROOT),
    ("board_phy_build", [CC, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-DZQNN_PLATFORM_VITIS=1",
                         f"-I{_PROJECT_ROOT / 'tests/arm/phy_mock'}", str(ARM/'src/board_phy.c'),
                         str(_PROJECT_ROOT / 'tests/arm/test_board_phy.c'), '-o', str(BUILD/f'board_phy_test{EXE}')], ROOT),
    ("board_phy_test", [str(BUILD/f'board_phy_test{EXE}')], ROOT),
    ("stage2_server_build", [CC, *ARM_FLAGS, *map(str, ARM_SOURCES),
                             str(_PROJECT_ROOT / 'tests/arm/stage2_server.c'), "-lm", "-o", str(ARM_SERVER),
                             *(["-lws2_32"] if sys.platform == "win32" else [])], ROOT),
    ("stage2_interop", [sys.executable, str(_PROJECT_ROOT / 'tests/arm/test_stage1_interop.py')], ROOT),
    ("benchmark_tools", [sys.executable, str(HERE/"test_benchmark_tools.py")], ROOT/"04_system"),
    ("deployment_tools", [sys.executable, str(HERE/"test_deployment_tools.py")], ROOT/"04_system"),
    ("programming_tools", [sys.executable, str(HERE/"test_program_board.py")], ROOT/"04_system"),
    ("stage3_build", [CXX, "-O2", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                      "-Wno-unknown-pragmas", "-DQNN_PAR_MAC=8", f"-I{PL/'hls'}", str(_PROJECT_ROOT / 'tests/fpga/test_core.cpp'),
                      str(PL/"hls/qnn_core.cpp"), "-o", str(PL_TEST)], ROOT),
    ("stage3_test", [str(PL_TEST), str(_PROJECT_ROOT / 'tests/fpga/vectors')], ROOT),
    ("contracts", [sys.executable, str(HERE/"test_contracts.py")], ROOT/"04_system"),
    ("traceability", [sys.executable, str(HERE/"test_traceability.py")], ROOT/"04_system"),
    ("reporting", [sys.executable, str(HERE/"test_reporting.py")], ROOT/"04_system"),
    ("faults", [sys.executable, str(HERE/"fault_injection.py")], ROOT/"04_system"),
    ("performance_stub", [sys.executable, str(HERE/"performance_stub.py"), "--frames", "120"], ROOT/"04_system"),
    ("soak_smoke", [sys.executable, str(HERE/"soak_stub.py"), "--seconds", "5"], ROOT/"04_system"),
    ("hardware_evidence", [sys.executable, str(ROOT/"04_system/final/collect_hardware_evidence.py")], ROOT/"04_system"),
    ("rtl_watchdog", [sys.executable, str(HERE/"rtl_stream_watchdog.py")], ROOT/"04_system"),
    ("finalize", [sys.executable, str(ROOT/"04_system/final/finalize_reports.py")], ROOT/"04_system"),
]


def main():
    failed=[]
    manifest = {'run_id': str(uuid.uuid4()), 'source_sha256': source_fingerprint(), 'steps': {}, 'report_hashes': {}, 'status': 'RUNNING'}
    RUN.write_text(json.dumps(manifest, indent=2))
    for name,cmd,cwd in STEPS:
        print(f"\n== {name} ==")
        t=time.perf_counter(); p=subprocess.run(cmd,cwd=cwd,capture_output=True,text=True); dt=time.perf_counter()-t
        text=(p.stdout or '')+(p.stderr or '')
        (LOG/f"{name}.log").write_text(text, encoding="utf-8")
        manifest['steps'][name] = {'returncode': p.returncode, 'seconds': dt,
            'log': str((LOG/f'{name}.log').relative_to(WORKSPACE)).replace('\\', '/'),
            'log_sha256': sha(LOG/f'{name}.log')}
        if name == 'stage3_test':
            configs = re.findall(r'config ([ab]): PASS, work_cycles=(\d+), logits=\[(-?\d+),(-?\d+),(-?\d+)\]', text)
            numeric = {'status': 'PASS' if p.returncode == 0 and len(configs) == 2 else 'FAIL',
                'run_id': manifest['run_id'], 'source_sha256': manifest['source_sha256'],
                'required_integer_mismatch_count': 0 if p.returncode == 0 else None,
                'source': 'current portable P8 core against recorded golden vectors'}
            numeric.update({f'config_{tag}': {'work_cycles': int(cycles), 'logits': [int(x), int(y), int(z)]}
                            for tag, cycles, x, y, z in configs})
            (LOG.parent/'numerical_results.json').write_text(json.dumps(numeric, indent=2)+'\n')
        report_outputs = {'hardware_evidence': ['timing_summary.txt', 'resource_utilization.txt'],
                          'faults': ['fault_injection_results.csv'], 'soak_smoke': ['soak_summary.json'],
                          'stage3_test': ['numerical_results.json']}
        for report in report_outputs.get(name, []):
            path = LOG.parent / report
            if path.is_file(): manifest['report_hashes'][report] = sha(path)
        RUN.write_text(json.dumps(manifest, indent=2))
        print(text.strip()[-3000:]); print(f"[{name}] rc={p.returncode} {dt:.2f}s")
        if p.returncode: failed.append(name); break
    if failed:
        manifest['status'] = 'FAIL'; RUN.write_text(json.dumps(manifest, indent=2))
        print("RELEASE REGRESSION: FAIL", failed); raise SystemExit(1)
    print("\nRELEASE REGRESSION: SOFTWARE/STUB PASS; PHYSICAL HARDWARE ITEMS MAY REMAIN BLOCKED")
    manifest['status'] = 'PASS'; RUN.write_text(json.dumps(manifest, indent=2))

if __name__=="__main__": main()
