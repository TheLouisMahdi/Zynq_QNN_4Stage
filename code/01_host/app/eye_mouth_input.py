"""The training/runtime input contract for the small eye/mouth state network.

Three uint8 planes 64x64: R=eye pair, G=mouth, B=zero, in RGB wire order.
The earlier montage layout remains available for its staged candidate.
This helper is not connected to the LIVE camera yet (deployment stage 2).
"""
from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import cv2
import numpy as np

MONTAGE_LAYOUT = 'eyes_gray32_pair_top_mouth_rgb64x32_bottom_v1'
LAYOUT = 'eyes_gray64x64_R_mouth_gray64x64_G_zero_B_v2'
NORMALIZED_LAYOUT = 'independent_eye_mouth_clahe_planes_v3'
MIXED_LAYOUT = 'independent_eye_raw_mouth_clahe_planes_v4'
FOCUSED_LAYOUT = 'independent_eye_raw_mouth_center_contrast_planes_v5'
COLOR_LAYOUT = 'independent_eye_raw_mouth_gray_chroma_planes_v6'


def make_eye_mouth_input(left_rgb: np.ndarray, right_rgb: np.ndarray,
                         mouth_rgb: np.ndarray, layout: str = LAYOUT) -> np.ndarray:
    def check(image):
        if not isinstance(image, np.ndarray) or image.dtype != np.uint8 or image.size == 0:
            raise ValueError('ROI must be a nonempty uint8 image')
        if image.ndim not in (2, 3) or (image.ndim == 3 and image.shape[2] != 3):
            raise ValueError('ROI must be grayscale or RGB')
    eyes = []
    for roi in (left_rgb, right_rgb):
        check(roi)
        gray = cv2.cvtColor(roi, cv2.COLOR_RGB2GRAY) if roi.ndim == 3 else roi
        gray = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA)
        if layout == NORMALIZED_LAYOUT:
            gray = cv2.createCLAHE(clipLimit=2.0,tileGridSize=(4,4)).apply(gray)
        eyes.append(cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB))
    check(mouth_rgb)
    mouth = cv2.cvtColor(mouth_rgb, cv2.COLOR_GRAY2RGB) if mouth_rgb.ndim == 2 else mouth_rgb
    if layout == MONTAGE_LAYOUT:
        mouth = cv2.resize(mouth, (64, 32), interpolation=cv2.INTER_AREA)
        return np.ascontiguousarray(np.vstack((np.hstack(eyes), mouth)))
    if layout not in (LAYOUT,NORMALIZED_LAYOUT,MIXED_LAYOUT,FOCUSED_LAYOUT,COLOR_LAYOUT):
        raise ValueError('Unknown eye/mouth input layout')
    eye_plane = cv2.cvtColor(np.hstack(eyes), cv2.COLOR_RGB2GRAY)
    eye_plane = cv2.resize(eye_plane, (64,64), interpolation=cv2.INTER_AREA)
    mouth_plane = cv2.cvtColor(mouth, cv2.COLOR_RGB2GRAY)
    if layout in (NORMALIZED_LAYOUT,MIXED_LAYOUT,COLOR_LAYOUT):
        h,w=mouth_plane.shape
        mouth_plane=mouth_plane[int(.15*h):max(int(.85*h),int(.15*h)+1),int(.1*w):max(int(.9*w),int(.1*w)+1)]
    if layout==FOCUSED_LAYOUT:
        h,w=mouth_plane.shape
        mouth_plane=mouth_plane[int(.30*h):max(int(.75*h),int(.30*h)+1),int(.15*w):max(int(.85*w),int(.15*w)+1)]
    mouth_plane = cv2.resize(mouth_plane, (64,64), interpolation=cv2.INTER_AREA)
    if layout in (NORMALIZED_LAYOUT,MIXED_LAYOUT):
        mouth_plane=cv2.createCLAHE(clipLimit=2.0,tileGridSize=(4,4)).apply(mouth_plane)
    if layout==FOCUSED_LAYOUT:
        values=mouth_plane.astype(np.float32)
        mouth_plane=np.clip((values-float(values.mean()))*(48/max(float(values.std()),8.0))+128,0,255).astype(np.uint8)
    if layout==COLOR_LAYOUT:
        h,w=mouth.shape[:2]
        cropped=mouth[int(.15*h):max(int(.85*h),int(.15*h)+1),int(.1*w):max(int(.9*w),int(.1*w)+1)]
        cropped=cv2.resize(cropped,(64,64),interpolation=cv2.INTER_AREA).astype(np.float32)
        chroma=np.clip(128+2*(cropped[:,:,0]-cropped[:,:,1]),0,255).astype(np.uint8)
        return np.ascontiguousarray(np.stack((eye_plane,mouth_plane,chroma),axis=2))
    return np.ascontiguousarray(np.stack((eye_plane,mouth_plane,np.zeros((64,64),dtype=np.uint8)),axis=2))
