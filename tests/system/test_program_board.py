"""Offline artifact checks, process ownership and mocked XSCT fault scenarios."""
from pathlib import Path
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'code/04_system/final'))
import program_board as pb
import launch_live


def make_bit(part='7z020clg400'):
    data = struct.pack('>H', 9) + b'123456789' + b'\x00\x01'
    for tag, field in ((b'a', b'design\0'), (b'b', part.encode()+b'\0'), (b'c', b'date\0'), (b'd', b'time\0')):
        data += tag + struct.pack('>H', len(field)) + field
    return data + b'e' + struct.pack('>I', 4) + b'data'


def fixture(root):
    elf = bytearray(24); elf[:6] = b'\x7fELF\x01\x01'; struct.pack_into('<HH', elf, 16, 2, 40)
    files = {pb.BIT: make_bit(), pb.XSA: b'xsa', pb.INIT: b'ps7', pb.ELF: elf,
             'code/02_arm_ps/src/main.c': b'firmware'}
    hashes = {}
    for name, data in files.items():
        path = root/name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
        hashes[name] = pb.digest(path)
    config = root/'code/04_system/config/release_config.json'; config.parent.mkdir(parents=True)
    config.write_text(json.dumps({'hardware': {'board': 'ALINX AX7Z020B', 'part': 'xc7z020clg400-2'}}))
    (root/'package_manifest.json').write_text(json.dumps({'files': hashes}))
    (root/pb.ELF).with_name('build_manifest.json').write_text(json.dumps({'status': 'PASS', 'backend': 'REAL', 'files': hashes}))
    vitis = root/'toolchain'
    (vitis/'bin').mkdir(parents=True)
    for name in ('xsct.bat', 'hw_server.bat'): (vitis/'bin'/name).touch()
    return vitis


class ArtifactsTests(unittest.TestCase):
    def test_real_frozen_artifacts_pass_without_board(self):
        self.assertEqual(pb.verify_artifacts()['bit_part'], '7z020clg400')

    def test_extracted_package_and_fpga_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); fixture(root)
            self.assertEqual(pb.verify_artifacts(root)['profile'], 'ALINX AX7Z020B')
            (root/pb.ELF).unlink()
            self.assertNotIn(pb.ELF, pb.verify_artifacts(root, True)['artifact_hashes'])
            with self.assertRaises(pb.ProgramError): pb.verify_artifacts(root)

    def test_changed_firmware_and_ps7_are_rejected(self):
        for name in ('code/02_arm_ps/src/main.c', pb.INIT):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                root = Path(folder); fixture(root); (root/name).write_bytes(b'changed')
                with self.assertRaises(pb.ProgramError) as caught: pb.verify_artifacts(root)
                self.assertEqual(caught.exception.code, 'ARTIFACTS')

    def test_wrong_chip_rejected_even_with_matching_hashes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); fixture(root); (root/pb.BIT).write_bytes(make_bit('7z010clg400'))
            for path in (root/'package_manifest.json', (root/pb.ELF).with_name('build_manifest.json')):
                data = json.loads(path.read_text()); data['files'][pb.BIT] = pb.digest(root/pb.BIT)
                path.write_text(json.dumps(data))
            with self.assertRaisesRegex(pb.ProgramError, 'Wrong bitstream'): pb.verify_artifacts(root)

    def test_truncated_bitstream_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'image.bit'; path.write_bytes(make_bit()[:-1])
            with self.assertRaises(pb.ProgramError): pb.bit_part(path)

    def test_check_only_has_no_jtag_or_network_access(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); vitis = fixture(root)
            checked = pb.verify_artifacts(root)
            with patch.object(sys, 'argv', ['program_board.py', '--check-only', '--vitis', str(vitis)]), \
                 patch.object(pb, 'verify_artifacts', return_value=checked), \
                 patch.object(pb.subprocess, 'Popen', side_effect=AssertionError('Unexpected process')), \
                 patch.object(pb.socket, 'create_connection', side_effect=AssertionError('Unexpected network')):
                self.assertEqual(pb.main(), 0)

    def test_lock_prevents_concurrent_programming_and_releases_after_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            lock = Path(folder)/'program.lock'
            with pb.programming_lock(lock):
                with self.assertRaises(pb.ProgramError) as caught:
                    with pb.programming_lock(lock): self.fail('Concurrent lock acquired')
                self.assertEqual(caught.exception.code, 'BUSY')
            with pb.programming_lock(lock): pass


class ProcessTests(unittest.TestCase):
    def scenario(self, *, borrowed=True, output='ZQNN_STAGE: RESET\nZQNN_RESULT: PROGRAMMED_ARM_RESUMED\n',
                 returncode=0, wait_error=None, ready=True):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); vitis = fixture(root)
            server = Mock(pid=201); server.poll.return_value = None
            process = Mock(pid=202, returncode=returncode); process.wait.side_effect = wait_error
            def start(command, **kwargs):
                if command[0].endswith('hw_server.bat'): return server
                kwargs['stdout'].write(output); kwargs['stdout'].flush(); return process
            ports = [True] if borrowed else [False, ready]
            with patch.object(pb.subprocess, 'Popen', side_effect=start), \
                 patch.object(pb, 'port_open', side_effect=ports), \
                 patch.object(pb, 'stop_owned') as stop:
                if not ready: server.poll.return_value = 1
                try:
                    report = pb.run_programmer(vitis, root=root, timeout=30)
                    error = None
                except pb.ProgramError as caught:
                    report = json.loads((root/'artifacts/logs/program_board/latest.json').read_text())
                    error = caught.code
                return report, error, [call.args[0].pid for call in stop.call_args_list]

    def test_borrowed_server_is_not_killed(self):
        report, error, stopped = self.scenario()
        self.assertIsNone(error); self.assertEqual(stopped, [])
        self.assertEqual(report['status'], 'PROGRAMMED_ARM_RESUMED')
        self.assertEqual(report['network_validation'], 'NOT_RUN')
        self.assertTrue(report['board_may_be_modified'])

    def test_owned_server_is_closed_on_success(self):
        _, error, stopped = self.scenario(borrowed=False)
        self.assertIsNone(error); self.assertEqual(stopped, [201])

    def test_owned_server_failure_never_launches_programmer(self):
        _, error, stopped = self.scenario(borrowed=False, ready=False)
        self.assertEqual(error, 'SERVER'); self.assertEqual(stopped, [201])

    def test_timeout_stops_xsct_tree_and_owned_server(self):
        report, error, stopped = self.scenario(borrowed=False, wait_error=subprocess.TimeoutExpired('xsct', 30))
        self.assertEqual(error, 'TIMEOUT'); self.assertEqual(stopped, [202, 201])
        self.assertEqual(report['status'], 'ERROR')

    def test_interrupt_stops_xsct_but_leaves_borrowed_server(self):
        _, error, stopped = self.scenario(wait_error=KeyboardInterrupt())
        self.assertEqual(error, 'INTERRUPTED'); self.assertEqual(stopped, [202])

    def test_exit_zero_without_success_marker_is_rejected(self):
        _, error, _ = self.scenario(output='unknown output\n')
        self.assertEqual(error, 'XSCT')

    def test_stage_fault_is_reported_and_server_closed(self):
        report, error, stopped = self.scenario(borrowed=False, output='ZQNN_STAGE: DDR\nZQNN_ERROR: DDR: initialization failed\n', returncode=2)
        self.assertEqual(error, 'DDR'); self.assertEqual(report['stages'], ['DDR']); self.assertEqual(stopped, [201])

    def test_full_launcher_uses_shared_programmer(self):
        with patch.object(sys, 'argv', ['launch_live.py']), \
             patch.object(launch_live, 'preflight', return_value={'board': '192.168.1.10', 'port': 5000}), \
             patch.object(launch_live, 'run_programmer') as programmer, \
             patch.object(launch_live, 'wait_port'), \
             patch.object(launch_live.subprocess, 'call', return_value=0):
            self.assertEqual(launch_live.main(), 0)
            programmer.assert_called_once()


class TclPipelineTests(unittest.TestCase):
    def test_real_xsct_with_mocked_hardware_commands(self):
        xsct = Path(os.environ.get('XILINX_VITIS', 'C:/Xilinx/Vitis/2023.2'))/'bin/xsct.bat'
        if not xsct.is_file(): self.skipTest('Vitis XSCT unavailable; mock pipeline test needs the XSCT interpreter')
        harness = Path(__file__).with_name('program_board_mock.tcl')
        result = subprocess.run([str(xsct), str(harness), str(ROOT/'code/04_system/final/program_board_jtag.tcl')],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('MOCK_PIPELINE: PASS scenarios=16', result.stdout)
        self.assertIn('real_ps7=PASS strict_poll=PASS', result.stdout)


if __name__ == '__main__': unittest.main(verbosity=2)
