"""Check that QCFG descriptors and payload come from the active manifest/weights."""

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import importlib.util
import tempfile
from pathlib import Path


def verify_qcfg_manifest(manifest_path: Path, qcfg: bytes, version: int) -> None:
    tools = _PROJECT_ROOT / 'fpga/source/tools/pack_model.py'
    spec = importlib.util.spec_from_file_location('zqnn_bundle_packer', tools)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with tempfile.TemporaryDirectory() as directory:
        expected = Path(directory) / 'expected.qcfg'
        module.pack(manifest_path, expected, version)
        if expected.read_bytes() != qcfg:
            raise ValueError('QCFG does not match active model weights and quantization descriptors')
