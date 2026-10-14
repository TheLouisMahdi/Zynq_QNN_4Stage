from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

import cv2

from app.host_app import FaceROI
from model.model_pipeline import CLASSES


def load_video_manifest(path: Path) -> list[dict]:
    path = path.resolve()
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    required = {"path", "label", "subject"}
    if rows and not required.issubset(rows[0]):
        raise ValueError(f"video manifest requires columns: {sorted(required)}")
    if not rows:
        raise ValueError("video manifest is empty")
    result = []
    for row in rows:
        video = Path(row["path"])
        if not video.is_absolute():
            video = path.parent / video
        label = int(row["label"])
        subject = str(row["subject"]).strip()
        if label not in range(len(CLASSES)):
            raise ValueError(f"invalid label {label}: {video}")
        if not subject:
            raise ValueError(f"empty subject: {video}")
        if not video.is_file():
            raise FileNotFoundError(video)
        result.append({"path": video.resolve(), "label": label, "subject": subject})
    return result


def extract_dataset(video_manifest: Path, output_dir: Path, sample_fps: float,
                    require_face: bool = True, require_quality: bool = True,
                    jpeg_quality: int = 95) -> Path:
    if sample_fps <= 0:
        raise ValueError("sample_fps must be positive")
    rows = load_video_manifest(video_manifest)
    output_dir = output_dir.resolve()
    images_dir = output_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    roi = FaceROI(64, 64, 0.2)
    index_rows = []
    video_stats = []
    used_names: set[str] = set()

    for item in rows:
        cap = cv2.VideoCapture(str(item["path"]))
        if not cap.isOpened():
            raise RuntimeError(f"cannot open video: {item['path']}")
        source_fps = float(cap.get(cv2.CAP_PROP_FPS))
        if source_fps <= 0:
            source_fps = 30.0
        step = max(1, int(round(source_fps / sample_fps)))
        read_count = saved_count = rejected_count = quality_rejected_count = 0
        source_key = hashlib.sha1(str(item["path"]).encode("utf-8")).hexdigest()[:10]
        try:
            frame_index = 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                read_count += 1
                if frame_index % step:
                    frame_index += 1
                    continue
                rgb, _geometry = roi.extract(frame)
                if rgb is None:
                    rejected_count += 1
                    if require_face:
                        frame_index += 1
                        continue
                    rgb = cv2.cvtColor(cv2.resize(frame, (64, 64)), cv2.COLOR_BGR2RGB)
                    quality = roi.quality_gate.evaluate(rgb)
                else:
                    quality = roi.last_quality
                if require_quality and not quality.valid:
                    quality_rejected_count += 1
                    frame_index += 1
                    continue
                name = f"s{item['subject']}_c{item['label']}_{source_key}_{frame_index:08d}.jpg"
                if name in used_names:
                    raise RuntimeError(f"generated duplicate name: {name}")
                used_names.add(name)
                target = images_dir / name
                bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
                if not cv2.imwrite(str(target), bgr, [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality]):
                    raise OSError(f"failed to write {target}")
                index_rows.append({
                    "path": target.relative_to(output_dir).as_posix(),
                    "label": item["label"],
                    "subject": item["subject"],
                    "source_video": str(item["path"]),
                    "source_frame": frame_index,
                })
                saved_count += 1
                frame_index += 1
        finally:
            cap.release()
        video_stats.append({
            "path": str(item["path"]), "subject": item["subject"], "label": item["label"],
            "source_fps": source_fps, "sampling_step": step, "frames_read": read_count,
            "frames_saved": saved_count, "sampled_frames_without_face": rejected_count,
            "sampled_frames_rejected_by_quality": quality_rejected_count,
        })

    roi.close()
    if not index_rows:
        raise RuntimeError("no frames were extracted")
    index_path = output_dir / "dataset_index.csv"
    with index_path.open("w", newline="", encoding="utf-8") as f:
        fields = ["path", "label", "subject", "source_video", "source_frame"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader(); writer.writerows(index_rows)
    counts = Counter(int(row["label"]) for row in index_rows)
    subjects = sorted({str(row["subject"]) for row in index_rows})
    report = {
        "status": "COMPLETE",
        "video_manifest": str(video_manifest.resolve()),
        "sample_fps_requested": sample_fps,
        "face_required": require_face,
        "quality_required": require_quality,
        "samples": len(index_rows),
        "subjects": subjects,
        "class_counts": {CLASSES[i]: counts[i] for i in range(len(CLASSES))},
        "videos": video_stats,
    }
    (output_dir / "extraction_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return index_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a reproducible subject-labelled image index from videos")
    parser.add_argument("video_manifest", type=Path,
                        help="CSV with path,label,subject; labels: 0=alert, 1=low_vigilant, 2=drowsy")
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--sample-fps", type=float, default=2.0)
    parser.add_argument("--allow-full-frame", action="store_true",
                        help="Keep resized full frames when a face is not detected")
    parser.add_argument("--allow-low-quality", action="store_true",
                        help="Keep samples that fail blur/exposure/contrast quality checks")
    parser.add_argument("--jpeg-quality", type=int, default=95)
    args = parser.parse_args()
    if not 1 <= args.jpeg_quality <= 100:
        raise SystemExit("jpeg quality must be in [1, 100]")
    output = extract_dataset(args.video_manifest, args.output_dir, args.sample_fps,
                             require_face=not args.allow_full_frame,
                             require_quality=not args.allow_low_quality,
                             jpeg_quality=args.jpeg_quality)
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
