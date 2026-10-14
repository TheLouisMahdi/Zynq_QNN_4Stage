"""Read-only inspection of v1.4 TFLite interfaces and migration constraints."""
from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def inspect(source: Path) -> dict:
    import tensorflow as tf
    from collections import Counter
    old_manifest = json.loads((source/'models/model_manifest.json').read_text())
    models = []
    for name in ('eye_model.tflite', 'mouth_model.tflite'):
        path = source / 'models' / name
        interpreter = tf.lite.Interpreter(
            model_path=str(path), num_threads=1,
            experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_WITHOUT_DEFAULT_DELEGATES)
        interpreter.allocate_tensors()
        def detail(t):
            return {'name': t['name'], 'shape': t['shape'].tolist(), 'dtype': str(t['dtype'].__name__),
                    'quantization': list(t['quantization'])}
        # TensorFlow's diagnostic API is used only for this report, not production.
        operations = [op['op_name'] for op in interpreter._get_ops_details()]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        expected = old_manifest['eye' if name.startswith('eye') else 'mouth']['sha256']
        if digest != expected:
            raise ValueError(f'Legacy model hash differs from its original manifest: {name}')
        models.append({'path': str(path), 'size_bytes': path.stat().st_size,
                       'sha256': digest, 'matches_original_manifest': True,
                       'inputs': list(map(detail, interpreter.get_input_details())),
                       'outputs': list(map(detail, interpreter.get_output_details())),
                       'operations': operations, 'operation_counts': dict(Counter(operations))})
    return {'source': str(source), 'source_modified': False, 'models': models,
            'active_accelerator': {'input': [1, 64, 64, 3], 'output': [1, 3],
                                   'topology': 'Conv16/Pool/Conv32/Pool/Conv64/Pool/GAP/FC3',
                                   'weight_format': 'QCFG INT8', 'model_version': 'test-a'},
            'direct_weight_copy_compatible': False,
            'arm_runtime': 'Cortex-A9 standalone C; no Python/TFLite interpreter linked',
            'legacy_decision_inputs': ['left/right EAR', 'MAR/center MAR', 'pose yaw/pitch/roll',
                                       'observation quality', 'eye and mouth probabilities', 'timestamps'],
            'migration_status': 'Accelerator/export/protocol adaptation required; no legacy models activated',
            'selected_destination': 'FPGA inference; ARM data movement/communication/fatigue decisions; old FPGA excluded',
            'quality_limit': 'Mouth threshold report has F1=0 but no binding to installed model hash; final accuracy unknown',
            'mouth_threshold_report': json.loads((source/'models/mouth_thresholds.json').read_text())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('D:/project/projet/project v1.4/ps'))
    parser.add_argument('--output', type=Path, default=ROOT/'artifacts/reports/system/deployment_readiness_2026_10_13/legacy_model_inspection.json')
    args = parser.parse_args()
    report = inspect(args.source)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    for model in report['models']:
        print(Path(model['path']).name, model['inputs'], '->', model['outputs'])
        print('Operations:', ', '.join(model['operations']))
    print('Direct QCFG reuse: incompatible; original files unchanged')


if __name__ == '__main__': main()
