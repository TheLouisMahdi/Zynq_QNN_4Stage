import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.model_bundle import verify_qcfg_manifest
from model.model_pipeline import TinyFatigueCNN, export_quantized, torch

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('activate_bundle_test', ROOT/'code/04_system/final/activate_model_bundle.py')
activation = importlib.util.module_from_spec(spec); spec.loader.exec_module(activation)
pack_spec = importlib.util.spec_from_file_location('pack_bundle_test', ROOT/'code/03_fpga_pl/tools/pack_model.py')
packer = importlib.util.module_from_spec(pack_spec); pack_spec.loader.exec_module(packer)

@unittest.skipIf(torch is None, 'PyTorch unavailable')
class ModelActivationTests(unittest.TestCase):
    def test_activation_switches_one_pointer_to_verified_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            manifest, _ = export_quantized(TinyFatigueCNN().eval(), base/'export',
                calibration={'method': 'synthetic activation test', 'dataset_calibrated': True})
            qcfg = base/'export/config.qcfg'; packer.pack(manifest, qcfg, 3)
            host_config = base/'host_config.json'
            host_config.write_text(json.dumps({'release_config': str(ROOT/'code/04_system/config/release_config.json')}))
            with patch.object(activation, 'ROOT', base):
                bundle = activation.activate(manifest, qcfg, host_config)
                config = json.loads(host_config.read_text())
                self.assertEqual(Path(config['accelerator_config']), bundle/'config.qcfg')
                self.assertEqual(Path(config['model_manifest']), bundle/'model_manifest.json')
                self.assertEqual(json.loads(Path(config['release_config']).read_text())['model']['config_version'], 3)
                verify_qcfg_manifest(Path(config['model_manifest']), Path(config['accelerator_config']).read_bytes(), 3)
                saved = host_config.read_bytes()
                with self.assertRaisesRegex(ValueError, 'already exists'):
                    activation.activate(manifest, qcfg, host_config)
                self.assertEqual(host_config.read_bytes(), saved)

    def test_demo_activation_is_rejected_before_config_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            manifest, _ = export_quantized(TinyFatigueCNN().eval(), base/'export')
            qcfg = base/'export/config.qcfg'; packer.pack(manifest, qcfg, 3)
            host = base/'host.json'; host.write_text('{}')
            with patch.object(activation, 'ROOT', base):
                with self.assertRaisesRegex(ValueError, 'Demo model'):
                    activation.activate(manifest, qcfg, host)
                self.assertEqual(host.read_text(), '{}')
                self.assertFalse((base/'artifacts/model_bundles').exists())

if __name__ == '__main__': unittest.main()
