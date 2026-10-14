"""Publish an immutable model bundle and atomically switch one Host config pointer."""

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'code/01_host'))
from app.host_app import load_qcfg
from app.model_bundle import verify_qcfg_manifest

def activate(manifest_path, qcfg_path, host_config):
    manifest_path, qcfg_path, host_config = map(lambda p: Path(p).resolve(), (manifest_path, qcfg_path, host_config))
    version, qcfg = load_qcfg(qcfg_path)
    verify_qcfg_manifest(manifest_path, qcfg, version)
    model = json.loads(manifest_path.read_text())
    if model['classes'] != ['alert', 'low_vigilant', 'drowsy']:
        raise ValueError('Class order does not match the deployed application')
    if (model['input']['shape'], model['input']['dtype'], model['input']['pixel_format'], model['input']['layout']) != ([64, 64, 3], 'uint8', 'RGB', 'HWC'):
        raise ValueError('Input tensor does not match the deployed application')
    if model.get('calibration', {}).get('dataset_calibrated') is False:
        raise ValueError('Demo model cannot be activated as a trained model')
    last = [layer for layer in model['layers'] if layer['op'] == 'fc'][0]
    if abs(float(last['quant']['output_scale']) - 1 / 32) > 1e-12:
        raise ValueError('Final logit scale must be 1/32')
    config = json.loads(host_config.read_text(encoding='utf-8'))
    base = host_config.parent.parent
    release_path = Path(config['release_config'])
    release = json.loads((release_path if release_path.is_absolute() else base/release_path).read_text())
    release['model']['config_version'] = version
    digest = hashlib.sha256(qcfg).hexdigest()
    bundle = ROOT / f'models/bundles/v{version}_{digest[:16]}'
    if bundle.exists(): raise ValueError(f'Bundle already exists; review/reuse explicitly: {bundle}')
    bundle.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=bundle.parent) as directory:
        staging = Path(directory) / 'bundle'; staging.mkdir()
        weights = manifest_path.parent / model['weights_file']
        # Normalize the internal path: absolute external weight paths are never retained.
        shutil.copy2(weights, staging/'weights.bin')
        if model['weights_file'] == 'weights.bin':
            shutil.copy2(manifest_path, staging/'model_manifest.json')
        else:
            model['weights_file'] = 'weights.bin'
            (staging/'model_manifest.json').write_text(json.dumps(model, indent=2)+'\n')
        (staging/'config.qcfg').write_bytes(qcfg)
        (staging/'release_config.json').write_text(json.dumps(release, indent=2)+'\n')
        hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in staging.iterdir()}
        (staging/'bundle_hashes.json').write_text(json.dumps(hashes, indent=2)+'\n')
        os.replace(staging, bundle)
    config.update(model_manifest=str(bundle/'model_manifest.json'),
                  accelerator_config=str(bundle/'config.qcfg'), release_config=str(bundle/'release_config.json'))
    # One atomic pointer update prevents mixed config/manifest activation after a crash.
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=host_config.parent, delete=False) as file:
        json.dump(config, file, indent=2); file.write('\n'); file.flush(); os.fsync(file.fileno())
        temporary = file.name
    os.replace(temporary, host_config)
    return bundle

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--qcfg', required=True, type=Path)
    parser.add_argument('--host-config', type=Path, default=ROOT/'code/01_host/config/project_config.json')
    args = parser.parse_args()
    print(activate(args.manifest, args.qcfg, args.host_config))
