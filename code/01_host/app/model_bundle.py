"""Check that QCFG descriptors and payload come from the active manifest/weights."""
import importlib.util
import tempfile
from pathlib import Path


def verify_qcfg_manifest(manifest_path: Path, qcfg: bytes, version: int) -> None:
    tools = Path(__file__).resolve().parents[2] / '03_fpga_pl/tools/pack_model.py'
    spec = importlib.util.spec_from_file_location('zqnn_bundle_packer', tools)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with tempfile.TemporaryDirectory() as directory:
        expected = Path(directory) / 'expected.qcfg'
        module.pack(manifest_path, expected, version)
        if expected.read_bytes() != qcfg:
            raise ValueError('QCFG does not match active model weights and quantization descriptors')
