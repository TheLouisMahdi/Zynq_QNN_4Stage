"""Prepare a U8 Host-wire ROI and its exact active-model Golden logits."""

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
from pathlib import Path
import json
import sys
import hashlib
import argparse
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'code/01_host'))
from app.host_app import load_qcfg
from app.model_bundle import verify_qcfg_manifest
from golden.golden_int8 import run_manifest

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host-config', type=Path, default=ROOT/'code/01_host/config/project_config.json')
    args = parser.parse_args()
    host_config = args.host_config.resolve()
    settings = json.loads(host_config.read_text())
    def resolve(key):
        path = Path(settings[key]); return path if path.is_absolute() else (host_config.parent.parent/path).resolve()
    config, manifest = resolve('accelerator_config'), resolve('model_manifest')
    version, qcfg = load_qcfg(config); verify_qcfg_manifest(manifest, qcfg, version)
    roi = (np.arange(64 * 64 * 3).reshape(64, 64, 3) % 256).astype(np.uint8)
    logits = run_manifest(roi, manifest).astype('<i4')
    out = ROOT/'artifacts/deployment/first_board_case'; out.mkdir(parents=True, exist_ok=True)
    (out/'roi_rgb_u8.bin').write_bytes(roi.tobytes())
    (out/'expected_logits_i32.bin').write_bytes(logits.tobytes())
    evidence = {'config_version': version, 'model_purpose': 'active bundle numeric validation; model quality requires independent evaluation',
        'input': {'shape': [64, 64, 3], 'dtype': 'uint8', 'layout': 'HWC', 'pixel_format': 'RGB'},
        'logits': logits.tolist(), 'config_path': str(config.relative_to(ROOT)) if config.is_relative_to(ROOT) else str(config), 'qcfg_sha256': hashlib.sha256(qcfg).hexdigest(),
        'roi_sha256': hashlib.sha256(roi.tobytes()).hexdigest(),
        'manifest_sha256': hashlib.sha256(manifest.read_bytes()).hexdigest()}
    (out/'case.json').write_text(json.dumps(evidence, indent=2)+'\n')
    print(json.dumps(evidence))

if __name__ == '__main__': main()
