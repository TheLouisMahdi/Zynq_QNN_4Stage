from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Optional, Union

import numpy as np

from config import *
from core_types import CalibrationSnapshot, CalibrationState, PoseBin
from fatigue import BilateralBlinkDetector

# Passive calibration
CALIBRATION_POSE_BINS = (PoseBin.FRONTAL, PoseBin.LEFT, PoseBin.RIGHT, PoseBin.UP, PoseBin.DOWN)

@dataclass
class _PoseAccumulator:
    left_open_samples: deque[float] = field(default_factory=lambda: deque(maxlen=AUTO_CALIBRATION_SAMPLE_CAPACITY))
    right_open_samples: deque[float] = field(default_factory=lambda: deque(maxlen=AUTO_CALIBRATION_SAMPLE_CAPACITY))
    left_closed_samples: deque[float] = field(default_factory=lambda: deque(maxlen=128))
    right_closed_samples: deque[float] = field(default_factory=lambda: deque(maxlen=128))
    valid_seconds: float = 0.0
    left_open: Optional[float] = None
    right_open: Optional[float] = None
    left_closed: Optional[float] = None
    right_closed: Optional[float] = None
    left_open_mad: Optional[float] = None
    right_open_mad: Optional[float] = None

def _clamp(value: float, minimum: float, maximum: float) -> float:
    return float(max(minimum, min(maximum, value)))

def _ema(previous: Optional[float], value: float, alpha: float) -> float:
    if previous is None:
        return float(value)
    return float((1.0 - alpha) * previous + alpha * value)

def _robust_mad(values: deque[float]) -> float:
    array = np.asarray(values, dtype=np.float64)
    if array.size == 0:
        return float('inf')
    center = np.median(array)
    return float(np.median(np.abs(array - center)))

class PassiveAutoCalibrator:
    PROFILE_SCHEMA_VERSION = 1

    def __init__(self) -> None:
        self.pose_profiles = {pose_bin: _PoseAccumulator() for pose_bin in CALIBRATION_POSE_BINS}
        self.mouth_samples = deque(maxlen=AUTO_CALIBRATION_SAMPLE_CAPACITY)
        self.mouth_baseline: Optional[float] = None
        self.started_at: Optional[float] = None
        self.last_timestamp: Optional[float] = None
        self.valid_observation_seconds = 0.0
        self.blink_detector = BilateralBlinkDetector()
        self._both_closed = False
        self._closure_start: Optional[float] = None
        self._closure_pose_bin = PoseBin.FRONTAL
        self._event_min_left = float('inf')
        self._event_min_right = float('inf')
        self.natural_blink_count = 0
        self.state = CalibrationState.BOOTSTRAP
        self.last_reason = ''

    @staticmethod
    def _validate_ear(value: float, name: str) -> float:
        result = float(value)
        if not math.isfinite(result) or not EAR_VALID_MIN <= result <= EAR_VALID_MAX:
            raise ValueError(f'{name} outside valid EAR range: {result}')
        return result

    @staticmethod
    def _validate_mar(value: float) -> float:
        result = float(value)
        if not math.isfinite(result) or not 0.0 <= result <= MAR_VALID_MAX:
            raise ValueError(f'MAR outside valid range: {result}')
        return result

    def reject_observation(self, *, timestamp: Optional[float], pose_bin: Union[PoseBin, str]=PoseBin.EXTREME, quality_score: float=0.0, reason: str='OBSERVATION_REJECTED') -> CalibrationSnapshot:
        now = time.monotonic() if timestamp is None else float(timestamp)
        if self.started_at is None:
            self.started_at = now
        self.last_timestamp = now
        try:
            resolved_pose = PoseBin(pose_bin)
        except (TypeError, ValueError):
            resolved_pose = PoseBin.EXTREME
        self.blink_detector.mark_gap(now)
        self._both_closed = False
        self._closure_start = None
        self._event_min_left = float('inf')
        self._event_min_right = float('inf')
        self.last_reason = str(reason)[:240]
        self._update_state()
        try:
            safe_quality = _clamp(float(quality_score), 0.0, 1.0)
        except (TypeError, ValueError, OverflowError):
            safe_quality = 0.0
        return self.snapshot(active_pose_bin=resolved_pose, quality_score=safe_quality)

    @staticmethod
    def _profile_ready(profile: _PoseAccumulator) -> bool:
        if profile.left_open is None or profile.right_open is None:
            return False
        left_relative_mad = float('inf') if profile.left_open_mad is None else profile.left_open_mad / max(profile.left_open, 1e-06)
        right_relative_mad = float('inf') if profile.right_open_mad is None else profile.right_open_mad / max(profile.right_open, 1e-06)
        return bool(len(profile.left_open_samples) >= AUTO_CALIBRATION_MIN_OPEN_SAMPLES and len(profile.right_open_samples) >= AUTO_CALIBRATION_MIN_OPEN_SAMPLES and (left_relative_mad <= OPEN_BASELINE_MAX_RELATIVE_MAD) and (right_relative_mad <= OPEN_BASELINE_MAX_RELATIVE_MAD))

    def _refresh_profile(self, pose_bin: PoseBin) -> None:
        profile = self.pose_profiles[pose_bin]
        if profile.left_open_samples:
            profile.left_open = float(np.percentile(profile.left_open_samples, OPEN_BASELINE_PERCENTILE))
            profile.left_open_mad = _robust_mad(profile.left_open_samples)
        if profile.right_open_samples:
            profile.right_open = float(np.percentile(profile.right_open_samples, OPEN_BASELINE_PERCENTILE))
            profile.right_open_mad = _robust_mad(profile.right_open_samples)
        if profile.left_closed_samples:
            profile.left_closed = float(np.percentile(profile.left_closed_samples, CLOSED_BASELINE_PERCENTILE))
        elif profile.left_open is not None:
            profile.left_closed = float(profile.left_open * CLOSED_BASELINE_FALLBACK_RATIO)
        if profile.right_closed_samples:
            profile.right_closed = float(np.percentile(profile.right_closed_samples, CLOSED_BASELINE_PERCENTILE))
        elif profile.right_open is not None:
            profile.right_closed = float(profile.right_open * CLOSED_BASELINE_FALLBACK_RATIO)
        if self.mouth_samples:
            self.mouth_baseline = _clamp(float(np.percentile(self.mouth_samples, 25.0)), MAR_BASELINE_MIN, MAR_BASELINE_MAX)

    @staticmethod
    def _closure_degree(value: float, open_baseline: Optional[float], closed_baseline: Optional[float]) -> float:
        if open_baseline is None:
            return 0.0
        if closed_baseline is None:
            closed_baseline = open_baseline * CLOSED_BASELINE_FALLBACK_RATIO
        denominator = open_baseline - closed_baseline
        if denominator <= 1e-06:
            return 0.0
        return _clamp((open_baseline - value) / denominator, 0.0, 1.0)

    def _nearest_ready_profile(self, pose_bin: PoseBin) -> _PoseAccumulator:
        profile = self.pose_profiles[pose_bin]
        if self._profile_ready(profile):
            return profile
        frontal = self.pose_profiles[PoseBin.FRONTAL]
        if self._profile_ready(frontal):
            return frontal
        ready = [candidate for candidate in self.pose_profiles.values() if self._profile_ready(candidate)]
        return ready[0] if ready else profile

    def _update_blink_event(
        self,
        *,
        now: float,
        pose_bin: PoseBin,
        left_ear: float,
        right_ear: float,
        left_degree: float,
        right_degree: float,
    ) -> None:
        event = self.blink_detector.update(
            now=now,
            left_degree=left_degree,
            right_degree=right_degree,
            left_ear=left_ear,
            right_ear=right_ear,
        )
        self._both_closed = bool(
            left_degree >= BLINK_START_DEGREE
            and right_degree >= BLINK_START_DEGREE
        )
        if not event.completed:
            return
        profile = self.pose_profiles[pose_bin]
        if math.isfinite(event.min_left_ear):
            profile.left_closed_samples.append(event.min_left_ear)
        if math.isfinite(event.min_right_ear):
            profile.right_closed_samples.append(event.min_right_ear)
        self.natural_blink_count += 1
        self._refresh_profile(pose_bin)

    def _update_state(self) -> None:
        frontal_ready = self._profile_ready(self.pose_profiles[PoseBin.FRONTAL])
        ready_pose_bins = [pose_bin for pose_bin, profile in self.pose_profiles.items() if self._profile_ready(profile)]
        if self.valid_observation_seconds < AUTO_CALIBRATION_MIN_VALID_SEC:
            self.state = CalibrationState.LEARNING_OPEN_BASELINE
        elif not frontal_ready:
            self.state = CalibrationState.LEARNING_OPEN_BASELINE
        elif self.natural_blink_count < AUTO_CALIBRATION_MIN_BLINKS:
            self.state = CalibrationState.READY_OPEN_ONLY
        elif len(ready_pose_bins) < len(CALIBRATION_POSE_BINS):
            self.state = CalibrationState.LEARNING_POSE_PROFILES
        else:
            self.state = CalibrationState.READY_ADAPTIVE

    def update(self, *, timestamp: Optional[float], left_ear: float, right_ear: float, mar: float, pose_bin: Union[PoseBin, str], quality_score: float, valid_observation: bool, ai_open_confidence: Optional[float]=None, ai_closed_confidence: Optional[float]=None) -> CalibrationSnapshot:
        now = time.monotonic() if timestamp is None else float(timestamp)
        if self.started_at is None:
            self.started_at = now
        try:
            pose_bin = PoseBin(pose_bin)
        except ValueError:
            pose_bin = PoseBin.EXTREME
        dt = 0.0 if self.last_timestamp is None else max(0.0, now - self.last_timestamp)
        self.last_timestamp = now
        if not valid_observation or pose_bin is PoseBin.EXTREME or quality_score < 0.0:
            return self.reject_observation(timestamp=now, pose_bin=pose_bin, quality_score=quality_score, reason='OBSERVATION_REJECTED')
        try:
            left_ear = self._validate_ear(left_ear, 'left_ear')
            right_ear = self._validate_ear(right_ear, 'right_ear')
            mar = self._validate_mar(mar)
            quality_score = _clamp(float(quality_score), 0.0, 1.0)
        except (TypeError, ValueError, OverflowError) as exc:
            return self.reject_observation(timestamp=now, pose_bin=pose_bin, quality_score=quality_score, reason=f'METRIC_REJECTED:{exc}')
        if dt <= 0.5:
            self.valid_observation_seconds += dt
            self.pose_profiles[pose_bin].valid_seconds += dt
        profile = self._nearest_ready_profile(pose_bin)
        left_degree = self._closure_degree(left_ear, profile.left_open, profile.left_closed)
        right_degree = self._closure_degree(right_ear, profile.right_open, profile.right_closed)
        if ai_open_confidence is None:
            open_candidate = bool(not self._both_closed and left_degree < 0.55 and (right_degree < 0.55))
        else:
            open_candidate = bool(ai_open_confidence >= 0.9)
        target_profile = self.pose_profiles[pose_bin]
        if open_candidate:
            target_profile.left_open_samples.append(left_ear)
            target_profile.right_open_samples.append(right_ear)
            if mar <= MAR_BASELINE_MAX:
                self.mouth_samples.append(mar)
            self._refresh_profile(pose_bin)
        decision_profile = self._nearest_ready_profile(pose_bin)
        left_degree = self._closure_degree(left_ear, decision_profile.left_open, decision_profile.left_closed)
        right_degree = self._closure_degree(right_ear, decision_profile.right_open, decision_profile.right_closed)
        if ai_closed_confidence is not None and ai_closed_confidence < 0.50:
            left_degree *= 0.85
            right_degree *= 0.85
        self._update_blink_event(
            now=now,
            pose_bin=pose_bin,
            left_ear=left_ear,
            right_ear=right_ear,
            left_degree=left_degree,
            right_degree=right_degree,
        )
        if self._profile_ready(target_profile) and quality_score >= ONLINE_ADAPTATION_MIN_QUALITY and open_candidate and (left_degree <= OPEN_SAMPLE_CLOSURE_DEGREE_MAX) and (right_degree <= OPEN_SAMPLE_CLOSURE_DEGREE_MAX):
            target_profile.left_open = _ema(target_profile.left_open, left_ear, ONLINE_EYE_BASELINE_ALPHA)
            target_profile.right_open = _ema(target_profile.right_open, right_ear, ONLINE_EYE_BASELINE_ALPHA)
            if mar <= MAR_BASELINE_MAX:
                self.mouth_baseline = _clamp(_ema(self.mouth_baseline, mar, ONLINE_MOUTH_BASELINE_ALPHA), MAR_BASELINE_MIN, MAR_BASELINE_MAX)
        self.last_reason = ''
        self._update_state()
        return self.snapshot(active_pose_bin=pose_bin, quality_score=quality_score)

    def snapshot(self, *, active_pose_bin: PoseBin=PoseBin.FRONTAL, quality_score: float=0.0) -> CalibrationSnapshot:
        ready_bins = tuple((pose_bin.value for pose_bin, profile in self.pose_profiles.items() if self._profile_ready(profile)))
        frontal = self.pose_profiles[PoseBin.FRONTAL]
        open_count = min(len(frontal.left_open_samples), len(frontal.right_open_samples))
        time_progress = min(1.0, self.valid_observation_seconds / max(AUTO_CALIBRATION_MIN_VALID_SEC, 1e-06))
        sample_progress = min(1.0, open_count / max(AUTO_CALIBRATION_MIN_OPEN_SAMPLES, 1))
        blink_progress = min(1.0, self.natural_blink_count / max(AUTO_CALIBRATION_MIN_BLINKS, 1))
        progress = float(0.4 * time_progress + 0.4 * sample_progress + 0.2 * blink_progress)
        ready = self.state in {CalibrationState.READY_OPEN_ONLY, CalibrationState.LEARNING_POSE_PROFILES, CalibrationState.READY_ADAPTIVE}
        return CalibrationSnapshot(state=self.state, progress=progress, ready=ready, active_pose_bin=active_pose_bin, valid_observation_seconds=float(self.valid_observation_seconds), open_sample_count=int(open_count), natural_blink_count=int(self.natural_blink_count), ready_pose_bins=ready_bins, quality_score=float(quality_score), reason=self.last_reason)

    def export_profile(self) -> dict[str, Any]:
        return {'schema_version': self.PROFILE_SCHEMA_VERSION, 'created_unix': time.time(), 'calibration_state': self.state.value, 'valid_observation_seconds': self.valid_observation_seconds, 'natural_blink_count': self.natural_blink_count, 'mouth_baseline': self.mouth_baseline, 'pose_profiles': {pose_bin.value: {'left_open': profile.left_open, 'right_open': profile.right_open, 'left_closed': profile.left_closed, 'right_closed': profile.right_closed, 'left_open_mad': profile.left_open_mad, 'right_open_mad': profile.right_open_mad, 'valid_seconds': profile.valid_seconds, 'open_sample_count': min(len(profile.left_open_samples), len(profile.right_open_samples)), 'closed_sample_count': min(len(profile.left_closed_samples), len(profile.right_closed_samples))} for pose_bin, profile in self.pose_profiles.items()}}

    def import_profile(self, data: Mapping[str, Any]) -> None:
        if int(data.get('schema_version', -1)) != self.PROFILE_SCHEMA_VERSION:
            raise ValueError('Unsupported calibration profile schema')
        pose_data = data.get('pose_profiles')
        if not isinstance(pose_data, Mapping):
            raise ValueError('Profile has no pose_profiles mapping')
        for pose_bin in CALIBRATION_POSE_BINS:
            item = pose_data.get(pose_bin.value)
            if not isinstance(item, Mapping):
                continue
            profile = self.pose_profiles[pose_bin]
            for name in ('left_open', 'right_open', 'left_closed', 'right_closed', 'left_open_mad', 'right_open_mad'):
                value = item.get(name)
                setattr(profile, name, None if value is None else float(value))
            profile.valid_seconds = float(item.get('valid_seconds', 0.0))
            open_count = min(int(item.get('open_sample_count', 0)), AUTO_CALIBRATION_MIN_OPEN_SAMPLES)
            if profile.left_open is not None and profile.right_open is not None:
                profile.left_open_samples.extend([profile.left_open] * open_count)
                profile.right_open_samples.extend([profile.right_open] * open_count)
            closed_count = min(int(item.get('closed_sample_count', 0)), AUTO_CALIBRATION_MIN_BLINKS)
            if profile.left_closed is not None and profile.right_closed is not None:
                profile.left_closed_samples.extend([profile.left_closed] * closed_count)
                profile.right_closed_samples.extend([profile.right_closed] * closed_count)
        self.valid_observation_seconds = float(data.get('valid_observation_seconds', 0.0))
        self.natural_blink_count = int(data.get('natural_blink_count', 0))
        mouth = data.get('mouth_baseline')
        self.mouth_baseline = None if mouth is None else float(mouth)
        self._update_state()

    def reset(self) -> None:
        self.__init__()


# Profile persistence
try:
    from config import PYTHON_DIR
except ImportError:
    PYTHON_DIR = Path(__file__).resolve().parent
_SAFE_NAME = re.compile('[^A-Za-z0-9_.-]+')

def _safe_profile_name(name: str) -> str:
    cleaned = _SAFE_NAME.sub('_', str(name).strip())
    cleaned = cleaned.strip('._')
    if not cleaned:
        raise ValueError('Profile name is empty after sanitization')
    return cleaned[:80]

def camera_fingerprint(*, source: object, width: int, height: int, extra: str='') -> str:
    payload = f'{source!r}|{int(width)}x{int(height)}|{extra}'.encode('utf-8')
    return hashlib.sha256(payload).hexdigest()[:16]

class CalibrationProfileStore:
    STORE_SCHEMA_VERSION = 1

    def __init__(self, root: Optional[Union[Path, str]]=None) -> None:
        self.root = Path(root if root is not None else Path(PYTHON_DIR) / 'profiles')
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, profile_name: str) -> Path:
        return self.root / f'{_safe_profile_name(profile_name)}.json'

    @staticmethod
    def _validate_payload(payload: Mapping[str, Any]) -> None:
        if not isinstance(payload, Mapping):
            raise TypeError('Calibration payload must be a mapping')
        if 'schema_version' not in payload:
            raise ValueError('Calibration payload has no schema_version')
        if 'pose_profiles' not in payload:
            raise ValueError('Calibration payload has no pose_profiles')

    def save(self, profile_name: str, calibration_payload: Mapping[str, Any], *, camera_id: Optional[str]=None, metadata: Optional[Mapping[str, Any]]=None) -> Path:
        self._validate_payload(calibration_payload)
        destination = self._path(profile_name)
        envelope = {'store_schema_version': self.STORE_SCHEMA_VERSION, 'profile_name': _safe_profile_name(profile_name), 'saved_unix': time.time(), 'camera_id': camera_id, 'metadata': dict(metadata or {}), 'calibration': dict(calibration_payload)}
        serialized = json.dumps(envelope, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        fd, temporary_name = tempfile.mkstemp(prefix=f'.{destination.stem}.', suffix='.tmp', dir=str(self.root), text=True)
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as handle:
                handle.write(serialized)
                handle.write('\n')
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, destination)
        finally:
            if temporary_path.exists():
                temporary_path.unlink(missing_ok=True)
        return destination

    def load(self, profile_name: str, *, expected_camera_id: Optional[str]=None, allow_camera_mismatch: bool=False) -> dict[str, Any]:
        path = self._path(profile_name)
        data = json.loads(path.read_text(encoding='utf-8'))
        if int(data.get('store_schema_version', -1)) != self.STORE_SCHEMA_VERSION:
            raise ValueError('Unsupported profile-store schema')
        calibration = data.get('calibration')
        self._validate_payload(calibration)
        stored_camera_id = data.get('camera_id')
        if expected_camera_id is not None and stored_camera_id not in (None, expected_camera_id) and (not allow_camera_mismatch):
            raise ValueError('Camera fingerprint changed; passive recalibration is required')
        return data

    def load_calibration(self, profile_name: str, **kwargs) -> dict[str, Any]:
        return dict(self.load(profile_name, **kwargs)['calibration'])

    def exists(self, profile_name: str) -> bool:
        return self._path(profile_name).exists()

    def delete(self, profile_name: str) -> bool:
        path = self._path(profile_name)
        if not path.exists():
            return False
        path.unlink()
        return True

    def list_profiles(self) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for path in sorted(self.root.glob('*.json')):
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
                results.append({'name': data.get('profile_name', path.stem), 'path': str(path), 'saved_unix': data.get('saved_unix'), 'camera_id': data.get('camera_id'), 'calibration_state': data.get('calibration', {}).get('calibration_state')})
            except (OSError, json.JSONDecodeError):
                results.append({'name': path.stem, 'path': str(path), 'corrupt': True})
        return results
