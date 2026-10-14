from __future__ import annotations

import math
import sys
import time
from dataclasses import dataclass, replace
from typing import Iterable, Mapping, Optional, Sequence, Tuple

import cv2
import numpy as np

try:
    import mediapipe as mp
except ImportError:
    mp = None

from calibration import PassiveAutoCalibrator
from config import *
from core_types import *


# Camera input
class Camera:

    def __init__(self, source=VIDEO_SOURCE) -> None:
        self.source = source
        self.cap: Optional[cv2.VideoCapture] = None
        self.backend_name = 'unknown'
        self.consecutive_failures = 0
        self._open()

    def _candidate_backends(self):
        if isinstance(self.source, int) and sys.platform.startswith('win'):
            return (cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY)
        if isinstance(self.source, str) and self.source.lower().startswith(
            ('http://', 'https://', 'rtsp://')
        ):
            return (cv2.CAP_FFMPEG, cv2.CAP_ANY)
        return (cv2.CAP_ANY,)

    def _configure(self, capture: cv2.VideoCapture) -> None:
        if isinstance(self.source, int):
            capture.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
            capture.set(cv2.CAP_PROP_FPS, CAMERA_TARGET_FPS)
        # Network streams choose resolution and compression on the phone/server.
        # Forcing webcam properties on an HTTP/RTSP source can trigger an
        # unnecessary low-resolution conversion in some OpenCV backends.
        capture.set(cv2.CAP_PROP_BUFFERSIZE, CAMERA_BUFFER_SIZE)

    def _open(self) -> None:
        self.release()
        last_error = None
        print(f'Connecting to camera source: {self.source}')
        for backend in self._candidate_backends():
            capture = cv2.VideoCapture(self.source, backend)
            if not capture.isOpened():
                capture.release()
                continue
            self._configure(capture)
            success, frame = capture.read()
            if not success or frame is None:
                capture.release()
                last_error = 'backend opened but produced no frame'
                continue
            self.cap = capture
            try:
                self.backend_name = capture.getBackendName()
            except cv2.error:
                self.backend_name = str(backend)
            actual_width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
            actual_height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
            actual_fps = float(capture.get(cv2.CAP_PROP_FPS))
            print('Camera connected')
            print(f'Backend: {self.backend_name}')
            print(f'Requested frame size: {FRAME_WIDTH}x{FRAME_HEIGHT}')
            print(f'Actual frame size: {actual_width}x{actual_height}')
            print(f'Reported FPS: {actual_fps:.2f}')
            self.consecutive_failures = 0
            return
        raise RuntimeError(f'Camera could not be opened: {self.source}. Last error: {last_error}')

    def read(self):
        if self.cap is None or not self.cap.isOpened():
            return None
        success, frame = self.cap.read()
        if success and frame is not None and frame.size:
            self.consecutive_failures = 0
            return frame
        self.consecutive_failures += 1
        time.sleep(CAMERA_READ_RETRY_SEC)
        return None

    def reconnect(self) -> None:
        self._open()

    def release(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.release()
        return False

# Face landmarks
BGRColor = Tuple[int, int, int]

def _clamp_unit(value: float) -> float:
    return float(max(0.0, min(1.0, float(value))))

def _validated_color(color: Sequence[int]) -> BGRColor:
    if len(color) != 3:
        raise ValueError('OpenCV drawing colors must contain three BGR values')
    return tuple((int(max(0, min(255, int(component)))) for component in color))

def _validated_blur_kernel(value: int) -> int:
    kernel = max(1, int(value))
    if kernel % 2 == 0:
        kernel += 1
    return kernel

class FaceLandmarks:

    def __init__(self, max_num_faces: int=MAX_NUM_FACES, refine_landmarks: bool=REFINE_LANDMARKS, min_detection_confidence: float=MIN_FACE_DETECTION_CONFIDENCE, min_tracking_confidence: float=MIN_FACE_TRACKING_CONFIDENCE) -> None:
        if mp is None:
            raise RuntimeError("MediaPipe is not installed for the selected landmark backend")
        if not hasattr(mp, "solutions"):
            version = getattr(mp, "__version__", "unknown")
            raise RuntimeError(
                "This project currently requires the legacy MediaPipe FaceMesh API "
                f"(mp.solutions), but MediaPipe {version} does not provide it. "
                "Run 00_REPAIR_MEDIAPIPE.cmd or install mediapipe==0.10.21 "
                "inside .venv_runtime."
            )
        self._mp_face_mesh = mp.solutions.face_mesh
        self._mp_draw = mp.solutions.drawing_utils
        self._face_mesh = self._mp_face_mesh.FaceMesh(static_image_mode=False, max_num_faces=int(max_num_faces), refine_landmarks=bool(refine_landmarks), min_detection_confidence=float(min_detection_confidence), min_tracking_confidence=float(min_tracking_confidence))
        self._mesh_color = _validated_color(FACE_MESH_COLOR)
        self._contour_color = _validated_color(FACE_CONTOUR_COLOR)
        self._iris_color = _validated_color(FACE_IRIS_COLOR)
        self._mesh_alpha = _clamp_unit(FACE_MESH_ALPHA)
        self._contour_alpha = _clamp_unit(FACE_CONTOUR_ALPHA)
        self._iris_alpha = _clamp_unit(FACE_IRIS_ALPHA)
        self._glow_alpha = _clamp_unit(FACE_MESH_GLOW_ALPHA)
        self._mesh_thickness = max(1, int(FACE_MESH_THICKNESS))
        self._contour_thickness = max(1, int(FACE_CONTOUR_THICKNESS))
        self._iris_thickness = max(1, int(FACE_IRIS_THICKNESS))
        self._glow_thickness = max(1, int(FACE_MESH_GLOW_THICKNESS))
        self._glow_kernel = _validated_blur_kernel(FACE_MESH_GLOW_BLUR_KERNEL)

    def process(self, frame):
        if frame is None or getattr(frame, 'size', 0) == 0:
            return None
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        try:
            return self._face_mesh.process(rgb)
        finally:
            rgb.flags.writeable = True

    @staticmethod
    def get_primary_face(result) -> Optional[object]:
        if result is None:
            return None
        faces = getattr(result, 'multi_face_landmarks', None)
        if not faces:
            return None
        return faces[0]

    def _draw_connection_layer(self, *, shape: tuple[int, ...], face_landmarks, connections, color: BGRColor, thickness: int) -> np.ndarray:
        layer = np.zeros(shape, dtype=np.uint8)
        self._mp_draw.draw_landmarks(image=layer, landmark_list=face_landmarks, connections=connections, landmark_drawing_spec=None, connection_drawing_spec=self._mp_draw.DrawingSpec(color=color, thickness=max(1, int(thickness)), circle_radius=1))
        return layer

    @staticmethod
    def _add_layer(frame: np.ndarray, layer: np.ndarray, alpha: float) -> None:
        opacity = _clamp_unit(alpha)
        if opacity <= 0.0 or not np.any(layer):
            return
        cv2.addWeighted(frame, 1.0, layer, opacity, 0.0, dst=frame)

    def _draw_mesh(self, frame: np.ndarray, face_landmarks) -> None:
        mesh_layer = self._draw_connection_layer(shape=frame.shape, face_landmarks=face_landmarks, connections=self._mp_face_mesh.FACEMESH_TESSELATION, color=self._mesh_color, thickness=self._mesh_thickness)
        if FACE_MESH_GLOW_ENABLED and self._glow_alpha > 0.0:
            glow_layer = self._draw_connection_layer(shape=frame.shape, face_landmarks=face_landmarks, connections=self._mp_face_mesh.FACEMESH_TESSELATION, color=self._mesh_color, thickness=self._glow_thickness)
            glow_layer = cv2.GaussianBlur(glow_layer, (self._glow_kernel, self._glow_kernel), sigmaX=0.0, sigmaY=0.0)
            self._add_layer(frame, glow_layer, self._glow_alpha)
        self._add_layer(frame, mesh_layer, self._mesh_alpha)

    def _draw_optional_contours(self, frame: np.ndarray, face_landmarks) -> None:
        contour_layer = self._draw_connection_layer(shape=frame.shape, face_landmarks=face_landmarks, connections=self._mp_face_mesh.FACEMESH_CONTOURS, color=self._contour_color, thickness=self._contour_thickness)
        self._add_layer(frame, contour_layer, self._contour_alpha)

    def _draw_irises(self, frame: np.ndarray, face_landmarks) -> None:
        if not hasattr(self._mp_face_mesh, 'FACEMESH_IRISES'):
            return
        iris_layer = self._draw_connection_layer(shape=frame.shape, face_landmarks=face_landmarks, connections=self._mp_face_mesh.FACEMESH_IRISES, color=self._iris_color, thickness=self._iris_thickness)
        self._add_layer(frame, iris_layer, self._iris_alpha)

    def draw(self, frame, result):
        if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0 or (result is None):
            return frame
        faces = getattr(result, 'multi_face_landmarks', None)
        if not faces:
            return frame
        for face_landmarks in faces:
            if DRAW_FACE_MESH:
                self._draw_mesh(frame, face_landmarks)
            if DRAW_FACE_CONTOURS:
                self._draw_optional_contours(frame, face_landmarks)
            if DRAW_FACE_IRISES:
                self._draw_irises(frame, face_landmarks)
        return frame

    def close(self) -> None:
        if self._face_mesh is not None:
            self._face_mesh.close()
            self._face_mesh = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
        return False

# Face metrics
LEFT_EYE = (33, 160, 158, 133, 153, 144)
RIGHT_EYE = (362, 385, 387, 263, 373, 380)
LEFT_EYE_CONTOUR = (33, 160, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163)
RIGHT_EYE_CONTOUR = (362, 385, 387, 386, 398, 263, 249, 390, 373, 374, 380, 381)
FACE_OVAL = (10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109)
MOUTH_LEFT = 78
MOUTH_RIGHT = 308
MOUTH_CORNERS = (61, 291)
MOUTH_VERTICAL_PAIRS = ((82, 87), (13, 14), (312, 317))
POSE_INDICES = (1, 152, 33, 263, 61, 291)
POSE_MODEL_POINTS = np.asarray([(0.0, 0.0, 0.0), (0.0, -63.6, -12.5), (-43.3, 32.7, -26.0), (43.3, 32.7, -26.0), (-28.9, -28.9, -24.1), (28.9, -28.9, -24.1)], dtype=np.float64)
EPSILON = 1e-06

def _finite(value: float, name: str) -> float:
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f'{name} is not finite')
    return value

def distance(p1, p2) -> float:
    a = np.asarray(p1, dtype=np.float32)
    b = np.asarray(p2, dtype=np.float32)
    if a.shape != (2,) or b.shape != (2,):
        raise ValueError('distance expects two 2D points')
    return float(np.linalg.norm(a - b))

def landmarks_to_pixel_dict(face_landmarks, frame_width: int, frame_height: int):
    if face_landmarks is None or not hasattr(face_landmarks, 'landmark'):
        raise ValueError('Invalid MediaPipe face landmarks')
    if frame_width <= 0 or frame_height <= 0:
        raise ValueError('Frame dimensions must be positive')
    points = {}
    for index, landmark in enumerate(face_landmarks.landmark):
        x = float(landmark.x) * float(frame_width - 1)
        y = float(landmark.y) * float(frame_height - 1)
        z = float(landmark.z) * float(frame_width)
        points[index] = (x, y, z)
    return points

def has_required_landmarks(landmarks: dict, indices: Iterable[int]) -> bool:
    return all((index in landmarks for index in indices))

def _xy(point3):
    return (point3[0], point3[1])

def eye_aspect_ratio(points) -> float:
    if len(points) != 6:
        raise ValueError('eye_aspect_ratio requires exactly six points')
    p1, p2, p3, p4, p5, p6 = points
    vertical_1 = distance(p2, p6)
    vertical_2 = distance(p3, p5)
    horizontal = distance(p1, p4)
    if horizontal <= EPSILON:
        raise ValueError('Eye horizontal distance is too small')
    return _finite((vertical_1 + vertical_2) / (2.0 * horizontal), 'EAR')

def mouth_aspect_ratio(landmarks: dict) -> float:
    required = {MOUTH_LEFT, MOUTH_RIGHT, *[index for pair in MOUTH_VERTICAL_PAIRS for index in pair]}
    if not has_required_landmarks(landmarks, required):
        raise ValueError('Missing mouth landmarks')
    horizontal = distance(_xy(landmarks[MOUTH_LEFT]), _xy(landmarks[MOUTH_RIGHT]))
    if horizontal <= EPSILON:
        raise ValueError('Mouth horizontal distance is too small')
    vertical = [distance(_xy(landmarks[top]), _xy(landmarks[bottom])) for top, bottom in MOUTH_VERTICAL_PAIRS]
    return _finite(float(np.mean(vertical) / horizontal), 'MAR')

def center_mouth_aspect_ratio(landmarks: dict) -> float:
    horizontal = distance(_xy(landmarks[MOUTH_LEFT]), _xy(landmarks[MOUTH_RIGHT]))
    if horizontal <= EPSILON:
        raise ValueError('Mouth horizontal distance is too small')
    return _finite(distance(_xy(landmarks[13]), _xy(landmarks[14])) / horizontal, 'center MAR')

def _mean_xy(landmarks: dict, indices: Iterable[int]) -> tuple[float, float]:
    array = np.asarray([_xy(landmarks[index]) for index in indices], dtype=np.float32)
    return (float(array[:, 0].mean()), float(array[:, 1].mean()))

def _bbox_from_indices(landmarks: dict, indices: Iterable[int]):
    array = np.asarray([_xy(landmarks[index]) for index in indices], dtype=np.float32)
    x1, y1 = array.min(axis=0)
    x2, y2 = array.max(axis=0)
    return (float(x1), float(y1), float(x2), float(y2))

def _normalize_angle(angle: float) -> float:
    angle = float(angle)
    while angle > 180.0:
        angle -= 360.0
    while angle < -180.0:
        angle += 360.0
    return angle

def estimate_head_pose(landmarks: dict, frame_width: int, frame_height: int) -> dict:
    if not has_required_landmarks(landmarks, POSE_INDICES):
        return {'success': False, 'yaw': 0.0, 'pitch': 0.0, 'roll': 0.0, 'confidence': 0.0, 'valid': False}
    image_points = np.asarray([_xy(landmarks[index]) for index in POSE_INDICES], dtype=np.float64)
    focal_length = float(frame_width)
    camera_matrix = np.asarray([[focal_length, 0.0, frame_width / 2.0], [0.0, focal_length, frame_height / 2.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    distortion = np.zeros((4, 1), dtype=np.float64)
    success, rotation_vector, translation_vector = cv2.solvePnP(POSE_MODEL_POINTS, image_points, camera_matrix, distortion, flags=cv2.SOLVEPNP_ITERATIVE)
    if not success:
        return {'success': False, 'yaw': 0.0, 'pitch': 0.0, 'roll': 0.0, 'confidence': 0.0, 'valid': False}
    rotation_matrix, _ = cv2.Rodrigues(rotation_vector)
    projection = np.hstack((rotation_matrix, translation_vector))
    *_, euler = cv2.decomposeProjectionMatrix(projection)
    pitch, yaw, roll = [_normalize_angle(v) for v in euler.reshape(-1)[:3]]

    def component_score(value: float, full: float, maximum: float) -> float:
        magnitude = abs(value)
        if magnitude <= full:
            return 1.0
        if magnitude >= maximum:
            return 0.0
        return float((maximum - magnitude) / (maximum - full))
    yaw_score = component_score(yaw, FULL_CONFIDENCE_YAW_DEG, MAX_VALID_YAW_DEG)
    pitch_score = component_score(pitch, FULL_CONFIDENCE_PITCH_DEG, MAX_VALID_PITCH_DEG)
    roll_score = component_score(roll, FULL_CONFIDENCE_ROLL_DEG, MAX_VALID_ROLL_DEG)
    confidence = min(yaw_score, pitch_score, roll_score)
    return {'success': True, 'yaw': float(yaw), 'pitch': float(pitch), 'roll': float(roll), 'confidence': float(confidence), 'valid': bool(confidence > 0.0), 'rotation_vector': rotation_vector, 'translation_vector': translation_vector}

def calculate_ear_mar(face_landmarks, frame_width: int, frame_height: int):
    metrics = calculate_face_metrics(face_landmarks, frame_width, frame_height)
    return (metrics['ear'], metrics['mar'])

def calculate_face_metrics(face_landmarks, frame_width: int, frame_height: int, include_pose: bool=True):
    landmarks = landmarks_to_pixel_dict(face_landmarks, frame_width, frame_height)
    if not has_required_landmarks(landmarks, LEFT_EYE):
        raise ValueError('Missing left-eye landmarks')
    if not has_required_landmarks(landmarks, RIGHT_EYE):
        raise ValueError('Missing right-eye landmarks')
    left_points = [_xy(landmarks[index]) for index in LEFT_EYE]
    right_points = [_xy(landmarks[index]) for index in RIGHT_EYE]
    left_ear = eye_aspect_ratio(left_points)
    right_ear = eye_aspect_ratio(right_points)
    ear = float((left_ear + right_ear) / 2.0)
    mar = mouth_aspect_ratio(landmarks)
    mar_center = center_mouth_aspect_ratio(landmarks)
    left_eye_center = _mean_xy(landmarks, LEFT_EYE_CONTOUR)
    right_eye_center = _mean_xy(landmarks, RIGHT_EYE_CONTOUR)
    mouth_center = _mean_xy(landmarks, MOUTH_CORNERS)
    interocular_distance = distance(left_eye_center, right_eye_center)
    x1, y1, x2, y2 = _bbox_from_indices(landmarks, FACE_OVAL)
    face_bbox_width = max(0.0, x2 - x1)
    face_bbox_height = max(0.0, y2 - y1)
    eye_asymmetry = abs(left_ear - right_ear) / max(left_ear, right_ear, EPSILON)
    pose = estimate_head_pose(landmarks, frame_width, frame_height) if include_pose else None
    return {'frame_width': int(frame_width), 'frame_height': int(frame_height), 'ear': float(ear), 'left_ear': float(left_ear), 'right_ear': float(right_ear), 'eye_asymmetry': float(eye_asymmetry), 'mar': float(mar), 'mar_center': float(mar_center), 'left_eye_center': left_eye_center, 'right_eye_center': right_eye_center, 'mouth_center': mouth_center, 'interocular_distance': float(interocular_distance), 'face_bbox': (x1, y1, x2, y2), 'face_bbox_width': float(face_bbox_width), 'face_bbox_height': float(face_bbox_height), 'pose': pose, 'landmarks_px': landmarks}

# Head pose
POSE_LANDMARK_INDICES = (1, 152, 33, 263, 61, 291)
GENERIC_FACE_MODEL_3D = np.asarray([(0.0, 0.0, 0.0), (0.0, 63.6, 12.5), (-43.3, -32.7, 26.0), (43.3, -32.7, 26.0), (-28.9, 28.9, 24.1), (28.9, 28.9, 24.1)], dtype=np.float64)

def _normalize_angle(angle_deg: float) -> float:
    angle = float(angle_deg)
    while angle > 180.0:
        angle -= 360.0
    while angle < -180.0:
        angle += 360.0
    return angle

def classify_pose_bin(yaw_deg: float, pitch_deg: float, *, transition_deg: float=12.0, extreme_yaw_deg: float=MAX_VALID_YAW_DEG, extreme_pitch_deg: float=MAX_VALID_PITCH_DEG) -> PoseBin:
    yaw = float(yaw_deg)
    pitch = float(pitch_deg)
    if abs(yaw) > extreme_yaw_deg or abs(pitch) > extreme_pitch_deg:
        return PoseBin.EXTREME
    if abs(yaw) < transition_deg and abs(pitch) < transition_deg:
        return PoseBin.FRONTAL
    if abs(yaw) >= abs(pitch):
        return PoseBin.LEFT if yaw < 0.0 else PoseBin.RIGHT
    return PoseBin.UP if pitch < 0.0 else PoseBin.DOWN

def _component_confidence(value: float, full_limit: float, hard_limit: float) -> float:
    magnitude = abs(float(value))
    if magnitude <= full_limit:
        return 1.0
    if magnitude >= hard_limit:
        return 0.0
    return float((hard_limit - magnitude) / (hard_limit - full_limit))

def _xy(point: Sequence[float]) -> tuple[float, float]:
    if len(point) < 2:
        raise ValueError('Landmark point must contain x and y coordinates')
    return (float(point[0]), float(point[1]))

class HeadPoseEstimator:

    def __init__(self, *, max_reprojection_rmse_px: float=12.0, full_reprojection_rmse_px: float=3.0, focal_length_scale: float=1.0) -> None:
        if max_reprojection_rmse_px <= full_reprojection_rmse_px:
            raise ValueError('max_reprojection_rmse_px must be greater than full_reprojection_rmse_px')
        if focal_length_scale <= 0.0:
            raise ValueError('focal_length_scale must be positive')
        self.max_reprojection_rmse_px = float(max_reprojection_rmse_px)
        self.full_reprojection_rmse_px = float(full_reprojection_rmse_px)
        self.focal_length_scale = float(focal_length_scale)

    def estimate(self, landmarks_px: Mapping[int, Sequence[float]], frame_width: int, frame_height: int) -> HeadPoseEstimate:
        if frame_width <= 0 or frame_height <= 0:
            return HeadPoseEstimate(success=False, reason='INVALID_FRAME_DIMENSIONS')
        missing = [idx for idx in POSE_LANDMARK_INDICES if idx not in landmarks_px]
        if missing:
            return HeadPoseEstimate(success=False, reason=f'MISSING_LANDMARKS:{missing}')
        image_points = np.asarray([_xy(landmarks_px[idx]) for idx in POSE_LANDMARK_INDICES], dtype=np.float64)
        if not np.all(np.isfinite(image_points)):
            return HeadPoseEstimate(success=False, reason='NONFINITE_LANDMARKS')
        focal_length = float(frame_width) * self.focal_length_scale
        camera_matrix = np.asarray([[focal_length, 0.0, frame_width / 2.0], [0.0, focal_length, frame_height / 2.0], [0.0, 0.0, 1.0]], dtype=np.float64)
        distortion = np.zeros((4, 1), dtype=np.float64)
        success = False
        rotation_vector = None
        translation_vector = None
        errors: list[str] = []
        for flag in (cv2.SOLVEPNP_ITERATIVE, cv2.SOLVEPNP_EPNP):
            try:
                candidate = cv2.solvePnP(GENERIC_FACE_MODEL_3D, image_points, camera_matrix, distortion, flags=flag)
                candidate_success, candidate_rvec, candidate_tvec = candidate
            except cv2.error as exc:
                errors.append(str(exc))
                continue
            if candidate_success and np.all(np.isfinite(candidate_rvec)) and np.all(np.isfinite(candidate_tvec)) and (float(candidate_tvec.reshape(-1)[2]) > 0.0):
                success = True
                rotation_vector = candidate_rvec
                translation_vector = candidate_tvec
                break
        if not success or rotation_vector is None or translation_vector is None:
            reason = 'SOLVEPNP_FAILED'
            if errors:
                reason += ':' + errors[-1]
            return HeadPoseEstimate(success=False, reason=reason)
        if not np.all(np.isfinite(rotation_vector)) or not np.all(np.isfinite(translation_vector)):
            return HeadPoseEstimate(success=False, reason='NONFINITE_POSE_SOLUTION')
        if float(translation_vector.reshape(-1)[2]) <= 0.0:
            return HeadPoseEstimate(success=False, reason='FACE_BEHIND_CAMERA')
        rotation_matrix, _ = cv2.Rodrigues(rotation_vector)
        projection_matrix = np.hstack((rotation_matrix, translation_vector))
        *_, euler_angles = cv2.decomposeProjectionMatrix(projection_matrix)
        pitch, yaw, roll = [_normalize_angle(value) for value in euler_angles.reshape(-1)[:3]]
        projected, _ = cv2.projectPoints(GENERIC_FACE_MODEL_3D, rotation_vector, translation_vector, camera_matrix, distortion)
        projected = projected.reshape(-1, 2)
        reprojection_rmse = float(np.sqrt(np.mean(np.square(projected - image_points))))
        yaw_confidence = _component_confidence(yaw, FULL_CONFIDENCE_YAW_DEG, MAX_VALID_YAW_DEG)
        pitch_confidence = _component_confidence(pitch, FULL_CONFIDENCE_PITCH_DEG, MAX_VALID_PITCH_DEG)
        roll_confidence = _component_confidence(roll, FULL_CONFIDENCE_ROLL_DEG, MAX_VALID_ROLL_DEG)
        if reprojection_rmse <= self.full_reprojection_rmse_px:
            reprojection_confidence = 1.0
        elif reprojection_rmse >= self.max_reprojection_rmse_px:
            reprojection_confidence = 0.0
        else:
            reprojection_confidence = float((self.max_reprojection_rmse_px - reprojection_rmse) / (self.max_reprojection_rmse_px - self.full_reprojection_rmse_px))
        confidence = min(yaw_confidence, pitch_confidence, roll_confidence, reprojection_confidence)
        pose_bin = classify_pose_bin(yaw, pitch)
        valid = bool(confidence > 0.0 and pose_bin is not PoseBin.EXTREME and (reprojection_rmse <= self.max_reprojection_rmse_px))
        reason = '' if valid else 'POSE_OR_REPROJECTION_OUT_OF_RANGE'
        return HeadPoseEstimate(success=True, yaw_deg=float(yaw), pitch_deg=float(pitch), roll_deg=float(roll), confidence=float(confidence), valid=valid, pose_bin=pose_bin, reprojection_rmse_px=reprojection_rmse, reason=reason)

class PoseSmoother:

    def __init__(self, *, time_constant_sec: float=0.2, max_gap_sec: float=0.5, hold_last_valid_sec: float=POSE_HOLD_LAST_VALID_SEC) -> None:
        if time_constant_sec <= 0.0 or max_gap_sec <= 0.0 or hold_last_valid_sec < 0.0:
            raise ValueError('Smoother time constants must be positive')
        self.time_constant_sec = float(time_constant_sec)
        self.max_gap_sec = float(max_gap_sec)
        self.hold_last_valid_sec = float(hold_last_valid_sec)
        self._last_time: Optional[float] = None
        self._last_confidence: float = 0.0
        self._yaw: Optional[float] = None
        self._pitch: Optional[float] = None
        self._roll: Optional[float] = None

    def reset(self) -> None:
        self._last_time = None
        self._last_confidence = 0.0
        self._yaw = None
        self._pitch = None
        self._roll = None

    def update(self, estimate: HeadPoseEstimate, *, timestamp: Optional[float]=None) -> HeadPoseEstimate:
        now = time.monotonic() if timestamp is None else float(timestamp)
        if not estimate.success or not estimate.valid:
            if self._last_time is not None and self._yaw is not None and (self._pitch is not None) and (self._roll is not None) and (0.0 <= now - self._last_time <= self.hold_last_valid_sec):
                age = now - self._last_time
                decay = max(0.0, 1.0 - age / max(self.hold_last_valid_sec, 1e-06))
                return HeadPoseEstimate(success=True, yaw_deg=float(self._yaw), pitch_deg=float(self._pitch), roll_deg=float(self._roll), confidence=float(self._last_confidence * decay), valid=True, pose_bin=classify_pose_bin(self._yaw, self._pitch), reprojection_rmse_px=estimate.reprojection_rmse_px, reason='POSE_HELD_LAST_VALID')
            self.reset()
            return estimate
        if self._last_time is None or self._yaw is None or now - self._last_time <= 0.0 or (now - self._last_time > self.max_gap_sec):
            self._yaw = estimate.yaw_deg
            self._pitch = estimate.pitch_deg
            self._roll = estimate.roll_deg
        else:
            dt = now - self._last_time
            alpha = 1.0 - math.exp(-dt / self.time_constant_sec)
            self._yaw += alpha * (estimate.yaw_deg - self._yaw)
            self._pitch += alpha * (estimate.pitch_deg - self._pitch)
            self._roll += alpha * (estimate.roll_deg - self._roll)
        self._last_time = now
        self._last_confidence = float(estimate.confidence)
        return replace(estimate, yaw_deg=float(self._yaw), pitch_deg=float(self._pitch), roll_deg=float(self._roll), pose_bin=classify_pose_bin(self._yaw, self._pitch))

# Face normalization
@dataclass(frozen=True)
class NormalizationResult:
    valid: bool
    canonical_face: Optional[np.ndarray]
    raw_rois: Mapping[str, np.ndarray]
    fpga_rois: Mapping[str, np.ndarray]
    ai_rois: Mapping[str, np.ndarray]
    affine_transform: Optional[np.ndarray]
    flags: tuple[str, ...] = ()

def _finite_point(value: Sequence[float], name: str) -> tuple[float, float]:
    if len(value) < 2:
        raise ValueError(f'{name} must contain x and y')
    point = (float(value[0]), float(value[1]))
    if not np.all(np.isfinite(point)):
        raise ValueError(f'{name} contains non-finite coordinates')
    return point

def _canonical_point(normalized_xy: Sequence[float]) -> tuple[float, float]:
    scale = float(CANONICAL_FACE_SIZE - 1)
    return (float(normalized_xy[0]) * scale, float(normalized_xy[1]) * scale)

def validate_fpga_roi(image: np.ndarray, name: str='roi') -> None:
    if not isinstance(image, np.ndarray):
        raise TypeError(f'{name} must be a NumPy array')
    if image.shape != (FPGA_IMAGE_SIZE, FPGA_IMAGE_SIZE):
        raise ValueError(f'{name} shape is {image.shape}; expected {(FPGA_IMAGE_SIZE, FPGA_IMAGE_SIZE)}')
    if image.dtype != np.uint8:
        raise ValueError(f'{name} dtype is {image.dtype}; expected uint8')
    if image.size != FPGA_INPUT_PIXELS:
        raise ValueError(f'{name} contains {image.size} pixels; expected {FPGA_INPUT_PIXELS}')

class FaceNormalizer:

    def __init__(self, *, border_mode: int=cv2.BORDER_REFLECT_101) -> None:
        self.border_mode = int(border_mode)

    @staticmethod
    def build_affine_transform(metrics: Mapping[str, object]) -> np.ndarray:
        required = ('left_eye_center', 'right_eye_center', 'mouth_center')
        missing = [name for name in required if name not in metrics]
        if missing:
            raise ValueError(f'Missing normalization metrics: {missing}')
        source = np.asarray([_finite_point(metrics['left_eye_center'], 'left_eye_center'), _finite_point(metrics['right_eye_center'], 'right_eye_center'), _finite_point(metrics['mouth_center'], 'mouth_center')], dtype=np.float32)
        destination = np.asarray([_canonical_point(CANONICAL_LEFT_EYE_CENTER), _canonical_point(CANONICAL_RIGHT_EYE_CENTER), _canonical_point(CANONICAL_MOUTH_CENTER)], dtype=np.float32)
        augmented = np.hstack((source, np.ones((3, 1), dtype=np.float32)))
        if np.linalg.matrix_rank(augmented) < 3:
            raise ValueError('Degenerate facial geometry')
        transform = cv2.getAffineTransform(source, destination)
        linear = transform[:, :2]
        determinant = float(np.linalg.det(linear))
        if not np.isfinite(determinant) or abs(determinant) < 1e-05:
            raise ValueError('Near-singular affine transform')
        singular_values = np.linalg.svd(linear, compute_uv=False)
        if singular_values[-1] <= 0.0:
            raise ValueError('Invalid affine transform scale')
        condition_number = float(singular_values[0] / singular_values[-1])
        if condition_number > 8.0:
            raise ValueError(f'Excessive affine distortion: condition={condition_number:.2f}')
        return transform

    def normalize_face(self, frame: np.ndarray, metrics: Mapping[str, object]) -> tuple[np.ndarray, np.ndarray]:
        if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
            raise ValueError('Cannot normalize an empty frame')
        transform = self.build_affine_transform(metrics)
        canonical = cv2.warpAffine(frame, transform, (CANONICAL_FACE_SIZE, CANONICAL_FACE_SIZE), flags=cv2.INTER_LINEAR, borderMode=self.border_mode)
        return (canonical, transform)

    @staticmethod
    def crop_canonical_rois(canonical_face: np.ndarray) -> dict[str, np.ndarray]:
        if canonical_face is None or canonical_face.size == 0:
            raise ValueError('Canonical face is empty')
        rois: dict[str, np.ndarray] = {}
        size = int(CANONICAL_FACE_SIZE)
        for name in ROI_NAMES:
            if name not in CANONICAL_ROI_BOXES:
                raise KeyError(f'No canonical ROI box configured for {name}')
            x1, y1, x2, y2 = CANONICAL_ROI_BOXES[name]
            px1 = max(0, min(size - 1, int(round(x1 * size))))
            py1 = max(0, min(size - 1, int(round(y1 * size))))
            px2 = max(px1 + 1, min(size, int(round(x2 * size))))
            py2 = max(py1 + 1, min(size, int(round(y2 * size))))
            crop = canonical_face[py1:py2, px1:px2]
            if crop.size == 0:
                raise ValueError(f'Canonical crop is empty for {name}')
            rois[name] = crop
        return rois

    @staticmethod
    def _to_gray(image: np.ndarray) -> np.ndarray:
        if image.ndim == 2:
            return image.astype(np.uint8, copy=False)
        if image.ndim == 3 and image.shape[2] == 3:
            return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        raise ValueError(f'Unsupported ROI shape: {image.shape}')

    @staticmethod
    def prepare_mouth_ai_roi(image: np.ndarray, size: int = MOUTH_AI_INPUT_SIZE) -> np.ndarray:
        """Return a square RGB mouth crop for the trained mouth classifier."""
        array = np.asarray(image)
        if array.ndim == 2:
            bgr = cv2.cvtColor(array.astype(np.uint8, copy=False), cv2.COLOR_GRAY2BGR)
        elif array.ndim == 3 and array.shape[2] == 3:
            bgr = array.astype(np.uint8, copy=False)
        elif array.ndim == 3 and array.shape[2] == 4:
            bgr = cv2.cvtColor(array.astype(np.uint8, copy=False), cv2.COLOR_BGRA2BGR)
        else:
            raise ValueError(f'Unsupported mouth ROI shape: {array.shape}')
        target = int(size)
        if target < 32:
            raise ValueError('MOUTH_AI_INPUT_SIZE must be at least 32')
        height, width = bgr.shape[:2]
        if height <= 0 or width <= 0:
            raise ValueError('Mouth ROI dimensions must be positive')
        scale = min(target / width, target / height)
        out_width = max(1, int(round(width * scale)))
        out_height = max(1, int(round(height * scale)))
        interpolation = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
        resized = cv2.resize(bgr, (out_width, out_height), interpolation=interpolation)
        border_value = tuple(int(value) for value in np.median(bgr.reshape(-1, 3), axis=0))
        output = np.full((target, target, 3), border_value, dtype=np.uint8)
        x0 = (target - out_width) // 2
        y0 = (target - out_height) // 2
        output[y0:y0 + out_height, x0:x0 + out_width] = resized
        return cv2.cvtColor(output, cv2.COLOR_BGR2RGB)

    @staticmethod
    def _letterbox_to_fpga(gray: np.ndarray) -> np.ndarray:
        height, width = gray.shape[:2]
        if height <= 0 or width <= 0:
            raise ValueError('ROI dimensions must be positive')
        scale = min(FPGA_IMAGE_SIZE / width, FPGA_IMAGE_SIZE / height)
        out_width = max(1, int(round(width * scale)))
        out_height = max(1, int(round(height * scale)))
        interpolation = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
        resized = cv2.resize(gray, (out_width, out_height), interpolation=interpolation)
        fill_value = int(np.median(gray))
        output = np.full((FPGA_IMAGE_SIZE, FPGA_IMAGE_SIZE), fill_value, dtype=np.uint8)
        x0 = (FPGA_IMAGE_SIZE - out_width) // 2
        y0 = (FPGA_IMAGE_SIZE - out_height) // 2
        output[y0:y0 + out_height, x0:x0 + out_width] = resized
        validate_fpga_roi(output)
        return output

    def normalize(self, frame: np.ndarray, metrics: Mapping[str, object]) -> NormalizationResult:
        try:
            canonical, transform = self.normalize_face(frame, metrics)
            raw_rois = self.crop_canonical_rois(canonical)
            fpga_rois = {name: self._letterbox_to_fpga(self._to_gray(raw_rois[name])) for name in ROI_NAMES}
            ai_rois = {'mouth': self.prepare_mouth_ai_roi(raw_rois['mouth'])}
        except (ValueError, KeyError, cv2.error) as exc:
            return NormalizationResult(valid=False, canonical_face=None, raw_rois={}, fpga_rois={}, ai_rois={}, affine_transform=None, flags=(f'NORMALIZATION_FAILED:{exc}',))
        return NormalizationResult(valid=True, canonical_face=canonical, raw_rois=raw_rois, fpga_rois=fpga_rois, ai_rois=ai_rois, affine_transform=transform, flags=())

    @staticmethod
    def pack_fpga_payload(rois: Mapping[str, np.ndarray]) -> bytes:
        missing = [name for name in ROI_NAMES if name not in rois]
        if missing:
            raise ValueError(f'Missing FPGA ROIs: {missing}')
        chunks: list[bytes] = []
        for name in ROI_NAMES:
            image = rois[name]
            validate_fpga_roi(image, name)
            chunks.append(np.ascontiguousarray(image).reshape(-1).tobytes())
        payload = b''.join(chunks)
        expected = len(ROI_NAMES) * FPGA_INPUT_PIXELS
        if len(payload) != expected:
            raise RuntimeError(f'Packed payload length is {len(payload)}; expected {expected}')
        return payload

# Quality gate
def _bounded_increasing(value: float, bad: float, good: float) -> float:
    if value <= bad:
        return 0.0
    if value >= good:
        return 1.0
    return float((value - bad) / (good - bad))

def _to_gray(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        return image
    if image.ndim == 3 and image.shape[2] == 3:
        return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    raise ValueError(f'Unsupported ROI shape: {image.shape}')

class ObservationQualityGate:

    def evaluate_roi(self, roi: np.ndarray, *, name: str) -> ROIQuality:
        if roi is None or not isinstance(roi, np.ndarray) or roi.size == 0:
            return ROIQuality(valid=False, score=0.0, flags=(f'{name.upper()}_EMPTY',))
        try:
            gray = _to_gray(roi).astype(np.uint8, copy=False)
        except ValueError as exc:
            return ROIQuality(valid=False, score=0.0, flags=(f'{name.upper()}_INVALID_SHAPE:{exc}',))
        mean_intensity = float(gray.mean())
        contrast_std = float(gray.std())
        blur_variance = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        dark_fraction = float(np.mean(gray <= ROI_DARK_PIXEL_THRESHOLD))
        bright_fraction = float(np.mean(gray >= ROI_BRIGHT_PIXEL_THRESHOLD))
        flags: list[str] = []
        if blur_variance < ROI_MIN_BLUR_VARIANCE:
            flags.append(f'{name.upper()}_BLURRED')
        if contrast_std < ROI_MIN_CONTRAST_STD:
            flags.append(f'{name.upper()}_LOW_CONTRAST')
        if mean_intensity < ROI_MIN_MEAN_INTENSITY:
            flags.append(f'{name.upper()}_UNDEREXPOSED')
        if mean_intensity > ROI_MAX_MEAN_INTENSITY:
            flags.append(f'{name.upper()}_OVEREXPOSED')
        if dark_fraction > ROI_MAX_DARK_FRACTION:
            flags.append(f'{name.upper()}_DARK_CLIPPING')
        if bright_fraction > ROI_MAX_BRIGHT_FRACTION:
            flags.append(f'{name.upper()}_BRIGHT_CLIPPING')
        blur_score = _bounded_increasing(blur_variance, ROI_MIN_BLUR_VARIANCE * 0.5, ROI_MIN_BLUR_VARIANCE * 2.0)
        contrast_score = _bounded_increasing(contrast_std, ROI_MIN_CONTRAST_STD * 0.5, ROI_MIN_CONTRAST_STD * 2.0)
        exposure_score = max(0.0, 1.0 - abs(mean_intensity - 127.5) / 127.5)
        clipping_score = max(0.0, 1.0 - dark_fraction - bright_fraction)
        score = float(0.3 * blur_score + 0.25 * contrast_score + 0.25 * exposure_score + 0.2 * clipping_score)
        return ROIQuality(valid=bool(not flags and score >= MIN_OBSERVATION_QUALITY_SCORE), score=score, flags=tuple(flags), mean_intensity=mean_intensity, contrast_std=contrast_std, blur_variance=blur_variance, dark_fraction=dark_fraction, bright_fraction=bright_fraction)

    @staticmethod
    def _geometry_quality(metrics: Mapping[str, object], pose: HeadPoseEstimate) -> tuple[float, list[str]]:
        flags: list[str] = []
        iod = float(metrics.get('interocular_distance', 0.0))
        width = float(metrics.get('face_bbox_width', 0.0))
        height = float(metrics.get('face_bbox_height', 0.0))
        frame_width = max(1.0, float(metrics.get('frame_width', 640.0)))
        frame_height = max(1.0, float(metrics.get('frame_height', 480.0)))
        min_iod = max(MIN_INTEROCULAR_DISTANCE_PX, frame_width * MIN_INTEROCULAR_DISTANCE_RATIO)
        min_width = max(MIN_FACE_BBOX_WIDTH_PX, frame_width * MIN_FACE_BBOX_WIDTH_RATIO)
        min_height = max(MIN_FACE_BBOX_HEIGHT_PX, frame_height * MIN_FACE_BBOX_HEIGHT_RATIO)
        if iod < min_iod:
            flags.append('FACE_TOO_SMALL_IOD')
        if width < min_width:
            flags.append('FACE_TOO_NARROW')
        if height < min_height:
            flags.append('FACE_TOO_SHORT')
        if not pose.success:
            flags.append('POSE_ESTIMATION_FAILED')
        else:
            if abs(pose.yaw_deg) > MAX_VALID_YAW_DEG:
                flags.append('YAW_OUT_OF_RANGE')
            if abs(pose.pitch_deg) > MAX_VALID_PITCH_DEG:
                flags.append('PITCH_OUT_OF_RANGE')
            if abs(pose.roll_deg) > MAX_VALID_ROLL_DEG:
                flags.append('ROLL_OUT_OF_RANGE')
            if not pose.valid:
                flags.append('POSE_LOW_CONFIDENCE')
        scale_score = min(_bounded_increasing(iod, min_iod * 0.75, min_iod * 2.0), _bounded_increasing(width, min_width * 0.75, min_width * 1.75), _bounded_increasing(height, min_height * 0.75, min_height * 1.75))
        geometry_score = float(0.6 * max(0.0, min(1.0, pose.confidence)) + 0.4 * scale_score)
        return (geometry_score, flags)

    def evaluate(self, *, metrics: Mapping[str, object], pose: HeadPoseEstimate, raw_rois: Mapping[str, np.ndarray]) -> tuple[ObservationQuality, dict[str, ROIQuality]]:
        geometry_score, flags = self._geometry_quality(metrics, pose)
        roi_reports: dict[str, ROIQuality] = {}
        for name in ROI_NAMES:
            if name not in raw_rois:
                report = ROIQuality(valid=False, score=0.0, flags=(f'MISSING_{name.upper()}',))
            else:
                report = self.evaluate_roi(raw_rois[name], name=name)
            roi_reports[name] = report
            flags.extend(report.flags)
        left_report = roi_reports['left_eye']
        right_report = roi_reports['right_eye']
        mouth_valid = roi_reports['mouth'].valid
        eye_score = min(left_report.score, right_report.score)
        average_roi_score = float(np.mean([report.score for report in roi_reports.values()]))
        score = float(0.45 * geometry_score + 0.35 * eye_score + 0.2 * average_roi_score)

        # Closed eyelids naturally reduce eye texture and contrast. Those texture
        # flags must not invalidate EAR/MAR state estimation, otherwise short
        # blinks disappear before the event detector can see them. FPGA input
        # validation remains strict and still uses the full ROI report.
        severe_suffixes = (
            '_EMPTY',
            '_INVALID_SHAPE',
            '_UNDEREXPOSED',
            '_OVEREXPOSED',
            '_DARK_CLIPPING',
            '_BRIGHT_CLIPPING',
        )
        state_eye_usable = all(
            not any(flag.endswith(severe_suffixes) for flag in report.flags)
            for report in (left_report, right_report)
        )
        eye_exposure_score = min(
            max(0.0, 1.0 - abs(left_report.mean_intensity - 127.5) / 127.5),
            max(0.0, 1.0 - abs(right_report.mean_intensity - 127.5) / 127.5),
        )
        eye_clipping_score = min(
            max(0.0, 1.0 - left_report.dark_fraction - left_report.bright_fraction),
            max(0.0, 1.0 - right_report.dark_fraction - right_report.bright_fraction),
        )
        state_score = float(
            0.75 * geometry_score
            + 0.15 * eye_exposure_score
            + 0.10 * eye_clipping_score
        )
        valid_for_state = bool(
            pose.valid
            and state_eye_usable
            and geometry_score >= MIN_STATE_OBSERVATION_QUALITY_SCORE
            and state_score >= MIN_STATE_OBSERVATION_QUALITY_SCORE
        )
        valid_for_fpga = bool(
            valid_for_state
            and mouth_valid
            and all(report.valid for report in roi_reports.values())
        )
        report = ObservationQuality(valid_for_state=valid_for_state, valid_for_fpga=valid_for_fpga, score=score, flags=tuple(sorted(set(flags))), pose_score=float(pose.confidence), geometry_score=geometry_score, roi_scores={name: roi_reports[name].score for name in ROI_NAMES})
        return (report, roi_reports)

# Observation pipeline
class AdaptiveObservationPipeline:

    def __init__(self) -> None:
        self.pose_estimator = HeadPoseEstimator()
        self.pose_smoother = PoseSmoother()
        self.normalizer = FaceNormalizer()
        self.quality_gate = ObservationQualityGate()
        self.calibrator = PassiveAutoCalibrator()

    def process(self, *, frame: np.ndarray, face_landmarks, timestamp: Optional[float]=None) -> AdaptiveObservation:
        if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
            raise ValueError('frame is empty')
        height, width = frame.shape[:2]
        metrics = calculate_face_metrics(face_landmarks, width, height, include_pose=False)
        pose = self.pose_estimator.estimate(metrics['landmarks_px'], width, height)
        pose = self.pose_smoother.update(pose, timestamp=timestamp)
        normalization = self.normalizer.normalize(frame, metrics)
        if normalization.valid:
            quality, _ = self.quality_gate.evaluate(metrics=metrics, pose=pose, raw_rois=normalization.raw_rois)
        else:
            quality = ObservationQuality(valid_for_state=False, valid_for_fpga=False, score=0.0, flags=normalization.flags, pose_score=pose.confidence, geometry_score=0.0, roi_scores={})
        try:
            calibration = self.calibrator.update(timestamp=timestamp, left_ear=metrics['left_ear'], right_ear=metrics['right_ear'], mar=metrics['mar'], pose_bin=pose.pose_bin, quality_score=quality.score, valid_observation=quality.valid_for_state)
        except (TypeError, ValueError, OverflowError) as exc:
            calibration = self.calibrator.reject_observation(timestamp=timestamp, pose_bin=pose.pose_bin, quality_score=quality.score, reason=f'CALIBRATOR_INPUT_REJECTED:{exc}')
        calibration_flags = () if not calibration.reason else (calibration.reason,)
        flags = tuple(sorted(set(normalization.flags + quality.flags + calibration_flags + (() if pose.valid else (pose.reason or 'POSE_INVALID',)))))
        calibration_metric_rejected = bool(calibration.reason.startswith('METRIC_REJECTED:') or calibration.reason.startswith('CALIBRATOR_INPUT_REJECTED:'))
        mouth_quality = float(quality.roi_scores.get('mouth', 0.0))
        ai_rois = normalization.ai_rois if normalization.valid and mouth_quality >= MOUTH_AI_MIN_ROI_QUALITY else {}
        return AdaptiveObservation(
            valid=bool(quality.valid_for_state and (not calibration_metric_rejected)),
            metrics=metrics,
            pose=pose,
            quality=quality,
            calibration=calibration,
            rois=normalization.fpga_rois if quality.valid_for_fpga else {},
            ai_rois=ai_rois,
            flags=flags,
        )
