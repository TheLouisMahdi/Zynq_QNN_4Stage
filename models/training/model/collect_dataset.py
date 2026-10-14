from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import argparse
import csv
import json
import os
import queue
import tempfile
import time
from pathlib import Path

import cv2

from app.vision_pipeline import CameraWorker, FaceROI
from model.model_pipeline import CLASSES


DEFAULT_FIELDS = [
    "path", "label", "subject", "source_video", "source_frame",
    "capture_timestamp_us", "quality_score", "quality_flags",
]


def atomic_png(path: Path, rgb) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    ok, encoded = cv2.imencode(".png", bgr)
    if not ok:
        raise RuntimeError(f"could not encode {path.name}")
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".tmp", dir=str(path.parent))
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded.tobytes())
            handle.flush(); os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def append_index(index_path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    fields = DEFAULT_FIELDS
    exists = index_path.exists() and index_path.stat().st_size > 0
    if exists:
        with index_path.open(newline="", encoding="utf-8") as f:
            fields = list(csv.DictReader(f).fieldnames or [])
        required = {"path", "label", "subject"}
        if not required.issubset(fields):
            raise ValueError(f"existing index lacks columns: {sorted(required - set(fields))}")
    with index_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if not exists: writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in fields})


def collect(args) -> dict:
    config_path = args.config.resolve()
    config = json.loads(config_path.read_text(encoding="utf-8"))
    camera_config = dict(config["camera"])
    if args.source is not None:
        camera_config["source"] = args.source
    output = args.output.resolve()
    images = output / "images" / args.subject / str(args.label)
    index_path = output / "dataset_index.csv"
    camera = CameraWorker(camera_config)
    roi = FaceROI(camera_config["roi_width"], camera_config["roi_height"],
                  camera_config["face_margin"], config.get("vision_quality"))
    rows = []
    rejected_no_face = rejected_quality = 0
    last_saved = float("-inf")
    started = time.monotonic()
    camera.start()
    try:
        while len(rows) < args.samples and time.monotonic() - started < args.timeout:
            try:
                frame, timestamp_us = camera.latest.get(timeout=0.25)
            except queue.Empty:
                if camera.thread and not camera.thread.is_alive() and camera.error:
                    raise RuntimeError(camera.error)
                continue
            now = time.monotonic()
            if now - last_saved < args.interval:
                continue
            rgb, _geometry = roi.extract(frame)
            if rgb is None:
                rejected_no_face += 1
                continue
            quality = roi.last_quality
            if not quality.valid and not args.allow_low_quality:
                rejected_quality += 1
                continue
            sample_number = len(rows)
            name = f"{args.subject}_c{args.label}_{timestamp_us}_{sample_number:06d}.png"
            target = images / name
            atomic_png(target, rgb)
            rows.append({
                "path": target.relative_to(output).as_posix(),
                "label": args.label,
                "subject": args.subject,
                "source_video": f"camera:{camera.source}",
                "source_frame": sample_number,
                "capture_timestamp_us": timestamp_us,
                "quality_score": f"{quality.score:.6f}",
                "quality_flags": "|".join(quality.flags),
            })
            last_saved = now
    finally:
        camera.close(); roi.close()
    append_index(index_path, rows)
    result = {
        "status": "COMPLETE" if len(rows) == args.samples else "PARTIAL",
        "subject": args.subject, "label": args.label, "class_name": CLASSES[args.label],
        "requested_samples": args.samples, "saved_samples": len(rows),
        "rejected_no_face": rejected_no_face, "rejected_quality": rejected_quality,
        "camera_source": str(camera.source), "camera_backend": camera.backend_name,
        "camera_reconnects": camera.reconnect_count, "camera_error": camera.error,
        "elapsed_seconds": time.monotonic() - started, "index": str(index_path),
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "last_collection_report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect quality-gated 64x64 face samples using the deployed preprocessing")
    parser.add_argument("--subject", required=True)
    parser.add_argument("--label", type=int, choices=range(len(CLASSES)), required=True,
                        help="0=alert, 1=low_vigilant, 2=drowsy")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--config", type=Path,
                        default=_PROJECT_ROOT / "code/01_host/config/project_config.json")
    parser.add_argument("--source", help="camera index, video path, HTTP URL, or RTSP URL")
    parser.add_argument("--samples", type=int, default=300)
    parser.add_argument("--interval", type=float, default=0.2)
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--allow-low-quality", action="store_true")
    args = parser.parse_args()
    if args.samples <= 0 or args.interval < 0 or args.timeout <= 0:
        raise SystemExit("samples/timeout must be positive and interval non-negative")
    print(json.dumps(collect(args), indent=2))


if __name__ == "__main__":
    main()
