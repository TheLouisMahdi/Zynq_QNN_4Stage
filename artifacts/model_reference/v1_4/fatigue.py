from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass
from statistics import median
from typing import Optional

import numpy as np

from config import *
from core_types import EyePrediction, MouthPrediction, MultiROIInference, TemporalEventResult

# Geometric fatigue state
POSE_BINS = ('FRONTAL', 'LEFT', 'RIGHT', 'UP', 'DOWN')


@dataclass(frozen=True)
class BlinkEvent:
    completed: bool = False
    duration_sec: float = 0.0
    min_left_ear: float = float("inf")
    min_right_ear: float = float("inf")
    peak_left_degree: float = 0.0
    peak_right_degree: float = 0.0
    closed_frames: int = 0


class BilateralBlinkDetector:
    """Detect short bilateral closures from raw, unsmoothed eye closure degrees."""

    def __init__(self) -> None:
        self.active = False
        self.started_at: Optional[float] = None
        self.last_valid_at: Optional[float] = None
        self.last_completed_at = float("-inf")
        self.left_cross_at: Optional[float] = None
        self.right_cross_at: Optional[float] = None
        self.min_left_ear = float("inf")
        self.min_right_ear = float("inf")
        self.peak_left_degree = 0.0
        self.peak_right_degree = 0.0
        self.closed_frames = 0
        self.last_duration_sec = 0.0
        self.blocked_until_reopen = False

    def _clear_pending(self) -> None:
        self.left_cross_at = None
        self.right_cross_at = None

    def _clear_candidate(self) -> None:
        self.active = False
        self.started_at = None
        self.last_valid_at = None
        self.min_left_ear = float("inf")
        self.min_right_ear = float("inf")
        self.peak_left_degree = 0.0
        self.peak_right_degree = 0.0
        self.closed_frames = 0
        self._clear_pending()

    def reset(self) -> None:
        self.__init__()

    def mark_gap(self, now: float) -> None:
        now = float(now)
        if self.left_cross_at is not None and now - self.left_cross_at > BLINK_BILATERAL_SYNC_SEC:
            self.left_cross_at = None
        if self.right_cross_at is not None and now - self.right_cross_at > BLINK_BILATERAL_SYNC_SEC:
            self.right_cross_at = None
        if not self.active or self.started_at is None:
            return
        if now - self.started_at > BLINK_MAX_DURATION_SEC + BLINK_MAX_GAP_SEC:
            self.blocked_until_reopen = True
            self._clear_candidate()

    def _start_candidate(
        self,
        *,
        now: float,
        started_at: float,
        left_degree: float,
        right_degree: float,
        left_ear: float,
        right_ear: float,
        bilateral_evidence: bool,
    ) -> None:
        self.active = True
        self.started_at = float(started_at)
        self.last_valid_at = float(now)
        self.min_left_ear = float(left_ear)
        self.min_right_ear = float(right_ear)
        self.peak_left_degree = float(left_degree)
        self.peak_right_degree = float(right_degree)
        self.closed_frames = 1 if bilateral_evidence else 0
        self._clear_pending()

    def update(
        self,
        *,
        now: float,
        left_degree: float,
        right_degree: float,
        left_ear: float,
        right_ear: float,
    ) -> BlinkEvent:
        now = float(now)
        left_degree = float(np.clip(left_degree, 0.0, 1.0))
        right_degree = float(np.clip(right_degree, 0.0, 1.0))
        left_evidence = left_degree >= BLINK_START_DEGREE
        right_evidence = right_degree >= BLINK_START_DEGREE
        bilateral_evidence = bool(left_evidence and right_evidence)
        reopened = bool(
            left_degree <= BLINK_REOPEN_DEGREE
            and right_degree <= BLINK_REOPEN_DEGREE
        )

        if not self.active:
            if self.blocked_until_reopen:
                if reopened:
                    self.blocked_until_reopen = False
                return BlinkEvent()

            if left_evidence and self.left_cross_at is None:
                self.left_cross_at = now
            elif left_degree <= BLINK_REOPEN_DEGREE:
                self.left_cross_at = None
            if right_evidence and self.right_cross_at is None:
                self.right_cross_at = now
            elif right_degree <= BLINK_REOPEN_DEGREE:
                self.right_cross_at = None

            if self.left_cross_at is not None and now - self.left_cross_at > BLINK_BILATERAL_SYNC_SEC:
                self.left_cross_at = None
            if self.right_cross_at is not None and now - self.right_cross_at > BLINK_BILATERAL_SYNC_SEC:
                self.right_cross_at = None

            synchronized = bool(
                self.left_cross_at is not None
                and self.right_cross_at is not None
                and abs(self.left_cross_at - self.right_cross_at) <= BLINK_BILATERAL_SYNC_SEC
            )
            if synchronized and now - self.last_completed_at >= BLINK_REFRACTORY_SEC:
                self._start_candidate(
                    now=now,
                    started_at=min(self.left_cross_at, self.right_cross_at),
                    left_degree=left_degree,
                    right_degree=right_degree,
                    left_ear=left_ear,
                    right_ear=right_ear,
                    bilateral_evidence=bilateral_evidence,
                )
            return BlinkEvent()

        self.last_valid_at = now
        self.min_left_ear = min(self.min_left_ear, float(left_ear))
        self.min_right_ear = min(self.min_right_ear, float(right_ear))
        self.peak_left_degree = max(self.peak_left_degree, left_degree)
        self.peak_right_degree = max(self.peak_right_degree, right_degree)
        if bilateral_evidence:
            self.closed_frames += 1

        duration = 0.0 if self.started_at is None else max(0.0, now - self.started_at)
        if not reopened:
            if duration <= BLINK_MAX_DURATION_SEC + BLINK_MAX_GAP_SEC:
                return BlinkEvent()
            self.blocked_until_reopen = True
            self.last_duration_sec = float(duration)
            self._clear_candidate()
            return BlinkEvent()

        min_peak = min(self.peak_left_degree, self.peak_right_degree)
        peak_asymmetry = abs(self.peak_left_degree - self.peak_right_degree)
        enough_samples = bool(
            self.closed_frames >= BLINK_MIN_CLOSED_FRAMES
            or min_peak >= BLINK_SINGLE_FRAME_PEAK_DEGREE
        )
        completed = bool(
            BLINK_MIN_DURATION_SEC <= duration <= BLINK_MAX_DURATION_SEC
            and min_peak >= BLINK_MIN_PEAK_DEGREE
            and peak_asymmetry <= BLINK_MAX_PEAK_ASYMMETRY
            and enough_samples
        )
        event = BlinkEvent(
            completed=completed,
            duration_sec=float(duration),
            min_left_ear=float(self.min_left_ear),
            min_right_ear=float(self.min_right_ear),
            peak_left_degree=float(self.peak_left_degree),
            peak_right_degree=float(self.peak_right_degree),
            closed_frames=int(self.closed_frames),
        )
        self.last_duration_sec = float(duration)
        if completed:
            self.last_completed_at = now
        self._clear_candidate()
        return event

class FatigueState:

    def __init__(self) -> None:
        self.started_at: Optional[float] = None
        self.last_update_time: Optional[float] = None
        self.previous_observation_valid = False
        self.pose_profiles = {name: {'left_open_samples': deque(maxlen=AUTO_CALIBRATION_SAMPLE_CAPACITY), 'right_open_samples': deque(maxlen=AUTO_CALIBRATION_SAMPLE_CAPACITY), 'left_closed_samples': deque(maxlen=64), 'right_closed_samples': deque(maxlen=64), 'left_open': None, 'right_open': None, 'left_closed': None, 'right_closed': None, 'valid_sec': 0.0} for name in POSE_BINS}
        self.mouth_samples = deque(maxlen=AUTO_CALIBRATION_SAMPLE_CAPACITY)
        self.mouth_baseline: Optional[float] = None
        self.calibration_valid_sec = 0.0
        self.calibration_complete = False
        self.calibration_state = 'BOOTSTRAP'
        self.external_calibration_active = False
        self.external_calibration_progress = 0.0
        self.external_calibration_stable = False
        self.left_closed = False
        self.right_closed = False
        self.both_closed = False
        self.left_degree_history = deque(maxlen=EYE_DEGREE_SMOOTH_WINDOW)
        self.right_degree_history = deque(maxlen=EYE_DEGREE_SMOOTH_WINDOW)
        self.current_bilateral_start: Optional[float] = None
        self.current_bilateral_event_id: Optional[int] = None
        self.next_event_id = 1
        self.current_event_pose_bin = 'FRONTAL'
        self.current_event_min_left = float('inf')
        self.current_event_min_right = float('inf')
        self.blink_detector = BilateralBlinkDetector()
        self.blink_count = 0
        self.last_blink_duration = 0.0
        self.last_blink_peak_degree = 0.0
        self.blink_completed_this_frame = False
        self.wink_count = 0
        self.prolonged_closure_count = 0
        self.vision_microsleep_warning_count = 0
        self.blink_durations = deque()
        self.prolonged_closure_times = deque()
        self.single_eye_start: Optional[float] = None
        self.single_eye_side: Optional[str] = None
        self.wink_suppress_until = float('-inf')
        self.perclos_intervals = deque()
        self.closed_event_durations: dict[int, float] = {}
        self.baseline_perclos_samples = deque(maxlen=120)
        self.speech_mouth_open = False
        self.speech_transition_times = deque()
        self.speech_transition_total = 0
        self.center_mouth_samples = deque(maxlen=AUTO_CALIBRATION_SAMPLE_CAPACITY)
        self.center_mouth_baseline: Optional[float] = None
        self.mar_history = deque(maxlen=MOUTH_SIGNAL_SMOOTH_WINDOW)
        self.center_mar_history = deque(maxlen=MOUTH_SIGNAL_SMOOTH_WINDOW)
        self.yawn_candidate_active = False
        self.yawn_candidate_start: Optional[float] = None
        self.yawn_open_since: Optional[float] = None
        self.yawn_rearm_ready = True
        self.yawn_rearm_close_since: Optional[float] = None
        self.mouth_state = 'NORMAL'
        self.mouth_event_display_until = float('-inf')
        self.yawn_candidate_samples: list[tuple[float, ...]] = []
        self.yawn_below_close_since: Optional[float] = None
        self.yawn_candidate_transition_start_total = 0
        self.last_yawn_time = float('-inf')
        self.yawn_count = 0
        self.yawn_times = deque()
        self.last_mouth_event = 'NONE'
        self.last_yawn_reject_reason = 'NONE'
        self.last_yawn_peak_ratio = 0.0
        self.last_yawn_top_mean_ratio = 0.0
        self.last_yawn_peak_hold_sec = 0.0
        self.last_yawn_talk_fraction = 0.0
        self.last_yawn_channel_agreement = 0.0
        self.last_yawn_plateau_fraction = 0.0
        self.last_yawn_direction_changes = 0
        self.last_yawn_confidence = 0.0
        self.last_speech_recent_transitions = 0
        self.ai_mouth_model_present = False
        self.ai_mouth_usable = False
        self.ai_mouth_class = 'NO_MODEL'
        self.ai_mouth_confidence = 0.0
        self.ai_yawn_probability = 0.0
        self.ai_talking_probability = 0.0
        self.ai_occluded_probability = 0.0
        self.ai_uncertain_probability = 0.0
        self.last_yawn_ai_coverage = 0.0
        self.last_yawn_ai_yawn_mean = 0.0
        self.last_yawn_ai_yawn_peak = 0.0
        self.last_yawn_ai_talk_mean = 0.0
        self.last_yawn_ai_confidence = 0.0
        self.last_yawn_decision_source = 'NONE'
        self.fatigue_score = 0.0
        self.raw_fatigue_score = 0.0
        self.immediate_eye_risk = 0.0
        self.overall_risk_score = 0.0
        self.last_info: Optional[dict] = None

    @staticmethod
    def _clamp(value: float, minimum: float, maximum: float) -> float:
        return float(max(minimum, min(maximum, value)))

    @staticmethod
    def _validate(value: float, name: str, minimum: float, maximum: float) -> float:
        value = float(value)
        if not math.isfinite(value):
            raise ValueError(f'{name} must be finite')
        if not minimum <= value <= maximum:
            raise ValueError(f'{name}={value} outside [{minimum}, {maximum}]')
        return value

    @staticmethod
    def _linear_risk(value: float, low: float, high: float) -> float:
        if value <= low:
            return 0.0
        if value >= high:
            return 1.0
        return float((value - low) / (high - low))

    @staticmethod
    def _ema(previous: Optional[float], value: float, alpha: float) -> float:
        if previous is None:
            return float(value)
        return float((1.0 - alpha) * previous + alpha * value)

    @staticmethod
    def _robust_mad(values) -> float:
        array = np.asarray(list(values), dtype=np.float64)
        if array.size == 0:
            return float('inf')
        center = np.median(array)
        return float(np.median(np.abs(array - center)))

    @staticmethod
    def _pose_bin(yaw: float, pitch: float) -> str:
        if abs(yaw) >= abs(pitch):
            if yaw <= -12.0:
                return 'LEFT'
            if yaw >= 12.0:
                return 'RIGHT'
        else:
            if pitch <= -10.0:
                return 'UP'
            if pitch >= 10.0:
                return 'DOWN'
        return 'FRONTAL'

    def _recompute_profile(self, pose_bin: str) -> None:
        profile = self.pose_profiles[pose_bin]
        left_samples = np.asarray(profile['left_open_samples'], dtype=np.float64)
        right_samples = np.asarray(profile['right_open_samples'], dtype=np.float64)
        if left_samples.size >= 20:
            profile['left_open'] = float(np.percentile(left_samples, OPEN_BASELINE_PERCENTILE))
        if right_samples.size >= 20:
            profile['right_open'] = float(np.percentile(right_samples, OPEN_BASELINE_PERCENTILE))
        if profile['left_closed_samples']:
            profile['left_closed'] = float(np.percentile(np.asarray(profile['left_closed_samples'], dtype=np.float64), CLOSED_BASELINE_PERCENTILE))
        if profile['right_closed_samples']:
            profile['right_closed'] = float(np.percentile(np.asarray(profile['right_closed_samples'], dtype=np.float64), CLOSED_BASELINE_PERCENTILE))

    def _best_profile(self, pose_bin: str) -> dict:
        profile = self.pose_profiles[pose_bin]
        if profile['left_open'] is not None and profile['right_open'] is not None:
            return profile
        frontal = self.pose_profiles['FRONTAL']
        if frontal['left_open'] is not None and frontal['right_open'] is not None:
            return frontal
        candidates = [item for item in self.pose_profiles.values() if item['left_open'] is not None and item['right_open'] is not None]
        if candidates:
            return max(candidates, key=lambda item: len(item['left_open_samples']) + len(item['right_open_samples']))
        return profile

    def _profile_thresholds(self, pose_bin: str) -> dict:
        profile = self._best_profile(pose_bin)
        left_open = profile['left_open']
        right_open = profile['right_open']
        if left_open is None:
            left_open = max(EAR_ABSOLUTE_FALLBACK / 0.62, 0.28)
        if right_open is None:
            right_open = max(EAR_ABSOLUTE_FALLBACK / 0.62, 0.28)
        left_closed = profile['left_closed']
        right_closed = profile['right_closed']
        if left_closed is None:
            left_closed = left_open * CLOSED_BASELINE_FALLBACK_RATIO
        if right_closed is None:
            right_closed = right_open * CLOSED_BASELINE_FALLBACK_RATIO
        left_closed = min(left_closed, left_open - 0.02)
        right_closed = min(right_closed, right_open - 0.02)
        return {'left_open': float(left_open), 'right_open': float(right_open), 'left_closed': float(max(EAR_VALID_MIN, left_closed)), 'right_closed': float(max(EAR_VALID_MIN, right_closed))}

    @staticmethod
    def _closure_degree(value: float, open_value: float, closed_value: float) -> float:
        denominator = max(open_value - closed_value, 1e-06)
        return float(np.clip((open_value - value) / denominator, 0.0, 1.0))

    @staticmethod
    def _fuse_eye_degree(geometry_degree: float, prediction: Optional[EyePrediction]) -> tuple[float, bool]:
        """Use a confident eye-model result as primary and EAR as fail-safe."""
        if prediction is None or prediction.confidence < EYE_AI_MIN_CONFIDENCE:
            return float(geometry_degree), False
        if (
            prediction.occluded_probability >= EYE_AI_OCCLUDED_REJECT_MIN
            or prediction.uncertain_probability >= EYE_AI_UNCERTAIN_REJECT_MIN
        ):
            return float(geometry_degree), False
        valid_mass = max(
            prediction.open_probability + prediction.partial_probability + prediction.closed_probability,
            1e-6,
        )
        ai_degree = (
            prediction.closed_probability + 0.5 * prediction.partial_probability
        ) / valid_mass
        # Confident endpoints are decisive. Ambiguous/low-confidence output was
        # already rejected above and therefore cannot corrupt the EAR fallback.
        if prediction.closed_probability >= EYE_AI_CLOSED_CONFIRM_MIN:
            ai_degree = 1.0
        elif prediction.open_probability >= EYE_AI_OPEN_CONFIRM_MIN:
            ai_degree = 0.0
        blend = float(np.clip(EYE_AI_BLEND, 0.50, 0.95))
        return float(np.clip((1.0 - blend) * geometry_degree + blend * ai_degree, 0.0, 1.0)), True

    def _update_calibration(self, dt: float, pose_bin: str, left_ear: float, right_ear: float, mar: float, quality_score: float, left_degree: float, right_degree: float) -> None:
        self.calibration_valid_sec += dt
        profile = self.pose_profiles[pose_bin]
        profile['valid_sec'] += dt
        accept_left = profile['left_open'] is None or left_degree <= OPEN_SAMPLE_CLOSURE_DEGREE_MAX
        accept_right = profile['right_open'] is None or right_degree <= OPEN_SAMPLE_CLOSURE_DEGREE_MAX
        if accept_left:
            profile['left_open_samples'].append(left_ear)
        if accept_right:
            profile['right_open_samples'].append(right_ear)
        if not self.yawn_candidate_active and mar <= max(MAR_BASELINE_MIN, 0.08):
            self.mouth_samples.append(mar)
        self._recompute_profile(pose_bin)
        if self.mouth_samples:
            self.mouth_baseline = self._clamp(float(np.percentile(self.mouth_samples, 25.0)), MAR_BASELINE_MIN, MAR_BASELINE_MAX)
        total_open_samples = min(sum((len(item['left_open_samples']) for item in self.pose_profiles.values())), sum((len(item['right_open_samples']) for item in self.pose_profiles.values())))
        open_ready = self.calibration_valid_sec >= AUTO_CALIBRATION_MIN_VALID_SEC and total_open_samples >= AUTO_CALIBRATION_MIN_OPEN_SAMPLES
        if not open_ready:
            self.calibration_state = 'LEARNING_OPEN_BASELINE'
        elif self.blink_count < AUTO_CALIBRATION_MIN_BLINKS:
            self.calibration_state = 'WAITING_FOR_NATURAL_BLINKS'
        else:
            ready_bins = sum((1 for item in self.pose_profiles.values() if item['left_open'] is not None and item['right_open'] is not None))
            self.calibration_state = 'READY_ADAPTIVE' if ready_bins >= 3 else 'LEARNING_POSE_PROFILES'
        self.calibration_complete = open_ready

    def _calibration_progress(self) -> float:
        sample_count = min(sum((len(item['left_open_samples']) for item in self.pose_profiles.values())), sum((len(item['right_open_samples']) for item in self.pose_profiles.values())))
        time_progress = min(1.0, self.calibration_valid_sec / max(AUTO_CALIBRATION_MIN_VALID_SEC, 1e-06))
        sample_progress = min(1.0, sample_count / max(AUTO_CALIBRATION_MIN_OPEN_SAMPLES, 1))
        return float(min(time_progress, sample_progress))

    def _append_observation_interval(self, now: float) -> None:
        if self.last_update_time is None or not self.previous_observation_valid:
            return
        elapsed = now - self.last_update_time
        if elapsed <= 0.0 or elapsed > PERCLOS_MAX_SAMPLE_GAP_SEC:
            return
        event_id = self.current_bilateral_event_id if self.both_closed else None
        self.perclos_intervals.append((self.last_update_time, now, bool(self.both_closed), event_id))

    def _trim_windows(self, now: float) -> None:
        perclos_cutoff = now - PERCLOS_WINDOW_SEC
        while self.perclos_intervals and self.perclos_intervals[0][1] <= perclos_cutoff:
            self.perclos_intervals.popleft()
        while self.prolonged_closure_times and now - self.prolonged_closure_times[0] > PROLONGED_CLOSURE_RECENT_WINDOW_SEC:
            self.prolonged_closure_times.popleft()
        while self.yawn_times and now - self.yawn_times[0] > YAWN_RECENT_WINDOW_SEC:
            self.yawn_times.popleft()
        while self.blink_durations and now - self.blink_durations[0][0] > BLINK_DURATION_WINDOW_SEC:
            self.blink_durations.popleft()
        while self.speech_transition_times and now - self.speech_transition_times[0] > SPEECH_TRANSITION_WINDOW_SEC:
            self.speech_transition_times.popleft()
        referenced_ids = {event_id for _, _, closed, event_id in self.perclos_intervals if closed and event_id is not None}
        for event_id in list(self.closed_event_durations):
            if event_id not in referenced_ids and event_id != self.current_bilateral_event_id:
                del self.closed_event_durations[event_id]

    def _perclos(self, now: float) -> tuple[float, float, float]:
        cutoff = now - PERCLOS_WINDOW_SEC
        observed = 0.0
        closed = 0.0
        for start, end, is_closed, event_id in self.perclos_intervals:
            overlap_start = max(start, cutoff)
            overlap_end = min(end, now)
            duration = max(0.0, overlap_end - overlap_start)
            observed += duration
            if not is_closed or event_id is None:
                continue
            if event_id == self.current_bilateral_event_id and self.current_bilateral_start:
                event_duration = now - self.current_bilateral_start
            else:
                event_duration = self.closed_event_durations.get(event_id, 0.0)
            if event_duration >= BLINK_MAX_DURATION_SEC:
                closed += duration
        value = closed / observed if observed > 0.0 else 0.0
        return (float(value), float(observed), float(closed))

    @staticmethod
    def _hysteresis(degree: float, previously_closed: bool) -> bool:
        if previously_closed:
            return bool(degree > EYE_OPEN_DEGREE)
        return bool(degree >= EYE_CLOSED_DEGREE)

    def _update_eye_events(self, now: float, both_closed: bool, eye_mode: str, pose_bin: str, left_ear: float, right_ear: float) -> tuple[float, float]:
        if both_closed and (not self.both_closed):
            self.current_bilateral_start = now
            self.current_bilateral_event_id = self.next_event_id
            self.next_event_id += 1
            self.current_event_pose_bin = pose_bin
            self.current_event_min_left = left_ear
            self.current_event_min_right = right_ear
        if both_closed and self.current_bilateral_start is not None:
            self.current_event_min_left = min(self.current_event_min_left, left_ear)
            self.current_event_min_right = min(self.current_event_min_right, right_ear)
        current_duration = now - self.current_bilateral_start if both_closed and self.current_bilateral_start is not None else 0.0
        if not both_closed and self.both_closed:
            duration = now - self.current_bilateral_start if self.current_bilateral_start is not None else 0.0
            event_id = self.current_bilateral_event_id
            if event_id is not None:
                self.closed_event_durations[event_id] = duration
            if duration >= PROLONGED_CLOSURE_MIN_SEC:
                self.prolonged_closure_count += 1
                self.prolonged_closure_times.append(now)
                if duration >= VISION_MICROSLEEP_WARNING_SEC:
                    self.vision_microsleep_warning_count += 1
            self.current_bilateral_start = None
            self.current_bilateral_event_id = None
            self.current_event_min_left = float('inf')
            self.current_event_min_right = float('inf')
        if both_closed:
            self.single_eye_start = None
            self.single_eye_side = None
        if not both_closed and self.both_closed:
            self.wink_suppress_until = now + BLINK_BILATERAL_SYNC_SEC
        single_eye = eye_mode in {'LEFT_ONLY', 'RIGHT_ONLY'}
        if single_eye and (not both_closed):
            if now < self.wink_suppress_until:
                self.single_eye_start = None
                self.single_eye_side = None
            elif self.single_eye_start is None or self.single_eye_side != eye_mode:
                self.single_eye_start = now
                self.single_eye_side = eye_mode
        elif self.single_eye_start is not None:
            duration = now - self.single_eye_start
            if duration >= max(WINK_MIN_DURATION_SEC, BLINK_BILATERAL_SYNC_SEC) and duration <= WINK_MAX_DURATION_SEC:
                self.wink_count += 1
            self.single_eye_start = None
            self.single_eye_side = None
        single_eye_duration = now - self.single_eye_start if self.single_eye_start is not None else 0.0
        self.both_closed = both_closed
        return (float(current_duration), float(single_eye_duration))

    def _mouth_thresholds(self) -> dict:
        baseline = self.mouth_baseline
        if baseline is None:
            baseline = 0.04
        baseline = self._clamp(baseline, MAR_BASELINE_MIN, MAR_BASELINE_MAX)
        center_baseline = self.center_mouth_baseline
        if center_baseline is None:
            center_baseline = max(CENTER_MAR_BASELINE_MIN, baseline * 0.70)
        center_baseline = max(
            float(center_baseline),
            CENTER_MAR_EFFECTIVE_ABS_FLOOR,
            baseline * CENTER_MAR_EFFECTIVE_RATIO_FLOOR,
        )
        center_baseline = self._clamp(center_baseline, CENTER_MAR_BASELINE_MIN, CENTER_MAR_BASELINE_MAX)
        return {
            'baseline': baseline,
            'center_baseline': center_baseline,
            'speech_open': max(SPEECH_MOUTH_OPEN_ABS_MIN, baseline * SPEECH_MOUTH_OPEN_RATIO),
            'speech_close': max(MAR_BASELINE_MIN, baseline * SPEECH_MOUTH_CLOSE_RATIO),
        }

    def _update_ai_mouth(self, prediction: Optional[MouthPrediction]) -> dict[str, float | bool | str]:
        if prediction is None:
            self.ai_mouth_model_present = False
            self.ai_mouth_usable = False
            self.ai_mouth_class = 'NO_MODEL'
            self.ai_mouth_confidence = 0.0
            self.ai_yawn_probability = 0.0
            self.ai_talking_probability = 0.0
            self.ai_occluded_probability = 0.0
            self.ai_uncertain_probability = 0.0
            return {
                'present': False,
                'usable': False,
                'class_name': 'NO_MODEL',
                'confidence': 0.0,
                'yawn': 0.0,
                'talk': 0.0,
                'occluded': 0.0,
                'uncertain': 0.0,
            }
        values = {
            'confidence': self._clamp(float(prediction.confidence), 0.0, 1.0),
            'yawn': self._clamp(float(prediction.yawning_probability), 0.0, 1.0),
            'talk': self._clamp(float(prediction.talking_probability), 0.0, 1.0),
            'occluded': self._clamp(float(prediction.occluded_probability), 0.0, 1.0),
            'uncertain': self._clamp(float(prediction.uncertain_probability), 0.0, 1.0),
        }
        alpha = 0.35
        self.ai_yawn_probability = self._ema(self.ai_yawn_probability, values['yawn'], alpha)
        self.ai_talking_probability = self._ema(self.ai_talking_probability, values['talk'], alpha)
        self.ai_occluded_probability = self._ema(self.ai_occluded_probability, values['occluded'], alpha)
        self.ai_uncertain_probability = self._ema(self.ai_uncertain_probability, values['uncertain'], alpha)
        self.ai_mouth_confidence = self._ema(self.ai_mouth_confidence, values['confidence'], alpha)
        self.ai_mouth_model_present = True
        self.ai_mouth_usable = bool(self.ai_mouth_confidence >= MOUTH_AI_MIN_CONFIDENCE)
        self.ai_mouth_class = str(prediction.class_name)
        return {
            'present': True,
            'usable': self.ai_mouth_usable,
            'class_name': self.ai_mouth_class,
            'confidence': self.ai_mouth_confidence,
            'yawn': self.ai_yawn_probability,
            'talk': self.ai_talking_probability,
            'occluded': self.ai_occluded_probability,
            'uncertain': self.ai_uncertain_probability,
        }

    def _smoothed_mouth_signals(self, mar: float, mar_center: Optional[float]) -> tuple[float, float]:
        center = mar if mar_center is None else float(mar_center)
        self.mar_history.append(float(mar))
        self.center_mar_history.append(center)
        return (float(np.median(self.mar_history)), float(np.median(self.center_mar_history)))

    def _update_speech(self, now: float, mar: float, thresholds: dict) -> tuple[bool, float]:
        previous = self.speech_mouth_open
        if self.speech_mouth_open:
            self.speech_mouth_open = mar >= thresholds['speech_close']
        else:
            self.speech_mouth_open = mar >= thresholds['speech_open']
        if previous != self.speech_mouth_open:
            self.speech_transition_times.append(now)
            self.speech_transition_total += 1
        cutoff = now - SPEECH_TRANSITION_WINDOW_SEC
        while self.speech_transition_times and self.speech_transition_times[0] < cutoff:
            self.speech_transition_times.popleft()
        recent_cutoff = now - SPEECH_RECENT_WINDOW_SEC
        self.last_speech_recent_transitions = sum(
            1 for timestamp in self.speech_transition_times if timestamp >= recent_cutoff
        )
        normalized = mar / max(thresholds['baseline'], MAR_BASELINE_MIN)
        talking = len(self.speech_transition_times) >= SPEECH_MIN_TRANSITIONS
        return (bool(talking), float(normalized))

    def _update_center_mouth_baseline(self, *, mar: float, mar_center: float, talking: bool, thresholds: dict, quality_score: float) -> None:
        if self.yawn_candidate_active or talking or quality_score < ONLINE_ADAPTATION_MIN_QUALITY or (mar > thresholds['speech_close']) or (mar_center > max(0.08, thresholds['center_baseline'] * 1.8)):
            return
        self.center_mouth_samples.append(float(mar_center))
        if len(self.center_mouth_samples) < CENTER_MAR_BASELINE_MIN_SAMPLES:
            return
        candidate = float(np.percentile(self.center_mouth_samples, 25.0))
        candidate = self._clamp(candidate, CENTER_MAR_BASELINE_MIN, CENTER_MAR_BASELINE_MAX)
        self.center_mouth_baseline = self._ema(self.center_mouth_baseline, candidate, ONLINE_MOUTH_BASELINE_ALPHA)

    @staticmethod
    def _top_mean(values: np.ndarray, fraction: float=0.4) -> float:
        if values.size == 0:
            return 0.0
        count = max(1, int(math.ceil(values.size * fraction)))
        return float(np.sort(values)[-count:].mean())

    @staticmethod
    def _peak_hold_seconds(samples: list[tuple[float, ...]]) -> float:
        total = 0.0
        for previous, current in zip(samples, samples[1:]):
            dt = float(current[0] - previous[0])
            if 0.0 < dt <= 0.25 and previous[5] > 0.5:
                total += dt
        return float(total)

    @staticmethod
    def _direction_changes(values: np.ndarray, deadband: float = 0.08) -> int:
        if values.size < 4:
            return 0
        padded = np.pad(values.astype(np.float64), (1, 1), mode='edge')
        smoothed = np.asarray(
            [np.median(padded[index:index + 3]) for index in range(values.size)],
            dtype=np.float64,
        )
        differences = np.diff(smoothed)
        signs = np.zeros_like(differences, dtype=np.int8)
        signs[differences > deadband] = 1
        signs[differences < -deadband] = -1
        signs = signs[signs != 0]
        if signs.size < 2:
            return 0
        return int(np.sum(signs[1:] != signs[:-1]))

    @staticmethod
    def _ratio_agreement(robust_ratio: float, center_ratio: float) -> float:
        largest = max(float(robust_ratio), float(center_ratio), 1e-06)
        return float(min(float(robust_ratio), float(center_ratio)) / largest)

    def _finish_yawn(self, now: float, *, timed_out: bool=False) -> bool:
        if not self.yawn_candidate_active:
            return False
        duration = 0.0 if self.yawn_candidate_start is None else now - self.yawn_candidate_start
        samples = self.yawn_candidate_samples
        ratios = np.asarray([sample[1] for sample in samples], dtype=np.float32)
        robust_ratios = np.asarray([sample[2] for sample in samples], dtype=np.float32)
        center_ratios = np.asarray([sample[3] for sample in samples], dtype=np.float32)
        open_flags = np.asarray([sample[4] for sample in samples], dtype=np.float32)
        strong_flags = np.asarray([sample[5] for sample in samples], dtype=np.float32)
        talking_flags = np.asarray([sample[6] for sample in samples], dtype=np.float32)
        ai_usable_flags = np.asarray([sample[7] for sample in samples], dtype=np.float32)
        ai_yawn_values = np.asarray([sample[8] for sample in samples], dtype=np.float32)
        ai_talk_values = np.asarray([sample[9] for sample in samples], dtype=np.float32)
        ai_occluded_values = np.asarray([sample[10] for sample in samples], dtype=np.float32)
        ai_uncertain_values = np.asarray([sample[11] for sample in samples], dtype=np.float32)
        ai_confidence_values = np.asarray([sample[12] for sample in samples], dtype=np.float32)

        peak_ratio = float(ratios.max()) if ratios.size else 0.0
        top_mean = self._top_mean(ratios)
        open_fraction = float(open_flags.mean()) if open_flags.size else 0.0
        high_fraction = float(strong_flags.mean()) if strong_flags.size else 0.0
        talk_fraction = float(talking_flags.mean()) if talking_flags.size else 0.0
        peak_hold = self._peak_hold_seconds(samples)
        transitions = self.speech_transition_total - self.yawn_candidate_transition_start_total
        agreements = np.asarray(
            [self._ratio_agreement(r, c) for r, c in zip(robust_ratios, center_ratios)],
            dtype=np.float32,
        )
        agreement_fraction = float(np.mean(agreements >= YAWN_MIN_CHANNEL_AGREEMENT)) if agreements.size else 0.0
        plateau_level = max(YAWN_STRONG_RATIO, peak_ratio * 0.82)
        plateau_fraction = float(np.mean(ratios >= plateau_level)) if ratios.size else 0.0
        direction_changes = self._direction_changes(ratios)

        ai_coverage = float(ai_usable_flags.mean()) if ai_usable_flags.size else 0.0
        ai_mask = ai_usable_flags >= 0.5
        if np.any(ai_mask):
            ai_yawn_mean = float(ai_yawn_values[ai_mask].mean())
            ai_yawn_peak = float(ai_yawn_values[ai_mask].max())
            ai_talk_mean = float(ai_talk_values[ai_mask].mean())
            ai_occluded_mean = float(ai_occluded_values[ai_mask].mean())
            ai_uncertain_mean = float(ai_uncertain_values[ai_mask].mean())
            ai_confidence_mean = float(ai_confidence_values[ai_mask].mean())
        else:
            ai_yawn_mean = 0.0
            ai_yawn_peak = 0.0
            ai_talk_mean = 0.0
            ai_occluded_mean = 0.0
            ai_uncertain_mean = 0.0
            ai_confidence_mean = 0.0
        ai_event_usable = bool(ai_coverage >= MOUTH_AI_MIN_EVENT_COVERAGE)
        ai_primary_event = bool(
            ai_event_usable
            and ai_yawn_mean >= MOUTH_AI_YAWN_CONFIRM_MIN
            and ai_yawn_peak >= MOUTH_AI_YAWN_PEAK_MIN
            and ai_talk_mean < MOUTH_AI_TALK_REJECT_MIN
            and ai_occluded_mean < MOUTH_AI_OCCLUDED_REJECT_MIN
            and ai_uncertain_mean < MOUTH_AI_UNCERTAIN_REJECT_MIN
            and peak_ratio >= MOUTH_AI_MIN_OPEN_RATIO
        )

        speech_dominant = bool(
            talk_fraction > YAWN_MAX_TALK_FRACTION
            or transitions > YAWN_MAX_TRANSITIONS_DURING_EVENT
            or (ai_event_usable and ai_talk_mean >= MOUTH_AI_TALK_REJECT_MIN)
        )
        strong_geometry = bool(
            peak_ratio >= MOUTH_AI_GEOMETRY_OVERRIDE_RATIO
            and duration >= YAWN_MIN_DURATION_WHILE_TALKING_SEC
            and peak_hold >= YAWN_MIN_PEAK_HOLD_SEC + 0.20
            and agreement_fraction >= 0.80
            and plateau_fraction >= YAWN_MIN_PLATEAU_FRACTION
            and direction_changes <= YAWN_MAX_DIRECTION_CHANGES
        )
        speech_override = bool(
            peak_ratio >= YAWN_SPEECH_OVERRIDE_RATIO
            and duration >= YAWN_MIN_DURATION_WHILE_TALKING_SEC
            and peak_hold >= YAWN_MIN_PEAK_HOLD_SEC + 0.20
            and agreement_fraction >= 0.80
            and direction_changes <= YAWN_MAX_DIRECTION_CHANGES
            and (
                not ai_event_usable
                or ai_yawn_peak >= MOUTH_AI_YAWN_PEAK_MIN
                or strong_geometry
            )
        )
        minimum_duration = YAWN_MIN_DURATION_WHILE_TALKING_SEC if speech_dominant else YAWN_MIN_DURATION_SEC
        minimum_peak = YAWN_SPEECH_OVERRIDE_RATIO if speech_dominant else YAWN_STRONG_RATIO
        minimum_hold = YAWN_MIN_PEAK_HOLD_SEC + 0.20 if speech_dominant else YAWN_MIN_PEAK_HOLD_SEC
        reasons: list[str] = []
        if timed_out:
            reasons.append('TIMEOUT')
        if not minimum_duration <= duration <= YAWN_MAX_DURATION_SEC:
            reasons.append('DURATION')
        if not ai_primary_event:
            if peak_ratio < minimum_peak:
                reasons.append('PEAK')
            if top_mean < YAWN_MIN_TOP_MEAN_RATIO:
                reasons.append('TOP_MEAN')
            if open_fraction < 0.65:
                reasons.append('OPEN_FRACTION')
            if high_fraction < YAWN_MIN_HIGH_FRACTION:
                reasons.append('HIGH_FRACTION')
            if peak_hold < minimum_hold:
                reasons.append('PEAK_HOLD')
            if agreement_fraction < 0.70:
                reasons.append('CHANNEL_DISAGREEMENT')
            if plateau_fraction < YAWN_MIN_PLATEAU_FRACTION:
                reasons.append('NO_PLATEAU')
            if direction_changes > YAWN_MAX_DIRECTION_CHANGES:
                reasons.append('OSCILLATING_MOUTH')
            if transitions > YAWN_MAX_TRANSITIONS_DURING_EVENT and not speech_override:
                reasons.append('TOO_MANY_TRANSITIONS')
            if talk_fraction > YAWN_MAX_TALK_FRACTION and not speech_override:
                reasons.append('SPEECH_DOMINANT')

        if ai_event_usable and not strong_geometry:
            if ai_occluded_mean >= MOUTH_AI_OCCLUDED_REJECT_MIN:
                reasons.append('AI_OCCLUDED')
            if ai_uncertain_mean >= MOUTH_AI_UNCERTAIN_REJECT_MIN and ai_yawn_peak < 0.90:
                reasons.append('AI_UNCERTAIN')
            if ai_talk_mean >= MOUTH_AI_TALK_REJECT_MIN and ai_yawn_peak < 0.90:
                reasons.append('AI_TALKING')
            if ai_yawn_mean < MOUTH_AI_YAWN_CONFIRM_MIN and ai_yawn_peak < MOUTH_AI_YAWN_PEAK_MIN:
                reasons.append('AI_YAWN_LOW')
        if now - self.last_yawn_time < YAWN_COOLDOWN_SEC:
            reasons.append('COOLDOWN')
        reasons = list(dict.fromkeys(reasons))
        valid = not reasons

        duration_score = float(np.clip((duration - YAWN_MIN_DURATION_SEC) / 2.0, 0.0, 1.0))
        peak_score = float(np.clip((peak_ratio - YAWN_STRONG_RATIO) / 1.5, 0.0, 1.0))
        hold_score = float(np.clip(peak_hold / max(YAWN_MIN_PEAK_HOLD_SEC * 2.0, 1e-06), 0.0, 1.0))
        geometry_confidence = (
            0.22 * duration_score
            + 0.24 * peak_score
            + 0.20 * hold_score
            + 0.18 * agreement_fraction
            + 0.16 * min(1.0, plateau_fraction / max(YAWN_MIN_PLATEAU_FRACTION, 1e-06))
        )
        geometry_confidence *= max(0.0, 1.0 - 0.55 * talk_fraction)
        if ai_event_usable:
            ai_score = float(np.clip(
                0.65 * ai_yawn_mean
                + 0.35 * ai_yawn_peak
                - 0.35 * ai_talk_mean
                - 0.20 * ai_uncertain_mean
                - 0.20 * ai_occluded_mean,
                0.0,
                1.0,
            ))
            confidence = 0.25 * geometry_confidence + 0.75 * ai_score
        else:
            confidence = geometry_confidence

        self.last_yawn_peak_ratio = peak_ratio
        self.last_yawn_top_mean_ratio = top_mean
        self.last_yawn_peak_hold_sec = peak_hold
        self.last_yawn_talk_fraction = talk_fraction
        self.last_yawn_channel_agreement = agreement_fraction
        self.last_yawn_plateau_fraction = plateau_fraction
        self.last_yawn_direction_changes = direction_changes
        self.last_yawn_confidence = float(np.clip(confidence, 0.0, 1.0))
        self.last_yawn_ai_coverage = ai_coverage
        self.last_yawn_ai_yawn_mean = ai_yawn_mean
        self.last_yawn_ai_yawn_peak = ai_yawn_peak
        self.last_yawn_ai_talk_mean = ai_talk_mean
        self.last_yawn_ai_confidence = ai_confidence_mean
        self.last_yawn_decision_source = 'AI_PRIMARY' if ai_primary_event else 'GEOMETRY_FAILSAFE'
        if valid:
            self.yawn_count += 1
            self.yawn_times.append(now)
            self.last_yawn_time = now
            self.last_mouth_event = 'YAWN'
            self.last_yawn_reject_reason = 'NONE'
            self.mouth_state = 'YAWN_CONFIRMED'
            self.mouth_event_display_until = now + YAWN_DISPLAY_HOLD_SEC
        else:
            self.last_mouth_event = 'SPEECH_OR_OTHER'
            self.last_yawn_reject_reason = '|'.join(reasons) or 'UNKNOWN'
            self.mouth_state = 'TALKING' if speech_dominant else 'NORMAL'
        self.yawn_candidate_active = False
        self.yawn_candidate_start = None
        self.yawn_candidate_samples = []
        self.yawn_below_close_since = None
        self.yawn_open_since = None
        self.yawn_rearm_ready = False
        self.yawn_rearm_close_since = None
        return valid

    def _update_yawn(
        self,
        now: float,
        mar: float,
        mar_center: float,
        talking: bool,
        thresholds: dict,
        mouth_prediction: Optional[MouthPrediction],
    ) -> tuple[float, float]:
        ai = self._update_ai_mouth(mouth_prediction)
        robust_ratio = mar / max(thresholds['baseline'], MAR_BASELINE_MIN)
        center_ratio = mar_center / max(thresholds['center_baseline'], CENTER_MAR_EFFECTIVE_ABS_FLOOR)
        fused_ratio = math.sqrt(max(0.0, float(robust_ratio)) * max(0.0, float(center_ratio)))
        channel_agreement = self._ratio_agreement(robust_ratio, center_ratio)

        mar_open_threshold = max(YAWN_OPEN_ABS_MIN, thresholds['baseline'] + YAWN_MAR_DELTA_MIN)
        center_open_threshold = max(
            YAWN_CENTER_OPEN_ABS_MIN,
            thresholds['center_baseline'] + YAWN_CENTER_DELTA_MIN,
        )
        absolute_open = bool(
            mar >= mar_open_threshold
            and mar_center >= center_open_threshold
        )
        ratio_agreement = bool(
            robust_ratio >= YAWN_OPEN_RATIO
            and center_ratio >= YAWN_SECONDARY_RATIO_MIN
            and channel_agreement >= YAWN_MIN_CHANNEL_AGREEMENT
        )
        above_open = bool(absolute_open and ratio_agreement)
        above_strong = bool(
            fused_ratio >= YAWN_STRONG_RATIO
            and robust_ratio >= YAWN_OPEN_RATIO
            and center_ratio >= YAWN_SECONDARY_RATIO_MIN
            and channel_agreement >= YAWN_MIN_CHANNEL_AGREEMENT
        )
        neutral_mar = max(YAWN_END_ABS_MAX, thresholds['baseline'] * 1.35)
        neutral_center = max(YAWN_END_ABS_MAX, thresholds['center_baseline'] * 1.50)
        below_end = bool(
            (
                robust_ratio <= YAWN_END_RATIO
                and center_ratio <= YAWN_END_RATIO * 1.15
            )
            or (
                mar <= neutral_mar
                and mar_center <= neutral_center
            )
        )

        ai_rejects_start = bool(
            ai['usable']
            and (
                float(ai['occluded']) >= MOUTH_AI_OCCLUDED_REJECT_MIN
                or float(ai['uncertain']) >= MOUTH_AI_UNCERTAIN_REJECT_MIN
                or (
                    float(ai['talk']) >= MOUTH_AI_TALK_REJECT_MIN
                    and float(ai['yawn']) < MOUTH_AI_YAWN_PEAK_MIN
                )
            )
        )
        ai_supports_candidate = bool(
            not ai['usable']
            or float(ai['yawn']) >= MOUTH_AI_YAWN_CANDIDATE_MIN
            or fused_ratio >= MOUTH_AI_GEOMETRY_OVERRIDE_RATIO
        )
        ai_primary_open = bool(
            ai['usable']
            and not ai_rejects_start
            and float(ai['yawn']) >= MOUTH_AI_YAWN_CANDIDATE_MIN
            and max(robust_ratio, center_ratio) >= MOUTH_AI_MIN_OPEN_RATIO
        )
        speech_blocked = bool(
            (
                talking
                or self.last_speech_recent_transitions >= SPEECH_RECENT_TRANSITIONS_BLOCK
            )
            and fused_ratio < YAWN_SPEECH_OVERRIDE_RATIO
        ) or ai_rejects_start

        if not self.yawn_candidate_active and not self.yawn_rearm_ready:
            if below_end:
                if self.yawn_rearm_close_since is None:
                    self.yawn_rearm_close_since = now
                elif now - self.yawn_rearm_close_since >= YAWN_REARM_CLOSE_HOLD_SEC:
                    self.yawn_rearm_ready = True
                    self.yawn_rearm_close_since = None
            else:
                self.yawn_rearm_close_since = None

        if not self.yawn_candidate_active and self.yawn_rearm_ready:
            start_signal = ai_primary_open or (above_open and ai_supports_candidate)
            if start_signal and not speech_blocked:
                if self.yawn_open_since is None:
                    self.yawn_open_since = now
                elif now - self.yawn_open_since >= YAWN_START_HOLD_SEC:
                    self.yawn_candidate_active = True
                    self.yawn_candidate_start = self.yawn_open_since
                    self.yawn_candidate_samples = []
                    self.yawn_below_close_since = None
                    self.yawn_candidate_transition_start_total = self.speech_transition_total
                    self.last_mouth_event = 'YAWN_CANDIDATE'
                    self.last_yawn_reject_reason = 'NONE'
                    self.mouth_state = 'YAWN_CANDIDATE'
            else:
                self.yawn_open_since = None

        if self.yawn_candidate_active:
            self.mouth_state = 'YAWN_CANDIDATE'
            self.yawn_candidate_samples.append(
                (
                    now,
                    fused_ratio,
                    robust_ratio,
                    center_ratio,
                    1.0 if (above_open or ai_primary_open) else 0.0,
                    1.0 if (above_strong or (ai['usable'] and float(ai['yawn']) >= MOUTH_AI_YAWN_PEAK_MIN)) else 0.0,
                    1.0 if talking else 0.0,
                    1.0 if ai['usable'] else 0.0,
                    float(ai['yawn']),
                    float(ai['talk']),
                    float(ai['occluded']),
                    float(ai['uncertain']),
                    float(ai['confidence']),
                )
            )
            duration = 0.0 if self.yawn_candidate_start is None else now - self.yawn_candidate_start
            ai_holds_event = bool(
                ai['usable']
                and float(ai['yawn']) >= MOUTH_AI_YAWN_EXIT_MIN
                and not ai_rejects_start
            )
            if duration > YAWN_MAX_DURATION_SEC:
                self._finish_yawn(now, timed_out=True)
            elif not below_end or ai_holds_event:
                self.yawn_below_close_since = None
            elif self.yawn_below_close_since is None:
                self.yawn_below_close_since = now
            elif now - self.yawn_below_close_since >= YAWN_CLOSE_GRACE_SEC:
                self._finish_yawn(now)
        elif now >= self.mouth_event_display_until:
            ai_talking = bool(ai['usable'] and float(ai['talk']) >= MOUTH_AI_TALK_REJECT_MIN)
            if talking or speech_blocked or ai_talking:
                self.mouth_state = 'TALKING'
            elif above_open:
                self.mouth_state = 'OPEN'
            else:
                self.mouth_state = 'NORMAL'

        duration = now - self.yawn_candidate_start if self.yawn_candidate_active and self.yawn_candidate_start is not None else 0.0
        return (float(duration), float(fused_ratio))

    def _personal_perclos_thresholds(self) -> tuple[float, float, float]:
        baseline = float(median(self.baseline_perclos_samples)) if self.baseline_perclos_samples else 0.0
        warning = max(PERCLOS_WARNING_MIN, baseline + PERCLOS_BASELINE_WARNING_DELTA)
        high = max(PERCLOS_HIGH_MIN, baseline + PERCLOS_BASELINE_HIGH_DELTA)
        critical = max(PERCLOS_CRITICAL_MIN, baseline + PERCLOS_BASELINE_CRITICAL_DELTA)
        return (warning, high, critical)

    def _calculate_raw_trend(self, perclos: float, perclos_ready: bool) -> tuple[float, dict]:
        warning, high, critical = self._personal_perclos_thresholds()
        perclos_risk = self._linear_risk(perclos, warning, critical) if perclos_ready else 0.0
        closure_risk = min(len(self.prolonged_closure_times) / 4.0, 1.0)
        yawn_risk = min(len(self.yawn_times) / 3.0, 1.0)
        blink_values = [duration for _, duration in self.blink_durations]
        p95_blink = float(np.percentile(blink_values, 95.0)) if blink_values else 0.0
        blink_duration_risk = self._linear_risk(p95_blink, BLINK_DURATION_RISK_START_SEC, BLINK_DURATION_RISK_HIGH_SEC)
        weighted = FATIGUE_WEIGHT_PERCLOS * perclos_risk + FATIGUE_WEIGHT_PROLONGED_CLOSURES * closure_risk + FATIGUE_WEIGHT_YAWNS * yawn_risk + FATIGUE_WEIGHT_BLINK_DURATION * blink_duration_risk
        score = self._clamp(weighted * 100.0, 0.0, 100.0)
        return (score, {'perclos_risk': perclos_risk, 'prolonged_closure_risk': closure_risk, 'yawn_risk': yawn_risk, 'blink_duration_risk': blink_duration_risk, 'blink_duration_p95': p95_blink, 'perclos_warning_threshold': warning, 'perclos_high_threshold': high, 'perclos_critical_threshold': critical})

    def _smooth_trend(self, raw_score: float, dt: float) -> None:
        if dt <= 0.0:
            return
        tau = FATIGUE_TREND_RISE_TAU_SEC if raw_score > self.fatigue_score else FATIGUE_TREND_FALL_TAU_SEC
        alpha = 1.0 - math.exp(-dt / max(tau, 1e-06))
        self.fatigue_score += alpha * (raw_score - self.fatigue_score)
        self.fatigue_score = self._clamp(self.fatigue_score, 0.0, 100.0)

    @staticmethod
    def _immediate_risk(closure_duration: float) -> float:
        if closure_duration < PROLONGED_CLOSURE_MIN_SEC:
            return 0.0
        if closure_duration < IMMEDIATE_CLOSURE_WARNING_SEC:
            return 35.0 * ((closure_duration - PROLONGED_CLOSURE_MIN_SEC) / (IMMEDIATE_CLOSURE_WARNING_SEC - PROLONGED_CLOSURE_MIN_SEC))
        if closure_duration < VISION_MICROSLEEP_WARNING_SEC:
            return 35.0 + 50.0 * ((closure_duration - IMMEDIATE_CLOSURE_WARNING_SEC) / (VISION_MICROSLEEP_WARNING_SEC - IMMEDIATE_CLOSURE_WARNING_SEC))
        return 100.0

    def _state_label(self, valid: bool, closure_duration: float) -> str:
        if not valid:
            return 'TRACKING_UNCERTAIN'
        if closure_duration >= VISION_MICROSLEEP_WARNING_SEC:
            return 'VISION_MICROSLEEP_WARNING'
        if not self.calibration_complete:
            return 'CALIBRATING'
        if self.fatigue_score >= CRITICAL_SCORE_THRESHOLD:
            return 'CRITICAL'
        if self.fatigue_score >= FATIGUE_SCORE_THRESHOLD:
            return 'FATIGUE'
        if self.fatigue_score >= DROWSY_SCORE_THRESHOLD:
            return 'DROWSY'
        return 'ALERT'

    def apply_external_calibration(self, profile_payload: dict, snapshot=None) -> None:
        if not isinstance(profile_payload, dict):
            raise TypeError('profile_payload must be a dictionary')
        pose_payload = profile_payload.get('pose_profiles')
        if not isinstance(pose_payload, dict):
            raise ValueError('profile_payload has no pose_profiles dictionary')

        def finite_or_none(value, name):
            if value is None:
                return None
            value = float(value)
            if not math.isfinite(value):
                raise ValueError(f'{name} must be finite')
            return value
        for pose_name in POSE_BINS:
            source = pose_payload.get(pose_name)
            if not isinstance(source, dict):
                continue
            target = self.pose_profiles[pose_name]
            left_open = finite_or_none(source.get('left_open'), f'{pose_name}.left_open')
            right_open = finite_or_none(source.get('right_open'), f'{pose_name}.right_open')
            left_closed = finite_or_none(source.get('left_closed'), f'{pose_name}.left_closed')
            right_closed = finite_or_none(source.get('right_closed'), f'{pose_name}.right_closed')
            if left_open is not None:
                target['left_open'] = self._clamp(left_open, EAR_VALID_MIN, EAR_VALID_MAX)
            if right_open is not None:
                target['right_open'] = self._clamp(right_open, EAR_VALID_MIN, EAR_VALID_MAX)
            if left_closed is not None:
                target['left_closed'] = self._clamp(left_closed, EAR_VALID_MIN, EAR_VALID_MAX)
            if right_closed is not None:
                target['right_closed'] = self._clamp(right_closed, EAR_VALID_MIN, EAR_VALID_MAX)
            target['valid_sec'] = max(0.0, float(source.get('valid_seconds', 0.0)))
            target['left_open_samples'].clear()
            target['right_open_samples'].clear()
            target['left_closed_samples'].clear()
            target['right_closed_samples'].clear()
            open_count = min(int(source.get('open_sample_count', 0)), AUTO_CALIBRATION_MIN_OPEN_SAMPLES)
            closed_count = min(int(source.get('closed_sample_count', 0)), AUTO_CALIBRATION_MIN_BLINKS)
            if target['left_open'] is not None:
                target['left_open_samples'].extend([target['left_open']] * open_count)
            if target['right_open'] is not None:
                target['right_open_samples'].extend([target['right_open']] * open_count)
            if target['left_closed'] is not None:
                target['left_closed_samples'].extend([target['left_closed']] * closed_count)
            if target['right_closed'] is not None:
                target['right_closed_samples'].extend([target['right_closed']] * closed_count)
        mouth = finite_or_none(profile_payload.get('mouth_baseline'), 'mouth_baseline')
        if mouth is not None:
            self.mouth_baseline = self._clamp(mouth, MAR_BASELINE_MIN, MAR_BASELINE_MAX)
        self.calibration_valid_sec = max(0.0, float(profile_payload.get('valid_observation_seconds', 0.0)))
        if snapshot is not None:
            snapshot_state = getattr(getattr(snapshot, 'state', None), 'value', None)
            if snapshot_state is None:
                snapshot_state = str(getattr(snapshot, 'state', 'BOOTSTRAP'))
            self.calibration_state = snapshot_state
            self.external_calibration_progress = self._clamp(float(getattr(snapshot, 'progress', 0.0)), 0.0, 1.0)
            ready = bool(getattr(snapshot, 'ready', False))
            ready_pose_bins = tuple(getattr(snapshot, 'ready_pose_bins', ()))
        else:
            self.calibration_state = str(profile_payload.get('calibration_state', 'BOOTSTRAP'))
            ready_states = {'READY_OPEN_ONLY', 'LEARNING_POSE_PROFILES', 'READY_ADAPTIVE'}
            ready = self.calibration_state in ready_states
            ready_pose_bins = tuple((pose_name for pose_name, values in pose_payload.items() if isinstance(values, dict) and values.get('left_open') is not None and (values.get('right_open') is not None)))
            self.external_calibration_progress = 1.0 if ready else 0.0
        frontal = self.pose_profiles['FRONTAL']
        frontal_ready = bool(frontal['left_open'] is not None and frontal['right_open'] is not None)
        self.calibration_complete = bool(ready and frontal_ready)
        self.external_calibration_stable = bool(self.calibration_complete and 'FRONTAL' in ready_pose_bins)
        self.external_calibration_active = True

    def disable_external_calibration(self) -> None:
        self.external_calibration_active = False
        self.external_calibration_progress = 0.0
        self.external_calibration_stable = False

    def _invalid_observation_result(self, *, now: float, quality_score: float, pose_yaw: float, pose_pitch: float, pose_roll: float, fpga_features, reason: str) -> dict:
        self._update_ai_mouth(None)
        self.blink_completed_this_frame = False
        self.blink_detector.mark_gap(now)
        self.left_closed = False
        self.right_closed = False
        self.both_closed = False
        self.current_bilateral_start = None
        self.current_bilateral_event_id = None
        self.current_event_min_left = float('inf')
        self.current_event_min_right = float('inf')
        self.single_eye_start = None
        self.single_eye_side = None
        self.left_degree_history.clear()
        self.right_degree_history.clear()
        self.previous_observation_valid = False
        self.last_update_time = now
        self.immediate_eye_risk = 0.0
        self.overall_risk_score = self.fatigue_score
        self._trim_windows(now)
        perclos, observed_sec, closed_sec = self._perclos(now)
        info = self._build_info(valid=False, pose_bin='UNKNOWN', pose_yaw=pose_yaw, pose_pitch=pose_pitch, pose_roll=pose_roll, quality_score=quality_score, left_ear=None, right_ear=None, mar=None, thresholds=None, left_degree=None, right_degree=None, eye_mode='UNKNOWN', current_closure_duration=0.0, single_eye_duration=0.0, perclos=perclos, observed_sec=observed_sec, closed_sec=closed_sec, score_components={}, normalized_mar=None, mar_center=None, yawn_fused_ratio=None, talking=False, yawn_candidate_duration=0.0, fpga_features=fpga_features)
        info['observation_reject_reason'] = str(reason)[:240]
        self.last_info = info
        return info

    def update(self, ear: Optional[float], mar: Optional[float], fpga_features=None, left_ear: Optional[float]=None, right_ear: Optional[float]=None, mar_center: Optional[float]=None, timestamp: Optional[float]=None, valid_observation: bool=True, quality_score: float=1.0, pose_yaw: float=0.0, pose_pitch: float=0.0, pose_roll: float=0.0, mouth_prediction: Optional[MouthPrediction]=None, left_eye_prediction: Optional[EyePrediction]=None, right_eye_prediction: Optional[EyePrediction]=None) -> dict:
        now = time.monotonic() if timestamp is None else float(timestamp)
        if self.started_at is None:
            self.started_at = now
        self._append_observation_interval(now)
        dt = 0.0 if self.last_update_time is None else max(0.0, now - self.last_update_time)
        quality_score = self._clamp(float(quality_score), 0.0, 1.0)
        valid = bool(valid_observation)
        if not valid:
            return self._invalid_observation_result(now=now, quality_score=quality_score, pose_yaw=pose_yaw, pose_pitch=pose_pitch, pose_roll=pose_roll, fpga_features=fpga_features, reason='TRACKING_OR_QUALITY_REJECTED')
        if ear is None or mar is None:
            return self._invalid_observation_result(now=now, quality_score=quality_score, pose_yaw=pose_yaw, pose_pitch=pose_pitch, pose_roll=pose_roll, fpga_features=fpga_features, reason='MISSING_EAR_OR_MAR')
        try:
            ear = self._validate(ear, 'EAR', EAR_VALID_MIN, EAR_VALID_MAX)
            mar = self._validate(mar, 'MAR', MAR_VALID_MIN, MAR_VALID_MAX)
            left_ear = ear if left_ear is None else self._validate(left_ear, 'left EAR', EAR_VALID_MIN, EAR_VALID_MAX)
            right_ear = ear if right_ear is None else self._validate(right_ear, 'right EAR', EAR_VALID_MIN, EAR_VALID_MAX)
            mar_center = mar if mar_center is None else self._validate(mar_center, 'center MAR', MAR_VALID_MIN, MAR_VALID_MAX)
        except (TypeError, ValueError, OverflowError) as exc:
            return self._invalid_observation_result(now=now, quality_score=quality_score, pose_yaw=pose_yaw, pose_pitch=pose_pitch, pose_roll=pose_roll, fpga_features=fpga_features, reason=f'METRIC_REJECTED:{exc}')
        pose_bin = self._pose_bin(float(pose_yaw), float(pose_pitch))
        thresholds = self._profile_thresholds(pose_bin)
        raw_left_degree = self._closure_degree(left_ear, thresholds['left_open'], thresholds['left_closed'])
        raw_right_degree = self._closure_degree(right_ear, thresholds['right_open'], thresholds['right_closed'])
        raw_left_degree, left_ai_fused = self._fuse_eye_degree(raw_left_degree, left_eye_prediction)
        raw_right_degree, right_ai_fused = self._fuse_eye_degree(raw_right_degree, right_eye_prediction)
        self.blink_completed_this_frame = False
        blink_event = self.blink_detector.update(
            now=now,
            left_degree=raw_left_degree,
            right_degree=raw_right_degree,
            left_ear=left_ear,
            right_ear=right_ear,
        )
        if blink_event.completed:
            self.blink_completed_this_frame = True
            self.blink_count += 1
            self.last_blink_duration = blink_event.duration_sec
            self.last_blink_peak_degree = min(
                blink_event.peak_left_degree,
                blink_event.peak_right_degree,
            )
            self.blink_durations.append((now, blink_event.duration_sec))
            profile = self.pose_profiles[pose_bin]
            if math.isfinite(blink_event.min_left_ear):
                profile['left_closed_samples'].append(blink_event.min_left_ear)
            if math.isfinite(blink_event.min_right_ear):
                profile['right_closed_samples'].append(blink_event.min_right_ear)
            self._recompute_profile(pose_bin)
        self.left_degree_history.append(raw_left_degree)
        self.right_degree_history.append(raw_right_degree)
        left_degree = float(np.median(self.left_degree_history))
        right_degree = float(np.median(self.right_degree_history))
        self.left_closed = self._hysteresis(left_degree, self.left_closed)
        self.right_closed = self._hysteresis(right_degree, self.right_closed)
        both_closed = self.left_closed and self.right_closed
        if both_closed:
            eye_mode = 'BOTH_CLOSED'
        elif self.left_closed:
            eye_mode = 'LEFT_ONLY'
        elif self.right_closed:
            eye_mode = 'RIGHT_ONLY'
        else:
            eye_mode = 'OPEN'
        current_closure_duration, single_eye_duration = self._update_eye_events(now, both_closed, eye_mode, pose_bin, left_ear, right_ear)
        if not self.external_calibration_active:
            self._update_calibration(dt, pose_bin, left_ear, right_ear, mar, quality_score, left_degree, right_degree)
        mouth_thresholds = self._mouth_thresholds()
        smoothed_mar, smoothed_center_mar = self._smoothed_mouth_signals(mar, mar_center)
        talking, normalized_mar = self._update_speech(now, smoothed_mar, mouth_thresholds)
        self._update_center_mouth_baseline(mar=smoothed_mar, mar_center=smoothed_center_mar, talking=talking, thresholds=mouth_thresholds, quality_score=quality_score)
        mouth_thresholds = self._mouth_thresholds()
        yawn_candidate_duration, yawn_fused_ratio = self._update_yawn(now, smoothed_mar, smoothed_center_mar, talking, mouth_thresholds, mouth_prediction)
        if self.ai_mouth_usable and self.ai_talking_probability >= MOUTH_AI_TALK_REJECT_MIN:
            talking = True
        if not self.external_calibration_active and self.calibration_complete and (eye_mode == 'OPEN') and (quality_score >= ONLINE_ADAPTATION_MIN_QUALITY) and (left_degree <= OPEN_SAMPLE_CLOSURE_DEGREE_MAX) and (right_degree <= OPEN_SAMPLE_CLOSURE_DEGREE_MAX) and (not talking) and (not self.yawn_candidate_active):
            profile = self.pose_profiles[pose_bin]
            profile['left_open'] = self._ema(profile['left_open'], left_ear, ONLINE_EYE_BASELINE_ALPHA)
            profile['right_open'] = self._ema(profile['right_open'], right_ear, ONLINE_EYE_BASELINE_ALPHA)
            if mar <= mouth_thresholds['speech_close']:
                self.mouth_baseline = self._clamp(self._ema(self.mouth_baseline, mar, ONLINE_MOUTH_BASELINE_ALPHA), MAR_BASELINE_MIN, MAR_BASELINE_MAX)
        self._trim_windows(now)
        perclos, observed_sec, closed_sec = self._perclos(now)
        perclos_ready = observed_sec >= PERCLOS_MIN_VALID_OBSERVATION_SEC
        if perclos_ready and self.fatigue_score < DROWSY_SCORE_THRESHOLD and (current_closure_duration < PROLONGED_CLOSURE_MIN_SEC) and (not self.yawn_candidate_active):
            self.baseline_perclos_samples.append(perclos)
        raw_score, score_components = self._calculate_raw_trend(perclos, perclos_ready)
        self.raw_fatigue_score = raw_score
        self._smooth_trend(raw_score, dt)
        self.immediate_eye_risk = self._immediate_risk(current_closure_duration)
        self.overall_risk_score = max(self.fatigue_score, self.immediate_eye_risk)
        self.previous_observation_valid = True
        self.last_update_time = now
        info = self._build_info(valid=True, pose_bin=pose_bin, pose_yaw=pose_yaw, pose_pitch=pose_pitch, pose_roll=pose_roll, quality_score=quality_score, left_ear=left_ear, right_ear=right_ear, mar=mar, thresholds=thresholds, left_degree=left_degree, right_degree=right_degree, eye_mode=eye_mode, current_closure_duration=current_closure_duration, single_eye_duration=single_eye_duration, perclos=perclos, observed_sec=observed_sec, closed_sec=closed_sec, score_components=score_components, normalized_mar=normalized_mar, mar_center=mar_center, yawn_fused_ratio=yawn_fused_ratio, talking=talking, yawn_candidate_duration=yawn_candidate_duration, fpga_features=fpga_features)
        info['ai_eye_fused'] = bool(left_ai_fused and right_ai_fused)
        info['ai_left_eye_class'] = None if left_eye_prediction is None else left_eye_prediction.class_name
        info['ai_right_eye_class'] = None if right_eye_prediction is None else right_eye_prediction.class_name
        if left_ai_fused and right_ai_fused and self.ai_mouth_usable:
            info['fatigue_decision_source'] = 'AI_PRIMARY_EYE_AND_MOUTH'
        elif left_ai_fused and right_ai_fused:
            info['fatigue_decision_source'] = 'AI_PRIMARY_EYES_GEOMETRY_MOUTH'
        elif self.ai_mouth_usable:
            info['fatigue_decision_source'] = 'GEOMETRY_EYES_AI_PRIMARY_MOUTH'
        else:
            info['fatigue_decision_source'] = 'GEOMETRY_FAILSAFE'
        info['fatigue_decision_mode'] = FATIGUE_DECISION_MODE
        self.last_info = info
        return info

    def observe_missing(self, timestamp: Optional[float]=None) -> dict:
        return self.update(ear=None, mar=None, timestamp=timestamp, valid_observation=False, quality_score=0.0)

    def _build_info(self, *, valid: bool, pose_bin: str, pose_yaw: float, pose_pitch: float, pose_roll: float, quality_score: float, left_ear, right_ear, mar, thresholds, left_degree, right_degree, eye_mode: str, current_closure_duration: float, single_eye_duration: float, perclos: float, observed_sec: float, closed_sec: float, score_components: dict, normalized_mar, mar_center, yawn_fused_ratio, talking: bool, yawn_candidate_duration: float, fpga_features) -> dict:
        perclos_ready = observed_sec >= PERCLOS_MIN_VALID_OBSERVATION_SEC
        state = self._state_label(valid, current_closure_duration)
        frontal = self.pose_profiles['FRONTAL']
        frontal_left_mad = self._robust_mad(frontal['left_open_samples'])
        frontal_right_mad = self._robust_mad(frontal['right_open_samples'])
        frontal_left_med = float(np.median(frontal['left_open_samples'])) if frontal['left_open_samples'] else 0.0
        frontal_right_med = float(np.median(frontal['right_open_samples'])) if frontal['right_open_samples'] else 0.0
        relative_mad = max(frontal_left_mad / max(frontal_left_med, 1e-06), frontal_right_mad / max(frontal_right_med, 1e-06))
        calibration_stable = self.external_calibration_stable if self.external_calibration_active else bool(self.calibration_complete and relative_mad <= OPEN_BASELINE_MAX_RELATIVE_MAD)
        calibration_progress = self.external_calibration_progress if self.external_calibration_active else self._calibration_progress()
        return {'tracking_valid': valid, 'quality_score': round(float(quality_score), 3), 'pose_bin': pose_bin, 'pose_yaw': round(float(pose_yaw), 2), 'pose_pitch': round(float(pose_pitch), 2), 'pose_roll': round(float(pose_roll), 2), 'left_ear': None if left_ear is None else round(float(left_ear), 4), 'right_ear': None if right_ear is None else round(float(right_ear), 4), 'ear': None if left_ear is None or right_ear is None else round((float(left_ear) + float(right_ear)) / 2.0, 4), 'left_closure_degree': None if left_degree is None else round(float(left_degree), 3), 'right_closure_degree': None if right_degree is None else round(float(right_degree), 3), 'left_closed': bool(self.left_closed) if valid else False, 'right_closed': bool(self.right_closed) if valid else False, 'both_closed': bool(self.both_closed) if valid else False, 'closed': bool(self.both_closed) if valid else False, 'eye_mode': eye_mode, 'current_closure_duration': round(float(current_closure_duration), 3), 'single_eye_duration': round(float(single_eye_duration), 3), 'single_eye_occlusion_warning': bool(single_eye_duration >= SINGLE_EYE_OCCLUSION_WARNING_SEC), 'left_open_baseline': None if thresholds is None else round(thresholds['left_open'], 4), 'right_open_baseline': None if thresholds is None else round(thresholds['right_open'], 4), 'left_closed_baseline': None if thresholds is None else round(thresholds['left_closed'], 4), 'right_closed_baseline': None if thresholds is None else round(thresholds['right_closed'], 4), 'perclos': round(float(perclos), 4), 'perclos_observation_sec': round(float(observed_sec), 2), 'perclos_closed_sec': round(float(closed_sec), 2), 'perclos_ready': bool(perclos_ready), 'perclos_warning_threshold': round(float(score_components.get('perclos_warning_threshold', PERCLOS_WARNING_MIN)), 4), 'perclos_high_threshold': round(float(score_components.get('perclos_high_threshold', PERCLOS_HIGH_MIN)), 4), 'perclos_critical_threshold': round(float(score_components.get('perclos_critical_threshold', PERCLOS_CRITICAL_MIN)), 4), 'blink_count': self.blink_count, 'blink_completed': bool(self.blink_completed_this_frame), 'blink_candidate_active': bool(self.blink_detector.active), 'last_blink_duration': round(float(self.last_blink_duration), 3), 'last_blink_peak_degree': round(float(self.last_blink_peak_degree), 3), 'wink_count': self.wink_count, 'prolonged_closure_count': self.prolonged_closure_count, 'long_closure_count': self.prolonged_closure_count, 'long_closure_recent': len(self.prolonged_closure_times), 'vision_microsleep_warning_count': self.vision_microsleep_warning_count, 'microsleep_count': self.vision_microsleep_warning_count, 'blink_duration_p95': round(float(score_components.get('blink_duration_p95', 0.0)), 3), 'mar': None if mar is None else round(float(mar), 4), 'mar_center': None if mar_center is None else round(float(mar_center), 4), 'mouth_baseline': None if self.mouth_baseline is None else round(self.mouth_baseline, 4), 'center_mouth_baseline': None if self.center_mouth_baseline is None else round(float(self.center_mouth_baseline), 4), 'normalized_mar': None if normalized_mar is None else round(float(normalized_mar), 3), 'yawn_fused_ratio': None if yawn_fused_ratio is None else round(float(yawn_fused_ratio), 3), 'talking': bool(talking), 'speech_transitions': len(self.speech_transition_times), 'yawn_candidate': bool(self.yawn_candidate_active), 'yawn_candidate_duration': round(float(yawn_candidate_duration), 2), 'mouth_state': self.mouth_state, 'last_mouth_event': self.last_mouth_event, 'last_yawn_reject_reason': self.last_yawn_reject_reason, 'last_yawn_peak_ratio': round(self.last_yawn_peak_ratio, 3), 'last_yawn_top_mean_ratio': round(self.last_yawn_top_mean_ratio, 3), 'last_yawn_peak_hold_sec': round(self.last_yawn_peak_hold_sec, 3), 'last_yawn_talk_fraction': round(self.last_yawn_talk_fraction, 3), 'last_yawn_channel_agreement': round(self.last_yawn_channel_agreement, 3), 'last_yawn_plateau_fraction': round(self.last_yawn_plateau_fraction, 3), 'last_yawn_direction_changes': int(self.last_yawn_direction_changes), 'last_yawn_confidence': round(self.last_yawn_confidence, 3), 'last_yawn_decision_source': self.last_yawn_decision_source, 'speech_recent_transitions': int(self.last_speech_recent_transitions), 'ai_mouth_model_present': bool(self.ai_mouth_model_present), 'ai_mouth_usable': bool(self.ai_mouth_usable), 'ai_mouth_class': self.ai_mouth_class, 'ai_mouth_confidence': round(float(self.ai_mouth_confidence), 3), 'ai_yawn_probability': round(float(self.ai_yawn_probability), 3), 'ai_talking_probability': round(float(self.ai_talking_probability), 3), 'ai_occluded_probability': round(float(self.ai_occluded_probability), 3), 'ai_uncertain_probability': round(float(self.ai_uncertain_probability), 3), 'last_yawn_ai_coverage': round(float(self.last_yawn_ai_coverage), 3), 'last_yawn_ai_yawn_mean': round(float(self.last_yawn_ai_yawn_mean), 3), 'last_yawn_ai_yawn_peak': round(float(self.last_yawn_ai_yawn_peak), 3), 'last_yawn_ai_talk_mean': round(float(self.last_yawn_ai_talk_mean), 3), 'last_yawn_ai_confidence': round(float(self.last_yawn_ai_confidence), 3), 'detection_profile': DETECTION_PROFILE, 'yawn_count': self.yawn_count, 'yawn_recent': len(self.yawn_times), 'calibration_state': self.calibration_state, 'calibration_complete': self.calibration_complete, 'calibration_stable': calibration_stable, 'calibration_progress': round(calibration_progress, 3), 'calibration_valid_sec': round(self.calibration_valid_sec, 2), 'calibration_source': 'STAGE2_AUTO_CALIBRATOR' if self.external_calibration_active else 'INTERNAL', 'fatigue_state': state, 'raw_fatigue_score': round(self.raw_fatigue_score, 1), 'fatigue_score': round(self.fatigue_score, 1), 'fatigue_trend_score': round(self.fatigue_score, 1), 'immediate_eye_risk': round(self.immediate_eye_risk, 1), 'overall_risk_score': round(self.overall_risk_score, 1), 'attention_score': round(100.0 - self.fatigue_score, 1), 'fpga_available': fpga_features is not None}

    def reset(self) -> None:
        self.__init__()


# AI temporal fusion
class TemporalEventClassifier:
    def __init__(self, *, eye_closed_enter_probability: float = 0.8, eye_closed_exit_probability: float = 0.4, eye_occluded_probability: float = 0.65, talking_enter_probability: float = 0.65, talking_exit_probability: float = 0.35, yawn_enter_probability: float = 0.75, yawn_exit_probability: float = 0.35, max_tracking_gap_sec: float = 0.35) -> None:
        if eye_closed_exit_probability >= eye_closed_enter_probability:
            raise ValueError("Eye hysteresis thresholds are reversed")
        if talking_exit_probability >= talking_enter_probability:
            raise ValueError("Talking hysteresis thresholds are reversed")
        if yawn_exit_probability >= yawn_enter_probability:
            raise ValueError("Yawn hysteresis thresholds are reversed")
        self.eye_closed_enter_probability = float(eye_closed_enter_probability)
        self.eye_closed_exit_probability = float(eye_closed_exit_probability)
        self.eye_occluded_probability = float(eye_occluded_probability)
        self.talking_enter_probability = float(talking_enter_probability)
        self.talking_exit_probability = float(talking_exit_probability)
        self.yawn_enter_probability = float(yawn_enter_probability)
        self.yawn_exit_probability = float(yawn_exit_probability)
        self.max_tracking_gap_sec = float(max_tracking_gap_sec)
        self.left_closed = False
        self.right_closed = False
        self.talking = False
        self.yawn_active = False
        self.bilateral_start: Optional[float] = None
        self.single_start: Optional[float] = None
        self.single_side: Optional[str] = None
        self.yawn_start: Optional[float] = None
        self.last_timestamp: Optional[float] = None

    def reset(self) -> None:
        self.__init__(eye_closed_enter_probability=self.eye_closed_enter_probability, eye_closed_exit_probability=self.eye_closed_exit_probability, eye_occluded_probability=self.eye_occluded_probability, talking_enter_probability=self.talking_enter_probability, talking_exit_probability=self.talking_exit_probability, yawn_enter_probability=self.yawn_enter_probability, yawn_exit_probability=self.yawn_exit_probability, max_tracking_gap_sec=self.max_tracking_gap_sec)

    def _eye_state(self, *, closed_probability: float, occluded_probability: float, previous_closed: bool) -> tuple[bool, bool]:
        if occluded_probability >= self.eye_occluded_probability:
            return False, True
        if previous_closed:
            return closed_probability > self.eye_closed_exit_probability, False
        return closed_probability >= self.eye_closed_enter_probability, False

    def update(self, inference: MultiROIInference, *, timestamp: Optional[float] = None, valid_observation: bool = True) -> TemporalEventResult:
        now = time.monotonic() if timestamp is None else float(timestamp)
        gap = 0.0 if self.last_timestamp is None else now - self.last_timestamp
        self.last_timestamp = now
        bad_gap = bool(gap < 0.0 or gap > self.max_tracking_gap_sec)
        eye_valid = bool(
            inference.eye_available
            and inference.left_eye is not None
            and inference.right_eye is not None
        )
        mouth_valid = bool(inference.mouth_available and inference.mouth is not None)
        if not valid_observation or not inference.available or bad_gap or not (eye_valid or mouth_valid):
            self.left_closed = False
            self.right_closed = False
            self.bilateral_start = None
            self.single_start = None
            self.single_side = None
            self.talking = False
            self.yawn_active = False
            self.yawn_start = None
            return TemporalEventResult(
                eye_mode='UNKNOWN',
                both_closed=False,
                talking=False,
                yawn_active=False,
                current_closure_duration_sec=0.0,
                valid=False,
            )

        blink_completed = False
        prolonged_completed = False
        wink_completed = False
        closure_duration = 0.0
        current_both = False
        eye_mode = 'UNKNOWN'
        confidence_values: list[float] = []

        if eye_valid:
            left_eye = inference.left_eye
            right_eye = inference.right_eye
            left_closed, left_occluded = self._eye_state(
                closed_probability=left_eye.closed_probability,
                occluded_probability=left_eye.occluded_probability,
                previous_closed=self.left_closed,
            )
            right_closed, right_occluded = self._eye_state(
                closed_probability=right_eye.closed_probability,
                occluded_probability=right_eye.occluded_probability,
                previous_closed=self.right_closed,
            )
            if left_occluded or right_occluded:
                eye_mode = 'OCCLUDED'
                left_closed = False
                right_closed = False
            elif left_closed and right_closed:
                eye_mode = 'BOTH_CLOSED'
            elif left_closed:
                eye_mode = 'LEFT_ONLY'
            elif right_closed:
                eye_mode = 'RIGHT_ONLY'
            else:
                eye_mode = 'OPEN'
            previous_both = self.left_closed and self.right_closed
            current_both = left_closed and right_closed
            if current_both and not previous_both:
                self.bilateral_start = now
            closure_duration = now - self.bilateral_start if current_both and self.bilateral_start is not None else 0.0
            if not current_both and previous_both:
                duration = 0.0 if self.bilateral_start is None else now - self.bilateral_start
                blink_completed = BLINK_MIN_DURATION_SEC <= duration <= BLINK_MAX_DURATION_SEC
                prolonged_completed = duration >= PROLONGED_CLOSURE_MIN_SEC
                self.bilateral_start = None
            single_side = 'LEFT_ONLY' if eye_mode == 'LEFT_ONLY' else 'RIGHT_ONLY' if eye_mode == 'RIGHT_ONLY' else None
            if single_side is not None:
                if self.single_start is None or self.single_side != single_side:
                    self.single_start = now
                    self.single_side = single_side
            elif self.single_start is not None:
                duration = now - self.single_start
                wink_completed = WINK_MIN_DURATION_SEC <= duration <= WINK_MAX_DURATION_SEC
                self.single_start = None
                self.single_side = None
            self.left_closed = left_closed
            self.right_closed = right_closed
            confidence_values.extend([left_eye.confidence, right_eye.confidence])
        else:
            self.left_closed = False
            self.right_closed = False
            self.bilateral_start = None
            self.single_start = None
            self.single_side = None

        yawn_completed = False
        if mouth_valid:
            mouth = inference.mouth
            self.talking = (
                mouth.talking_probability > self.talking_exit_probability
                if self.talking
                else mouth.talking_probability >= self.talking_enter_probability
            )
            previous_yawn = self.yawn_active
            self.yawn_active = (
                mouth.yawning_probability > self.yawn_exit_probability
                if self.yawn_active
                else mouth.yawning_probability >= self.yawn_enter_probability
            )
            if self.yawn_active and not previous_yawn:
                self.yawn_start = now
            if not self.yawn_active and previous_yawn:
                duration = 0.0 if self.yawn_start is None else now - self.yawn_start
                yawn_completed = duration >= YAWN_MIN_DURATION_SEC
                self.yawn_start = None
            confidence_values.append(mouth.confidence)
        else:
            self.talking = False
            self.yawn_active = False
            self.yawn_start = None

        confidence = min(confidence_values) if confidence_values else 0.0
        return TemporalEventResult(
            eye_mode=eye_mode,
            both_closed=current_both,
            talking=self.talking,
            yawn_active=self.yawn_active,
            current_closure_duration_sec=float(closure_duration),
            blink_completed=blink_completed,
            wink_completed=wink_completed,
            prolonged_closure_completed=prolonged_completed,
            yawn_completed=yawn_completed,
            event_confidence=float(confidence),
            valid=True,
        )
