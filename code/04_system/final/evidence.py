"""Bind portable acceptance to a current run, source and exact log bytes."""

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[3]
RUN = ROOT / 'artifacts/reports/system/run_manifest.json'

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def source_fingerprint():
    files = {str(p.relative_to(ROOT)).replace('\\', '/'): sha(p)
             for directory in ('code', 'fpga/source', 'tests', 'models/training') for p in (ROOT/directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts
             and p.suffix in {'.c', '.cpp', '.h', '.hpp', '.py', '.tcl', '.sv', '.ld', '.json', '.bin', '.qcfg'}
             and 'datasets' not in p.parts}
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()

def step_status(name):
    try:
        run = json.loads(RUN.read_text())
        if run['source_sha256'] != source_fingerprint(): return 'BLOCKED'
        step = run['steps'][name]
        path = ROOT / step['log']
        if not path.is_file() or sha(path) != step['log_sha256']: return 'BLOCKED'
        return 'PASS' if step['returncode'] == 0 else 'FAIL'
    except (OSError, KeyError, ValueError): return 'BLOCKED'
