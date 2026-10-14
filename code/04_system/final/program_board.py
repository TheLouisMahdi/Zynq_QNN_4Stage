"""Program the frozen AX7Z020B image using power/JTAG; no camera or LAN dependency."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
BIT = 'fpga/builds/system_p8_idx32/zqnn_system_wrapper.bit'
XSA = 'fpga/builds/system_p8_idx32/zqnn_system.xsa'
INIT = 'fpga/builds/system_p8_idx32/ps7_init.tcl'
ELF = 'artifacts/vitis/arm_ps_p8_idx32/zqnn_arm_ps/Debug/zqnn_arm_ps.elf'
HINTS = {
    'ARTIFACTS': 'Restore matching BIT/XSA/ELF/PS7 files with git lfs pull. Rebuild/repackage if firmware sources changed.',
    'TOOLS': 'Install Vitis 2023.2 with XSCT/hw_server, or supply --vitis. Vivado alone is insufficient for ARM loading.',
    'BUSY': 'Another programming run holds the project lock. Wait for it; do not run two programmers together.',
    'SERVER': 'Port 3121 must belong to a working Xilinx hw_server. Check an existing Vivado/Vitis session and tool versions; it is not killed automatically.',
    'NO_CABLE': 'Check USB data cable/programmer and Xilinx JTAG cable drivers. UART alone is not JTAG.',
    'NO_DEVICE': 'The cable may be visible while board power/VTREF/JTAG header connection is missing. Check the board power supply and JTAG wiring.',
    'WRONG_DEVICE': 'Expected one XC7Z020. This image/preset is for ALINX AX7Z020B; do not use it on another board.',
    'AMBIGUOUS': 'Disconnect other boards/programmers and retry. No target is chosen arbitrarily.',
    'NO_APU': 'Check board power, JTAG wiring and boot mode. With power OFF select JTAG using the actual board revision manual, then power ON.',
    'RESET': 'Check power stability and boot mode; close competing debug sessions. No automatic reset/program retry is made.',
    'FPGA': 'Check power/cable stability and the XC7Z020 image. Close a competing Vivado Hardware Manager connection.',
    'DDR': 'PS7 clocks/MIO/DDR initialization failed. Confirm the actual board is AX7Z020B and the matching frozen PS7 preset; do not substitute a generic preset.',
    'ARM': 'Core 0 or DDR download failed. Check PS/DDR initialization, firmware/image pairing and competing debug sessions.',
    'START': 'ELF was downloaded but resume failed. The application is not certified as running.',
    'TIMEOUT': 'The owned XSCT process tree was stopped. Programming may be partial: correct power/cable/tool issues before rerunning.',
    'INTERRUPTED': 'Programming was interrupted and the owned XSCT process tree stopped. Board state may be partial; check the log before retrying.',
    'PROCESS': 'The owned process could not be stopped cleanly. Close its debug session before another attempt; board state is unknown.',
    'XSCT': 'Read the raw XSCT log. Resolve the reported stage before another programming attempt.',
}


class ProgramError(RuntimeError):
    def __init__(self, code, detail):
        self.code = code
        super().__init__(detail)


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def bit_part(path):
    data = path.read_bytes()[:4096]
    try:
        n = struct.unpack_from('>H', data, 0)[0]
        offset = 2 + n
        if struct.unpack_from('>H', data, offset)[0] != 1:
            raise ValueError('Missing bitstream header marker')
        offset += 2
        part = None
        while offset < len(data):
            tag = data[offset:offset + 1]; offset += 1
            if tag == b'e':
                size = struct.unpack_from('>I', data, offset)[0]
                if size != path.stat().st_size - offset - 4 or part is None:
                    raise ValueError('Truncated bitstream or missing part')
                return part
            if tag not in (b'a', b'b', b'c', b'd'):
                raise ValueError('Invalid bitstream header')
            size = struct.unpack_from('>H', data, offset)[0]; offset += 2
            field = data[offset:offset + size]; offset += size
            if len(field) != size:
                raise ValueError('Truncated bitstream header')
            if tag == b'b':
                part = field.rstrip(b'\0').decode('ascii')
    except (ValueError, struct.error, UnicodeError) as exc:
        raise ProgramError('ARTIFACTS', str(exc)) from exc
    raise ProgramError('ARTIFACTS', 'Bitstream payload marker missing')


def verify_artifacts(root=ROOT, fpga_only=False):
    try:
        profile = json.loads((root/'code/04_system/config/release_config.json').read_text())
        hardware = profile['hardware']
        if hardware['board'] != 'ALINX AX7Z020B' or hardware['part'] != 'xc7z020clg400-2':
            raise ValueError('Release hardware profile differs from AX7Z020B/XC7Z020-2CLG400')
        manifest_path = root/'artifacts/deployment/offline_release/package_manifest.json'
        if not manifest_path.is_file(): manifest_path = root/'package_manifest.json'
        package = json.loads(manifest_path.read_text())
        build = json.loads((root/'artifacts/vitis/arm_ps_p8_idx32/zqnn_arm_ps/Debug/build_manifest.json').read_text())
        if build.get('status') != 'PASS' or build.get('backend') != 'REAL':
            raise ValueError('Successful REAL ARM build manifest required')
        required = [BIT, XSA, INIT] + ([] if fpga_only else [ELF])
        for name in required:
            path = root/name
            if not path.is_file() or digest(path) != package['files'].get(name):
                raise ValueError('Missing/changed packaged artifact: ' + name)
            if name != INIT and digest(path) != build['files'].get(name):
                raise ValueError('Build/image mismatch: ' + name)
        if not fpga_only:
            for name, value in build['files'].items():
                if name.startswith('code/02_arm_ps/') and (not (root/name).is_file() or digest(root/name) != value):
                    raise ValueError('Firmware source changed since ELF build: ' + name)
            header = (root/ELF).read_bytes()[:24]
            if header[:6] != b'\x7fELF\x01\x01' or struct.unpack_from('<HH', header, 16) != (2, 40):
                raise ValueError('Expected an ELF32 little-endian ARM executable')
        part = bit_part(root/BIT)
        if part not in ('7z020clg400', 'xc7z020clg400'):
            raise ValueError('Wrong bitstream device: ' + part)
        return {'profile': hardware['board'], 'bit_part': part, 'artifact_hashes': {name: digest(root/name) for name in required}}
    except ProgramError:
        raise
    except (OSError, ValueError, KeyError, struct.error) as exc:
        raise ProgramError('ARTIFACTS', str(exc)) from exc


def port_open(port):
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=0.4): return True
    except OSError: return False


def stop_owned(process):
    if process.poll() is not None: return
    if os.name == 'nt':
        try:
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True, timeout=10)
        except subprocess.SubprocessError as exc:
            raise ProgramError('PROCESS', 'Could not stop owned process tree: ' + str(process.pid)) from exc
    else:
        process.terminate()
    try: process.wait(timeout=5)
    except subprocess.TimeoutExpired as exc:
        raise ProgramError('PROCESS', 'Owned process did not exit: ' + str(process.pid)) from exc


@contextmanager
def programming_lock(path):
    with path.open('a+b') as file:
        if file.tell() == 0: file.write(b'0'); file.flush()
        file.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ProgramError('BUSY', 'Another programmer owns the lock') from exc
        try: yield
        finally:
            file.seek(0)
            if os.name == 'nt': msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
            else: fcntl.flock(file.fileno(), fcntl.LOCK_UN)


def run_programmer(vitis, *, probe=False, fpga_only=False, timeout=180, root=ROOT):
    xsct, server = vitis/'bin/xsct.bat', vitis/'bin/hw_server.bat'
    if not xsct.is_file() or not server.is_file():
        raise ProgramError('TOOLS', 'XSCT/hw_server missing under ' + str(vitis))
    evidence = verify_artifacts(root, fpga_only)
    base = root/'artifacts/logs/program_board'; base.mkdir(parents=True, exist_ok=True)
    run = base/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ'); run.mkdir()
    report = {**evidence, 'mode': 'PROBE' if probe else 'FPGA_ONLY' if fpga_only else 'FPGA_AND_ARM',
              'status': 'RUNNING', 'network_validation': 'NOT_RUN', 'physical_inference': 'NOT_RUN', 'log_directory': str(run)}
    owned_server = None
    try:
        with programming_lock(base/'program.lock'), (run/'hw_server.log').open('w', encoding='utf-8') as server_log:
            try:
                if not port_open(3121):
                    owned_server = subprocess.Popen([str(server)], stdout=server_log, stderr=subprocess.STDOUT,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                    deadline = time.monotonic() + 20
                    while not port_open(3121):
                        if owned_server.poll() is not None or time.monotonic() >= deadline:
                            raise ProgramError('SERVER', 'Owned hw_server failed to become ready')
                        time.sleep(0.3)
                mode = 'probe' if probe else 'fpga-only' if fpga_only else 'program'
                with (run/'jtag.log').open('w', encoding='utf-8') as log:
                    process = subprocess.Popen([str(xsct), str(root/'code/04_system/final/program_board_jtag.tcl'), mode],
                        cwd=root, stdout=log, stderr=subprocess.STDOUT,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                    try: process.wait(timeout=timeout)
                    except subprocess.TimeoutExpired:
                        stop_owned(process)
                        raise ProgramError('TIMEOUT', 'XSCT exceeded ' + str(timeout) + ' seconds')
                    except BaseException:
                        stop_owned(process)
                        raise
                output = (run/'jtag.log').read_text(encoding='utf-8', errors='replace')
                expected = {'probe': 'PROBE_OK', 'fpga-only': 'FPGA_PS_READY', 'program': 'PROGRAMMED_ARM_RESUMED'}[mode]
                if process.returncode != 0 or 'ZQNN_RESULT: ' + expected not in output:
                    match = re.search(r'ZQNN_ERROR: ([A-Z_]+): ([^\r\n]+)', output)
                    raise ProgramError(match[1] if match else 'XSCT', match[2] if match else 'Missing success marker; XSCT exit ' + str(process.returncode))
                report['status'] = expected
            finally:
                if owned_server is not None: stop_owned(owned_server)
    except KeyboardInterrupt as exc:
        report.update(status='ERROR', error_code='INTERRUPTED', detail='Interrupted by user', hint=HINTS['INTERRUPTED'])
        raise ProgramError('INTERRUPTED', 'Interrupted by user') from exc
    except ProgramError as exc:
        report.update(status='ERROR', error_code=exc.code, detail=str(exc), hint=HINTS.get(exc.code, HINTS['XSCT']))
        raise
    except (OSError, subprocess.SubprocessError) as exc:
        report.update(status='ERROR', error_code='XSCT', detail=str(exc), hint=HINTS['XSCT'])
        raise ProgramError('XSCT', str(exc)) from exc
    finally:
        if (run/'jtag.log').is_file():
            report['stages'] = re.findall(r'ZQNN_STAGE: ([A-Z_]+)', (run/'jtag.log').read_text(encoding='utf-8', errors='replace'))
            report['board_may_be_modified'] = 'RESET' in report['stages']
        (run/'result.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        (base/'latest.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print('Programming report: ' + str(run/'result.json'))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vitis', type=Path, default=Path(os.environ.get('XILINX_VITIS', 'C:/Xilinx/Vitis/2023.2')))
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--check-only', action='store_true', help='Files/tools only; no hw_server or JTAG access')
    modes.add_argument('--probe', action='store_true', help='Read JTAG targets only; no reset, programming or memory writes')
    parser.add_argument('--fpga-only', action='store_true', help='Initialize FPGA/PS without downloading or starting ARM ELF')
    parser.add_argument('--timeout', type=int, default=180)
    args = parser.parse_args()
    if not 30 <= args.timeout <= 600: parser.error('--timeout must be 30..600 seconds')
    try:
        if args.check_only:
            result = verify_artifacts(fpga_only=args.fpga_only)
            if not all((args.vitis/'bin'/tool).is_file() for tool in ('xsct.bat', 'hw_server.bat')):
                raise ProgramError('TOOLS', 'Vitis XSCT/hw_server missing')
            print(json.dumps({**result, 'status': 'FILES_TOOLS_OK', 'board_execution': 'NOT_RUN'}, indent=2))
        else:
            result = run_programmer(args.vitis, probe=args.probe, fpga_only=args.fpga_only, timeout=args.timeout)
            print('RESULT: ' + result['status'])
            if not args.probe:
                print('JTAG loading is volatile. Repeat after power loss. Network/inference were not validated.')
                print('For the full application connect Ethernet before boot (JL2121 link timeout) and run tools/deploy_board.ps1.')
        return 0
    except ProgramError as exc:
        print('STOPPED [' + exc.code + ']: ' + str(exc), file=sys.stderr)
        print(HINTS.get(exc.code, HINTS['XSCT']), file=sys.stderr)
        return 2


if __name__ == '__main__': raise SystemExit(main())
