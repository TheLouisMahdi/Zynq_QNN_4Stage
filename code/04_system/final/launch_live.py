"""Verify files, load the system through JTAG, then start local/network-camera LIVE."""
from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import argparse
import importlib.util
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit
from evidence import sha

ROOT = Path(__file__).resolve().parents[3]
HOST = ROOT/'code/01_host'
sys.path.insert(0, str(HOST))


def verify_deployed_arm(build: dict, package: dict, root: Path):
    if build.get('status') != 'PASS' or build.get('backend') != 'REAL':
        raise ValueError('A successful REAL ARM build is required')
    required = {'artifacts/vitis/arm_ps_p8_idx32/zqnn_arm_ps/Debug/zqnn_arm_ps.elf',
                'fpga/builds/system_p8_idx32/zqnn_system_wrapper.bit',
                'fpga/builds/system_p8_idx32/zqnn_system.xsa'}
    if not required.issubset(build['files']) or not required.issubset(package['files']):
        raise ValueError('Production ELF/BIT/XSA provenance is incomplete')
    # SDK headers/libraries are build inputs, not deployment dependencies.
    for name, digest in build['files'].items():
        if name.startswith('code/') or name in required:
            if not (root/name).is_file() or sha(root/name) != digest:
                raise ValueError(f'REAL ARM build input changed or missing: {name}')


def preflight(config: Path, allow_untrained: bool = False) -> dict:
    from app.host_app import load_qcfg
    from app.model_bundle import verify_qcfg_manifest
    cfg = json.loads(config.read_text(encoding='utf-8'))
    base = config.resolve().parent.parent
    def resolve(value):
        path = Path(value)
        return path if path.is_absolute() else base/path
    manifest_path = resolve(cfg['model_manifest'])
    model = json.loads(manifest_path.read_text())
    version, qcfg = load_qcfg(resolve(cfg['accelerator_config']))
    verify_qcfg_manifest(manifest_path, qcfg, version)
    release = json.loads(resolve(cfg['release_config']).read_text())
    if release['model']['config_version'] != version:
        raise ValueError('Release config version does not match QCFG')
    package = ROOT/'artifacts/deployment/offline_release/package_manifest.json'
    # Extracted release ZIP puts its manifest in the root; workspace keeps it beside the ZIP.
    if not package.is_file(): package = ROOT/'package_manifest.json'
    manifest = json.loads(package.read_text())
    build = json.loads((ROOT/'artifacts/vitis/arm_ps_p8_idx32/zqnn_arm_ps/Debug/build_manifest.json').read_text())
    verify_deployed_arm(build, manifest, ROOT)
    for name, digest in manifest['files'].items():
        path = ROOT/name
        if not path.is_file() or sha(path) != digest:
            raise ValueError(f'Packaged release file changed or missing: {name}')
    missing = [name for name in ('numpy', 'cv2', 'PySide6') if importlib.util.find_spec(name) is None]
    if missing: raise ValueError('Missing host dependencies: '+', '.join(missing))
    untrained = (str(model['model_version']).startswith(('test-', 'demo')) or
                 model.get('calibration', {}).get('dataset_calibrated') is not True)
    if untrained and not allow_untrained:
        raise ValueError('Active model is test/demo or lacks dataset calibration. Final fatigue deployment is blocked; '
                         '--allow-untrained explicitly permits engineering output only')
    return {'files': 'PASS', 'model_version': model['model_version'],
            'model_scope': 'UNTRAINED_ENGINEERING' if untrained else 'CALIBRATED_MODEL_QUALITY_NOT_CERTIFIED',
            'board_execution': 'NOT_RUN', 'board': cfg['network']['board_ip'], 'port': cfg['network']['port']}


def wait_port(host: str, port: int, seconds: float):
    deadline = time.monotonic()+seconds
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.5): return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f'No TCP listener at {host}:{port} within {seconds:g}s; see the JTAG log and LAN configuration')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    camera = parser.add_mutually_exclusive_group()
    camera.add_argument('--camera', type=int, help='local webcam index (default: 0)')
    camera.add_argument('--camera-url', help='complete HTTP/HTTPS/RTSP LAN camera URL')
    parser.add_argument('--config', type=Path, default=HOST/'config/project_config.json')
    parser.add_argument('--vitis', type=Path, default=Path(os.environ.get('XILINX_VITIS', 'C:/Xilinx/Vitis/2023.2')))
    parser.add_argument('--preflight', action='store_true', help='offline file checks only; no network/JTAG/camera access')
    parser.add_argument('--skip-program', action='store_true', help='attach to an already running board')
    parser.add_argument('--allow-untrained', action='store_true', help='explicit engineering output with the current test model')
    args = parser.parse_args()
    if args.camera is not None and args.camera not in range(10):
        parser.error('--camera must be between 0 and 9')
    if args.camera_url is not None:
        try:
            url = urlsplit(args.camera_url or '')
            valid_url = url.scheme in {'http', 'https', 'rtsp'} and bool(url.hostname)
            if url.port is not None: valid_url = valid_url and url.port in range(1, 65536)
        except ValueError: valid_url = False
        if not valid_url: parser.error('--camera-url must identify a complete HTTP/HTTPS/RTSP stream')
    camera_args = ['--camera-url', args.camera_url] if args.camera_url is not None else ['--camera', str(args.camera if args.camera is not None else 0)]
    try:
        readiness = preflight(args.config, args.allow_untrained)
        print(json.dumps(readiness, indent=2))
        if args.preflight: return 0
        logdir = ROOT/'artifacts/logs/live_deployment'; logdir.mkdir(parents=True, exist_ok=True)
        if not args.skip_program:
            xsct = args.vitis/'bin/xsct.bat'
            server = args.vitis/'bin/hw_server.bat'
            if not xsct.is_file() or not server.is_file(): raise ValueError('Vitis XSCT/hw_server is unavailable')
            owned_server = None
            with (logdir/'hw_server.log').open('w', encoding='utf-8') as server_log:
                try:
                    try: wait_port('127.0.0.1', 3121, 0.6)
                    except RuntimeError:
                        owned_server = subprocess.Popen([str(server)], stdout=server_log, stderr=subprocess.STDOUT,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                        wait_port('127.0.0.1', 3121, 15)
                    with (logdir/'jtag.log').open('w', encoding='utf-8') as log:
                        subprocess.run([str(xsct), str(Path(__file__).with_name('run_final_system_jtag.tcl'))],
                                       cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=120, check=True)
                finally:
                    if owned_server is not None:
                        if os.name == 'nt':
                            subprocess.run(['taskkill', '/PID', str(owned_server.pid), '/T', '/F'],
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        else: owned_server.terminate()
        wait_port(readiness['board'], readiness['port'], 20)
        # Camera source is passed directly to Python, never interpolated into a shell.
        return subprocess.call([sys.executable, str(HOST/'run_gui.py'), '--live', '--autostart',
                                '--config', str(args.config), *camera_args,
                                '--board-host', readiness['board'], '--board-port', str(readiness['port'])], cwd=ROOT)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'Deployment stopped: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__': raise SystemExit(main())
