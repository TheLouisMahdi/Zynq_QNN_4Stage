from __future__ import annotations

import time
from pathlib import Path
from typing import Mapping, Protocol, Sequence, Union

import cv2
import numpy as np

from config import *
from core_types import EyePrediction, MouthPrediction, MultiROIInference

# Frame-level AI inference
EYE_CLASSES = ('OPEN', 'PARTIAL', 'CLOSED', 'OCCLUDED', 'UNCERTAIN')
EYE_MODEL_CLASSES = ('OPEN', 'CLOSED')
MOUTH_CLASSES = tuple(MOUTH_AI_CLASS_NAMES)
MOUTH_MODEL_CLASSES = ('NON_YAWN', 'YAWNING')


class InferenceBackend(Protocol):
    @property
    def name(self) -> str:
        ...

    @property
    def available(self) -> bool:
        ...

    def infer(self, image: np.ndarray) -> np.ndarray:
        ...


def _softmax(values: np.ndarray) -> np.ndarray:
    array = np.asarray(values, dtype=np.float64).reshape(-1)
    if array.size == 0 or not np.all(np.isfinite(array)):
        raise ValueError('Model output is empty or non-finite')
    shifted = array - np.max(array)
    exponential = np.exp(shifted)
    denominator = exponential.sum()
    if denominator <= 0.0:
        raise ValueError('Invalid softmax denominator')
    return (exponential / denominator).astype(np.float32)


def _normalize_probabilities(output: np.ndarray, expected_count: int) -> np.ndarray:
    values = np.asarray(output, dtype=np.float32).reshape(-1)
    if values.size != expected_count:
        raise ValueError(f'Model returned {values.size} values; expected {expected_count}')
    # Quantized softmax outputs can sum to e.g. 0.992 or 1.008 after
    # dequantization. They are already probabilities and must be renormalized,
    # not passed through a second softmax (which would flatten thresholds).
    total = float(values.sum())
    if np.all(values >= -0.02) and np.all(values <= 1.02) and 0.85 <= total <= 1.15:
        probabilities = np.clip(values, 0.0, 1.0)
    else:
        probabilities = _softmax(values)
    probabilities = np.clip(probabilities, 0.0, 1.0)
    probabilities /= max(float(probabilities.sum()), 1e-12)
    return probabilities


def _resize_channels(image: np.ndarray, height: int, width: int, channels: int) -> np.ndarray:
    array = np.asarray(image)
    if array.ndim == 2:
        if channels == 1:
            prepared = array
        elif channels == 3:
            prepared = cv2.cvtColor(array.astype(np.uint8, copy=False), cv2.COLOR_GRAY2RGB)
        else:
            raise ValueError(f'Unsupported model channel count: {channels}')
    elif array.ndim == 3 and array.shape[2] in (1, 3, 4):
        if array.shape[2] == 1:
            single = array[:, :, 0]
            prepared = single if channels == 1 else cv2.cvtColor(single.astype(np.uint8, copy=False), cv2.COLOR_GRAY2RGB)
        elif array.shape[2] == 4:
            rgb = cv2.cvtColor(array.astype(np.uint8, copy=False), cv2.COLOR_RGBA2RGB)
            prepared = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY) if channels == 1 else rgb
        else:
            prepared = cv2.cvtColor(array, cv2.COLOR_RGB2GRAY) if channels == 1 else array
    else:
        raise ValueError(f'Unsupported image shape: {array.shape}')
    if prepared.shape[0] != height or prepared.shape[1] != width:
        prepared = cv2.resize(prepared, (int(width), int(height)), interpolation=cv2.INTER_AREA)
    if channels == 1 and prepared.ndim == 2:
        prepared = prepared[:, :, None]
    return np.ascontiguousarray(prepared)


class NoModelBackend:
    @property
    def name(self) -> str:
        return 'NO_MODEL'

    @property
    def available(self) -> bool:
        return False

    def infer(self, image: np.ndarray) -> np.ndarray:
        raise RuntimeError('No trained AI model is configured')


class TFLiteBackend:
    def __init__(
        self,
        model_path: Union[str, Path],
        *,
        supported_class_counts: Sequence[int],
        num_threads: int = TFLITE_NUM_THREADS,
        normalize_to_unit: bool = False,
    ) -> None:
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise FileNotFoundError(self.model_path)
        try:
            import tflite_runtime.interpreter as lite

            interpreter_type = lite.Interpreter
            resolver_type = getattr(lite, 'OpResolverType', None)
        except ImportError:
            try:
                import tensorflow as tf

                interpreter_type = tf.lite.Interpreter
                resolver_type = tf.lite.experimental.OpResolverType
            except ImportError as exc:
                raise RuntimeError('A TFLite interpreter is required') from exc
        supported = tuple(sorted({int(value) for value in supported_class_counts}))
        if not supported or any(value <= 1 for value in supported):
            raise ValueError('supported_class_counts must contain values greater than one')
        self.supported_class_counts = supported
        self.normalize_to_unit = bool(normalize_to_unit)
        self.runtime_mode = 'DEFAULT'
        kwargs = {
            'model_path': str(self.model_path),
            'num_threads': max(1, int(num_threads)),
        }
        fallback = getattr(resolver_type, 'BUILTIN_WITHOUT_DEFAULT_DELEGATES', None)
        use_safe_kernels = bool(fallback is not None and not TFLITE_USE_DEFAULT_DELEGATES)
        if use_safe_kernels:
            # Some Windows TensorFlow/XNNPACK combinations terminate the process
            # inside allocate_tensors(), so a Python exception cannot be caught.
            # Disable default delegates before the first allocation attempt.
            print(f'[AI] {self.model_path.name}: using safe built-in TFLite kernels (XNNPACK disabled).')
            self.interpreter = interpreter_type(
                **kwargs,
                experimental_op_resolver_type=fallback,
            )
            self.interpreter.allocate_tensors()
            self.runtime_mode = 'BUILTIN_WITHOUT_DEFAULT_DELEGATES'
        else:
            self.interpreter = interpreter_type(**kwargs)
            try:
                self.interpreter.allocate_tensors()
            except Exception as exc:
                if 'XNNPACK' not in str(exc).upper() or fallback is None:
                    raise
                self.interpreter = None
                print(
                    f'[AI] {self.model_path.name}: XNNPACK allocation failed; '
                    'using built-in TFLite kernels.'
                )
                self.interpreter = interpreter_type(
                    **kwargs,
                    experimental_op_resolver_type=fallback,
                )
                self.interpreter.allocate_tensors()
                self.runtime_mode = 'BUILTIN_WITHOUT_DEFAULT_DELEGATES'
        self.input_detail = self.interpreter.get_input_details()[0]
        self.output_detail = self.interpreter.get_output_details()[0]
        self.class_count = int(np.prod(self.output_detail['shape']))
        if self.class_count not in self.supported_class_counts:
            raise ValueError(
                f'{self.model_path.name} has {self.class_count} outputs; '
                f'expected one of {self.supported_class_counts}'
            )

    @property
    def name(self) -> str:
        suffix = ':NO_DEFAULT_DELEGATES' if self.runtime_mode != 'DEFAULT' else ''
        return f'TFLITE:{self.model_path.name}{suffix}'

    @property
    def available(self) -> bool:
        return True

    def _prepare(self, image: np.ndarray) -> np.ndarray:
        shape = tuple(int(value) for value in self.input_detail['shape'])
        if len(shape) != 4 or shape[0] != 1:
            raise ValueError(f'Unsupported TFLite input shape: {shape}')
        # TFLite image models are normally NHWC. NCHW is handled for compatibility.
        if shape[-1] in (1, 3):
            layout = 'NHWC'
            height, width, channels = shape[1], shape[2], shape[3]
        elif shape[1] in (1, 3):
            layout = 'NCHW'
            channels, height, width = shape[1], shape[2], shape[3]
        else:
            raise ValueError(f'Could not infer TFLite image layout from {shape}')
        tensor = _resize_channels(image, height, width, channels).astype(np.float32)
        if self.normalize_to_unit:
            tensor /= 255.0
        if layout == 'NCHW':
            tensor = np.transpose(tensor, (2, 0, 1))
        tensor = tensor[None, ...]
        dtype = self.input_detail['dtype']
        if np.issubdtype(dtype, np.integer):
            scale, zero = self.input_detail.get('quantization', (0.0, 0))
            if not scale:
                raise ValueError('Quantized TFLite input has no valid scale')
            tensor = np.rint(tensor / float(scale) + float(zero))
            limits = np.iinfo(dtype)
            tensor = np.clip(tensor, limits.min, limits.max)
        return np.ascontiguousarray(tensor.astype(dtype))

    def infer(self, image: np.ndarray) -> np.ndarray:
        tensor = self._prepare(image)
        self.interpreter.set_tensor(self.input_detail['index'], tensor)
        self.interpreter.invoke()
        output = self.interpreter.get_tensor(self.output_detail['index'])
        out_dtype = self.output_detail['dtype']
        if np.issubdtype(out_dtype, np.integer):
            scale, zero = self.output_detail.get('quantization', (0.0, 0))
            if scale:
                output = (output.astype(np.float32) - float(zero)) * float(scale)
        return _normalize_probabilities(output, self.class_count)


def _prediction_confidence(probabilities: np.ndarray) -> tuple[int, float]:
    index = int(np.argmax(probabilities))
    sorted_values = np.sort(probabilities)
    margin = float(sorted_values[-1] - sorted_values[-2]) if probabilities.size > 1 else float(sorted_values[-1])
    confidence = float(probabilities[index] * (0.5 + 0.5 * margin))
    return index, confidence


def _eye_prediction(probabilities: np.ndarray) -> EyePrediction:
    values = np.asarray(probabilities).reshape(-1)
    if values.size == len(EYE_MODEL_CLASSES):
        binary = _normalize_probabilities(values, len(EYE_MODEL_CLASSES))
        index, confidence = _prediction_confidence(binary)
        return EyePrediction(
            open_probability=float(binary[0]), partial_probability=0.0,
            closed_probability=float(binary[1]), occluded_probability=0.0,
            uncertain_probability=float(max(0.0, 1.0 - confidence)), confidence=confidence,
            class_name=EYE_MODEL_CLASSES[index],
        )
    p = _normalize_probabilities(values, len(EYE_CLASSES))
    index, confidence = _prediction_confidence(p)
    return EyePrediction(
        open_probability=float(p[0]),
        partial_probability=float(p[1]),
        closed_probability=float(p[2]),
        occluded_probability=float(p[3]),
        uncertain_probability=float(p[4]),
        confidence=confidence,
        class_name=EYE_CLASSES[index],
    )


def _mouth_prediction(probabilities: np.ndarray) -> MouthPrediction:
    values = np.asarray(probabilities).reshape(-1)
    if values.size == len(MOUTH_MODEL_CLASSES):
        binary = _normalize_probabilities(values, len(MOUTH_MODEL_CLASSES))
        index, confidence = _prediction_confidence(binary)
        return MouthPrediction(
            closed_probability=0.0, normal_open_probability=float(binary[0]),
            talking_probability=0.0, yawning_probability=float(binary[1]),
            occluded_probability=0.0, uncertain_probability=float(max(0.0, 1.0 - confidence)),
            confidence=confidence, class_name=MOUTH_MODEL_CLASSES[index],
        )
    p = _normalize_probabilities(values, len(MOUTH_CLASSES))
    index, confidence = _prediction_confidence(p)
    return MouthPrediction(
        closed_probability=float(p[0]),
        normal_open_probability=float(p[1]),
        talking_probability=float(p[2]),
        yawning_probability=float(p[3]),
        occluded_probability=float(p[4]),
        uncertain_probability=float(p[5]),
        confidence=confidence,
        class_name=MOUTH_CLASSES[index],
    )


class MultiROIInferenceEngine:
    def __init__(self, *, eye_backend: InferenceBackend, mouth_backend: InferenceBackend) -> None:
        self.eye_backend = eye_backend
        self.mouth_backend = mouth_backend

    @property
    def eye_available(self) -> bool:
        return bool(self.eye_backend.available)

    @property
    def mouth_available(self) -> bool:
        return bool(self.mouth_backend.available)

    @property
    def available(self) -> bool:
        return bool(self.eye_available or self.mouth_available)

    @property
    def backend_name(self) -> str:
        names = []
        if self.eye_available:
            names.append(f'EYE={self.eye_backend.name}')
        if self.mouth_available:
            names.append(f'MOUTH={self.mouth_backend.name}')
        return '+'.join(names) if names else 'NO_MODEL'

    def infer(self, rois: Mapping[str, np.ndarray]) -> MultiROIInference:
        started = time.perf_counter()
        if not self.available:
            return MultiROIInference(
                available=False,
                backend_name=self.backend_name,
                eye_available=False,
                mouth_available=False,
                error='TRAINED_MODEL_NOT_AVAILABLE',
            )
        left = None
        right = None
        mouth = None
        errors: list[str] = []
        if self.eye_available:
            missing = [name for name in ('left_eye', 'right_eye') if name not in rois]
            if missing:
                errors.append(f'MISSING_EYE_ROIS:{missing}')
            else:
                try:
                    left = _eye_prediction(self.eye_backend.infer(rois['left_eye']))
                    right = _eye_prediction(self.eye_backend.infer(rois['right_eye']))
                except Exception as exc:
                    errors.append(f'EYE_INFERENCE_FAILED:{exc}')
        if self.mouth_available:
            if 'mouth' not in rois:
                errors.append('MISSING_MOUTH_ROI')
            else:
                try:
                    mouth = _mouth_prediction(self.mouth_backend.infer(rois['mouth']))
                except Exception as exc:
                    errors.append(f'MOUTH_INFERENCE_FAILED:{exc}')
        eye_success = bool(left is not None and right is not None)
        mouth_success = mouth is not None
        return MultiROIInference(
            available=bool(eye_success or mouth_success),
            backend_name=self.backend_name,
            eye_available=eye_success,
            mouth_available=mouth_success,
            left_eye=left,
            right_eye=right,
            mouth=mouth,
            latency_ms=(time.perf_counter() - started) * 1000.0,
            error='|'.join(errors),
        )


def create_inference_engine() -> MultiROIInferenceEngine:
    mode = str(AI_INFERENCE_BACKEND).strip().upper()
    if mode == 'NONE':
        return MultiROIInferenceEngine(eye_backend=NoModelBackend(), mouth_backend=NoModelBackend())
    if mode == 'MOUTH_TFLITE':
        eye = NoModelBackend()
        mouth = TFLiteBackend(
            MOUTH_TFLITE_MODEL_PATH,
            supported_class_counts=MOUTH_SUPPORTED_OUTPUT_COUNTS,
            normalize_to_unit=False,
        )
    elif mode == 'TFLITE':
        eye = TFLiteBackend(
            EYE_TFLITE_MODEL_PATH,
            supported_class_counts=EYE_SUPPORTED_OUTPUT_COUNTS,
            normalize_to_unit=True,
        )
        mouth = TFLiteBackend(
            MOUTH_TFLITE_MODEL_PATH,
            supported_class_counts=MOUTH_SUPPORTED_OUTPUT_COUNTS,
            normalize_to_unit=False,
        )
    else:
        raise ValueError(f'Unsupported AI_INFERENCE_BACKEND: {mode}')
    engine = MultiROIInferenceEngine(eye_backend=eye, mouth_backend=mouth)
    print(f'[AI] Backend ready: {engine.backend_name}')
    return engine
