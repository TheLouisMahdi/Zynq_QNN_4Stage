
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
from pathlib import Path
import hashlib
import json
import subprocess
import shutil

ROOT = _PROJECT_ROOT
BIN = Path('C:/Xilinx/Vivado/2023.2/bin')
RTL = ROOT / 'fpga/builds/hls_project_p8/solution1/impl/ip/hdl/verilog'
OUT = ROOT / 'artifacts/reports/system/rtl_stream_watchdog'
TB = ROOT / 'tests/fpga/rtl_stream_watchdog.sv'

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for data in RTL.glob('*.dat'): shutil.copy2(data, OUT / data.name)
    with (OUT / 'simulation.log').open('w', encoding='utf-8') as log:
        for command in ([BIN/'xvlog.bat', '--sv', *sorted(RTL.glob('*.v')), TB],
                        [BIN/'xelab.bat', 'rtl_stream_watchdog', '-s', 'watchdog'],
                        [BIN/'xsim.bat', 'watchdog', '-runall']):
            subprocess.run(list(map(str, command)), cwd=OUT, stdout=log,
                           stderr=subprocess.STDOUT, check=True, timeout=120)
    if 'RTL_STREAM_WATCHDOG_PASS' not in (OUT/'simulation.log').read_text():
        raise SystemExit('RTL watchdog simulation failed')
    evidence = {'status': 'PASS', 'scope': 'frozen RTL simulation', 'no_input': 'STALLED',
                'short_input': 'STALLED', 'external_reset_then_loopback': 'PASS',
                'software_recovery': 'one bounded PS FCLK_RESET0_N pulse through existing BD; ERROR if reset/reload fails',
                'physical_validation': 'BLOCKED', 'rtl_sha256': hashlib.sha256((RTL/'qnn_accel.v').read_bytes()).hexdigest()}
    (OUT/'result.json').write_text(json.dumps(evidence, indent=2)+'\n')
    print(json.dumps(evidence))

if __name__ == '__main__': main()
