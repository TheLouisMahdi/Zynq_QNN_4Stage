"""One-command optional webcam demo using downloaded pretrained CPU models."""

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '2')
import argparse
import json
import sys
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--camera', type=int, default=0, choices=range(10))
    parser.add_argument('--check-only', action='store_true', help='load/infer models without webcam access')
    parser.add_argument('--image', type=Path, help='process an existing image instead of opening a webcam')
    parser.add_argument('--output', type=Path, help='save the annotated --image result')
    args = parser.parse_args()
    if args.output and not args.image:
        parser.error('--output requires --image')
    try:
        import cv2
        import numpy as np
        from app.pretrained_eye_mouth import (PretrainedModels, RelativeOpening,
            EYES, MOUTH, crop_region, opening_ratios, ROOT)
        models = PretrainedModels()
        if args.check_only:
            report = models.check()
            output = ROOT / 'artifacts/reports/system/pretrained_models_smoke.json'
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(report, indent=2), encoding='utf-8')
            print(json.dumps(report, indent=2))
            return 0
        import mediapipe as mp
        if not hasattr(mp, 'solutions'):
            raise RuntimeError('This demo requires MediaPipe 0.10.9; install requirements_pretrained.txt')
        mesh = mp.solutions.face_mesh.FaceMesh(static_image_mode=bool(args.image),
            max_num_faces=2, refine_landmarks=False, min_detection_confidence=0.6,
            min_tracking_confidence=0.6)
        calibration = RelativeOpening()
        cap = None
        missing_since = None
        title = 'Pretrained eye/mouth - LAPTOP CPU - Q or Esc to close'
        print('Backend: LAPTOP CPU. No JTAG, LAN, FPGA programming, or FPGA speedup measurement.')
        print('C: hold both eyes and lips closed for 12 valid frames. O: hold eyes/mouth open. R: reset.')
        try:
            if not args.image:
                cap = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW if os.name == 'nt' else cv2.CAP_ANY)
                if not cap.isOpened():
                    raise RuntimeError('Cannot open webcam; close other camera apps and check permissions/index')
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            while True:
                frame = cv2.imread(str(args.image)) if args.image else cap.read()[1]
                if frame is None:
                    raise RuntimeError('Camera/image read failed; no previous result is reused')
                start = time.perf_counter()
                observation = mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                lines = ['LAPTOP CPU / pretrained models / NOT FPGA results']
                valid = False
                if observation.multi_face_landmarks and len(observation.multi_face_landmarks) == 1:
                    h, w = frame.shape[:2]
                    points = np.asarray([(p.x * w, p.y * h) for p in observation.multi_face_landmarks[0].landmark])
                    try:
                        ratios = opening_ratios(points)
                        entries = list(EYES.items()) + [('Mouth', MOUTH)]
                        regions = [crop_region(frame, points, indexes, mouth=name == 'Mouth')
                                   for name, indexes in entries]
                        probabilities = [models.probability_open('mouth' if name == 'Mouth' else 'eye', roi)
                                         for (name, _), (roi, _) in zip(entries, regions)]
                        percentages = calibration.update(ratios)
                        for (name, _), (_, box), p, percent in zip(entries, regions, probabilities, percentages):
                            state = 'OPEN' if p >= 0.55 else 'CLOSED' if p <= 0.45 else 'UNCERTAIN'
                            opening = f'{percent:.0f}%' if percent is not None else 'not calibrated'
                            lines.append(f'{name}: {state} | P(open)={p:.2f} | opening={opening}')
                            cv2.rectangle(frame, box[:2], box[2:], (0, 220, 0), 1)
                        valid = True
                    except ValueError as exc:
                        lines.append(f'UNKNOWN: {exc}')
                else:
                    lines.append('UNKNOWN: need exactly one visible face')
                if valid:
                    missing_since = None
                else:
                    # Require contiguous valid calibration observations.
                    calibration.samples.clear()
                    missing_since = missing_since or time.monotonic()
                    if time.monotonic() - missing_since > 2:
                        calibration.reset()
                if calibration.pending:
                    lines.append(f'Capturing {calibration.pending}: {len(calibration.samples)}/12')
                lines += ['C=closed reference | O=open reference | R=reset | Q=quit',
                          'Opening % is relative geometry, not confidence or accuracy.',
                          f'CPU frame processing: {(time.perf_counter()-start)*1000:.1f} ms']
                # Reserve a panel above the image so model labels remain readable.
                panel = np.zeros((len(lines) * 25 + 10, frame.shape[1], 3), np.uint8)
                for i, line in enumerate(lines):
                    cv2.putText(panel, line, (8, 23 + 25*i), cv2.FONT_HERSHEY_SIMPLEX, 0.43, (255,255,255), 1)
                rendered = np.vstack([panel, frame])
                if args.image:
                    if args.output:
                        args.output.parent.mkdir(parents=True, exist_ok=True)
                        if not cv2.imwrite(str(args.output), rendered):
                            raise RuntimeError('Cannot save annotated output')
                    print('\n'.join(lines))
                    break
                cv2.imshow(title, rendered)
                key = cv2.waitKey(1) & 0xff
                if key in (ord('q'), 27) or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                    break
                if key == ord('r'):
                    calibration.reset()
                elif key in (ord('c'), ord('o')) and valid:
                    calibration.begin('closed' if key == ord('c') else 'open')
        finally:
            if cap is not None:
                cap.release()
            mesh.close()
            if not args.image:
                cv2.destroyAllWindows()
        return 0
    except (ImportError, OSError, ValueError, RuntimeError) as exc:
        print(f'Demo stopped: {exc}', file=sys.stderr)
        print('Setup: python -m pip install -r code/01_host/requirements_pretrained.txt', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
