
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import argparse
import queue
import socket
import subprocess
import unittest
from pathlib import Path
from benchmark_board import run

ROOT = _PROJECT_ROOT

class BenchmarkToolsTests(unittest.TestCase):
    def start_server(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
        server = subprocess.Popen([str(ROOT/'artifacts/bin/stage2_server.exe'), str(port)],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(server.stdout.readline().strip(), f'READY {port}')
        return server, argparse.Namespace(host='127.0.0.1', port=port,
            config=ROOT/'code/04_system/config/config_v1.qcfg', mode='synthetic',
            dataset_index=None, camera_index=0, timeout=5, soak_seconds=None,
            frames=3, stop_cycles=20, warmup_timeout=10, scope='stub')

    @staticmethod
    def close_server(server):
        try: server.wait(timeout=3)
        except subprocess.TimeoutExpired: server.terminate(); server.wait(timeout=3)
        server.stdout.close()

    def test_warmup_is_excluded_and_stop_has_twenty_samples(self):
        server, args = self.start_server()
        try:
            result = run(args)
            self.assertEqual(result['valid'], 3)
            self.assertEqual(result['invalid'], 0)
            self.assertGreater(result['warmup_results_excluded'], 0)
            self.assertEqual(result['stop_samples'], 20)
            self.assertEqual(len(result['stop_ack_samples_ms']), 20)
            self.assertEqual(result['scope'], 'stub')
            self.assertGreater(result['e2e_p95_ms'], 0)
        finally: self.close_server(server)

    def test_stub_cannot_produce_physical_evidence(self):
        server, args = self.start_server(); args.scope = 'physical'
        try:
            with self.assertRaisesRegex(RuntimeError, 'REAL firmware'): run(args)
        finally: self.close_server(server)

if __name__ == '__main__': unittest.main()
