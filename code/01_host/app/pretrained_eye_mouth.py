"""Ready-made classifiers for the laptop demo; no FPGA inference in this module."""

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
from pathlib import Path
import hashlib
import json
import numpy as np
import cv2
import onnxruntime as ort

ROOT = Path(__file__).resolve().parents[3]
MODEL_DIR = ROOT / 'models/pretrained/pretrained_eye_mouth'


class PretrainedModels:
    def __init__(self):
        manifest = json.loads((MODEL_DIR / 'model_sources.json').read_text(encoding='utf-8'))
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.sessions = {}
        for name in ('eye', 'mouth'):
            item = manifest[name]
            path = MODEL_DIR / item['file']
            if hashlib.sha256(path.read_bytes()).hexdigest() != item['sha256']:
                raise ValueError(f'{name} model hash mismatch; restore the downloaded model')
            session = ort.InferenceSession(str(path), options, providers=['CPUExecutionProvider'])
            shape = session.get_inputs()[0].shape
            if len(shape) != 4 or shape[1] != 3 or not all(isinstance(x, int) and x > 0 for x in shape[2:]):
                raise ValueError(f'Unexpected {name} input shape: {shape}')
            if session.get_inputs()[0].type != 'tensor(float)':
                raise ValueError(f'Unexpected {name} input dtype')
            self.sessions[name] = session

    def probability_open(self, name, bgr):
        if bgr is None or bgr.size == 0:
            raise ValueError('Empty ROI')
        session = self.sessions[name]
        node = session.get_inputs()[0]
        height, width = node.shape[2:]
        image = cv2.resize(bgr, (width, height), interpolation=cv2.INTER_LINEAR).astype(np.float32)
        # Both upstream pipelines consume BGR crops, with different normalization.
        image = (image - 127.0) / 255.0 if name == 'eye' else image / 255.0
        tensor = np.ascontiguousarray(image.transpose(2, 0, 1)[None])
        output = session.run(None, {node.name: tensor})[0].reshape(-1)
        if name == 'eye':
            if len(output) != 2 or abs(float(output.sum()) - 1.0) > 0.01:
                raise ValueError('Unexpected eye softmax output')
            probability = float(output[0])  # Intel class order: open, closed
        else:
            if len(output) != 1:
                raise ValueError('Unexpected mouth output')
            probability = float(output[0])  # VSDLM exported sigmoid probability
        if not np.isfinite(probability) or not 0 <= probability <= 1:
            raise ValueError('Invalid classifier probability')
        return probability

    def check(self):
        result = {'backend': 'LAPTOP_CPU', 'board_execution': 'NOT_RUN', 'models': {}}
        for name in self.sessions:
            probabilities = [self.probability_open(name, np.full((40, 64, 3), x, np.uint8))
                             for x in (0, 127, 255)]
            result['models'][name] = {'input': self.sessions[name].get_inputs()[0].shape,
                                     'probabilities_on_synthetic_inputs': probabilities,
                                     'status': 'LOAD_AND_INFERENCE_PASS'}
        result['accuracy'] = 'NOT_MEASURED'
        return result


EYES = {'Left eye': (362, 385, 387, 263, 373, 380),
        'Right eye': (33, 160, 158, 133, 153, 144)}
MOUTH = (61, 291, 0, 17, 13, 14, 78, 308)


def opening_ratios(points):
    def distance(a, b):
        return float(np.linalg.norm(points[a] - points[b]))
    ratios = []
    for indexes in EYES.values():
        a, b, c, d, e, f = indexes
        width = distance(a, d)
        if width < 8:
            raise ValueError('Eye too small for a usable measurement')
        ratios.append((distance(b, f) + distance(c, e)) / (2 * width))
    width = distance(61, 291)
    if width < 12:
        raise ValueError('Mouth too small for a usable measurement')
    ratios.append(distance(13, 14) / width)
    return np.asarray(ratios)


def crop_region(frame, points, indexes, mouth=False):
    selected = points[list(indexes)]
    center = (selected.min(axis=0) + selected.max(axis=0)) / 2
    width = max(float(np.ptp(selected[:, 0])), 1)
    height = max(float(np.ptp(selected[:, 1])), width * (0.6 if mouth else 0.45))
    width *= 1.4
    height *= 1.4
    x1, y1 = np.floor(center - [width / 2, height / 2]).astype(int)
    x2, y2 = np.ceil(center + [width / 2, height / 2]).astype(int)
    h, w = frame.shape[:2]
    if x1 < 0 or y1 < 0 or x2 > w or y2 > h or x2 - x1 < 8 or y2 - y1 < 6:
        raise ValueError('ROI outside frame or too small')
    roi = frame[y1:y2, x1:x2]
    if float(cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY).mean()) < 15:
        raise ValueError('ROI too dark')
    return roi, (x1, y1, x2, y2)


class RelativeOpening:
    """C/O capture closed/open reference ratios, not probability calibration."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.references = {}
        self.pending = None
        self.samples = []

    def begin(self, kind):
        self.pending = kind
        self.samples = []

    def update(self, ratios):
        if self.pending:
            self.samples.append(ratios.copy())
            if len(self.samples) >= 12:
                self.references[self.pending] = np.median(self.samples, axis=0)
                self.pending = None
                self.samples = []
        if 'closed' not in self.references or 'open' not in self.references:
            return [None] * 3
        closed, opened = self.references['closed'], self.references['open']
        delta = opened - closed
        minimum = np.asarray([0.04, 0.04, 0.06])
        return [float(np.clip((value - low) / span, 0, 1) * 100) if span >= limit else None
                for value, low, span, limit in zip(ratios, closed, delta, minimum)]
