from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Mapping, Optional

# Shared immutable records
class PoseBin(str, Enum):
    FRONTAL = 'FRONTAL'
    LEFT = 'LEFT'
    RIGHT = 'RIGHT'
    UP = 'UP'
    DOWN = 'DOWN'
    EXTREME = 'EXTREME'

class CalibrationState(str, Enum):
    BOOTSTRAP = 'BOOTSTRAP'
    LEARNING_OPEN_BASELINE = 'LEARNING_OPEN_BASELINE'
    WAITING_FOR_NATURAL_BLINKS = 'WAITING_FOR_NATURAL_BLINKS'
    READY_OPEN_ONLY = 'READY_OPEN_ONLY'
    LEARNING_POSE_PROFILES = 'LEARNING_POSE_PROFILES'
    READY_ADAPTIVE = 'READY_ADAPTIVE'
    DEGRADED = 'DEGRADED'

@dataclass(frozen=True)
class HeadPoseEstimate:
    success: bool
    yaw_deg: float = 0.0
    pitch_deg: float = 0.0
    roll_deg: float = 0.0
    confidence: float = 0.0
    valid: bool = False
    pose_bin: PoseBin = PoseBin.EXTREME
    reprojection_rmse_px: Optional[float] = None
    reason: str = ''

@dataclass(frozen=True)
class ROIQuality:
    valid: bool
    score: float
    flags: tuple[str, ...] = ()
    mean_intensity: float = 0.0
    contrast_std: float = 0.0
    blur_variance: float = 0.0
    dark_fraction: float = 0.0
    bright_fraction: float = 0.0

@dataclass(frozen=True)
class ObservationQuality:
    valid_for_state: bool
    valid_for_fpga: bool
    score: float
    flags: tuple[str, ...] = ()
    pose_score: float = 0.0
    geometry_score: float = 0.0
    roi_scores: Mapping[str, float] = field(default_factory=dict)

@dataclass(frozen=True)
class CalibrationSnapshot:
    state: CalibrationState
    progress: float
    ready: bool
    active_pose_bin: PoseBin
    valid_observation_seconds: float
    open_sample_count: int
    natural_blink_count: int
    ready_pose_bins: tuple[str, ...]
    quality_score: float
    reason: str = ''

@dataclass(frozen=True)
class EyePrediction:
    open_probability: float
    partial_probability: float
    closed_probability: float
    occluded_probability: float
    uncertain_probability: float
    confidence: float
    class_name: str

@dataclass(frozen=True)
class MouthPrediction:
    closed_probability: float
    normal_open_probability: float
    talking_probability: float
    yawning_probability: float
    occluded_probability: float
    uncertain_probability: float
    confidence: float
    class_name: str

@dataclass(frozen=True)
class MultiROIInference:
    available: bool
    backend_name: str
    eye_available: bool = False
    mouth_available: bool = False
    left_eye: Optional[EyePrediction] = None
    right_eye: Optional[EyePrediction] = None
    mouth: Optional[MouthPrediction] = None
    latency_ms: float = 0.0
    error: str = ''

@dataclass(frozen=True)
class TemporalEventResult:
    eye_mode: str
    both_closed: bool
    talking: bool
    yawn_active: bool
    current_closure_duration_sec: float
    blink_completed: bool = False
    wink_completed: bool = False
    prolonged_closure_completed: bool = False
    yawn_completed: bool = False
    event_confidence: float = 0.0
    valid: bool = True

@dataclass(frozen=True)
class AdaptiveObservation:
    valid: bool
    metrics: Mapping[str, Any]
    pose: HeadPoseEstimate
    quality: ObservationQuality
    calibration: CalibrationSnapshot
    rois: Mapping[str, Any]
    ai_rois: Mapping[str, Any] = field(default_factory=dict)
    flags: tuple[str, ...] = ()

def dataclass_to_dict(value: Any) -> dict[str, Any]:
    return asdict(value)
