from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import argparse
import csv
import json
import queue
import statistics
import sys
import time
import hashlib
from pathlib import Path

import cv2
import numpy as np

ROOT = _PROJECT_ROOT / 'code'
REPORTS = ROOT.parent / "artifacts" / "reports" / "system"
REPORT = REPORTS / "performance_summary.csv"
LOG = REPORTS / "logs" / "board_benchmark.json"
sys.path.insert(0, str(ROOT / "01_host"))

from app.host_app import FaceROI  # noqa: E402
from app.host_protocol import HostClient, MessageType, decode_json  # noqa: E402
sys.path.insert(0, str(ROOT / '04_system/final'))
from evidence import source_fingerprint, sha


RESULT_TYPES = {MessageType.APPLICATION_RESULT, MessageType.RESULT_INVALID, MessageType.FRAME_REJECTED}


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        raise ValueError("cannot compute percentile of no values")
    return float(np.percentile(np.asarray(values, dtype=np.float64), fraction * 100.0))


def wait_message(messages: queue.Queue, wanted: set[int], timeout: float, request_id: int | None = None,
                 frame_id: int | None = None):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            msg = messages.get(timeout=min(0.05, max(0.001, deadline - time.monotonic())))
        except queue.Empty:
            continue
        if msg.header.message_type not in wanted:
            continue
        if request_id is not None and msg.header.request_id != request_id:
            continue
        if frame_id is not None and msg.header.frame_id != frame_id:
            continue
        return msg
    raise TimeoutError(f"timeout waiting for types={sorted(int(x) for x in wanted)}")


class FrameSource:
    def __init__(self, mode: str, dataset_index: Path | None, camera_index: int):
        self.mode = mode
        self.dataset = []
        self.position = 0
        self.capture = None
        self.roi = None
        if mode == "dataset":
            if dataset_index is None:
                raise ValueError("--dataset-index is required for dataset mode")
            base = dataset_index.resolve().parent
            with dataset_index.open(newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    path = Path(row["path"])
                    self.dataset.append(path if path.is_absolute() else base / path)
            if not self.dataset:
                raise ValueError("dataset index has no samples")
        elif mode == "camera":
            self.capture = cv2.VideoCapture(camera_index)
            if not self.capture.isOpened():
                raise RuntimeError(f"camera {camera_index} unavailable")
            self.roi = FaceROI(64, 64, 0.2)

    def next(self) -> np.ndarray:
        self.captured_at = time.perf_counter()
        self.capture_timestamp_us = time.time_ns() // 1000
        if self.mode == "synthetic":
            return np.full((64, 64, 3), 127, dtype=np.uint8)
        if self.mode == "dataset":
            path = self.dataset[self.position % len(self.dataset)]
            self.position += 1
            image = cv2.imread(str(path), cv2.IMREAD_COLOR)
            if image is None:
                raise FileNotFoundError(path)
            return cv2.cvtColor(cv2.resize(image, (64, 64)), cv2.COLOR_BGR2RGB)
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            ok, frame = self.capture.read()
            if not ok:
                continue
            self.captured_at = time.perf_counter()
            self.capture_timestamp_us = time.time_ns() // 1000
            rgb, _ = self.roi.extract(frame)
            if rgb is not None and self.roi.last_quality.valid:
                return rgb
        raise TimeoutError("no face ROI captured within 5 seconds")

    def close(self) -> None:
        if self.capture is not None:
            self.capture.release()
        if self.roi is not None:
            self.roi.close()


def update_performance_report(result: dict) -> None:
    if result['scope'] != 'physical':
        return
    rows = []
    if REPORT.exists():
        with REPORT.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    replace = {
        ("fpga_job_p95", "physical_fpga"): {
            "metric": "fpga_job_p95", "scope": "physical_fpga", "value": f"{result['fpga_p95_ms']:.3f}",
            "unit": "ms", "must": "50", "target": "30",
            "status": "PASS" if result["fpga_p95_ms"] <= 50 else "FAIL", "evidence": str(LOG),
        },
        ("real_fpga_inference", "physical_fpga"): {
            "metric": "real_fpga_inference", "scope": "physical_fpga", "value": str(result["valid"]),
            "unit": "valid results", "must": "1", "target": "", "status": "PASS" if result["valid"] else "FAIL",
            "evidence": str(LOG),
        },
    }
    if result["mode"] == "camera":
        replace.update({
            ("valid_inference_rate", "physical_end_to_end"): {
                "metric": "valid_inference_rate", "scope": "physical_end_to_end",
                "value": f"{result['throughput']:.3f}", "unit": "inference/s", "must": "15", "target": "30",
                "status": "PASS" if result["throughput"] >= 15 else "FAIL", "evidence": str(LOG),
            },
            ("e2e_p95", "physical_end_to_end"): {
                "metric": "e2e_p95", "scope": "physical_end_to_end", "value": f"{result['e2e_p95_ms']:.3f}",
                "unit": "ms", "must": "200", "target": "120",
                "status": "PASS" if result["e2e_p95_ms"] <= 200 else "FAIL", "evidence": str(LOG),
            },
            ("stop_ack", "physical_end_to_end"): {
                "metric": "stop_ack", "scope": "physical_end_to_end", "value": f"{result['stop_ack_ms']:.3f}",
                "unit": "ms", "must": "100", "target": "", "status": "PASS" if result["stop_ack_ms"] <= 100 else "FAIL",
                "evidence": str(LOG),
            },
            ("graceful_stop", "physical_end_to_end"): {
                "metric": "graceful_stop", "scope": "physical_end_to_end", "value": f"{result['stop_complete_ms']:.3f}",
                "unit": "ms", "must": "2000", "target": "", "status": "PASS" if result["stop_complete_ms"] <= 2000 else "FAIL",
                "evidence": str(LOG),
            },
        })
    output = []
    for row in rows:
        key = (row["metric"], row["scope"])
        output.append(replace.pop(key, row))
    output.extend(replace.values())
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    with REPORT.open("w", newline="", encoding="utf-8") as f:
        fields = ["metric", "scope", "value", "unit", "must", "target", "status", "evidence"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader(); writer.writerows(output)


def run(args) -> dict:
    blob = args.config.read_bytes()
    if len(blob) < 12 or blob[:4] != b"QCFG":
        raise ValueError(f"invalid QCFG: {args.config}")
    config_version = int.from_bytes(blob[8:12], "little")
    messages: queue.Queue = queue.Queue()
    client = HostClient(args.host, args.port, max_payload=32768, connect_timeout=args.timeout,
                        heartbeat_s=0.5, missed_heartbeats_dead=10, on_message=messages.put)
    source = FrameSource(args.mode, args.dataset_index, args.camera_index)
    e2e, fpga = [], []
    valid = invalid = 0
    warmup = 0
    measured_started = None
    stop_ack_samples, stop_complete_samples = [], []
    try:
        client.start()
        if not client.wait_connected(args.timeout):
            raise TimeoutError("board connection timed out")
        config_request = client.send_binary(MessageType.CONFIG_SET, blob, config_version=config_version, priority=0)
        config_reply = wait_message(messages, {MessageType.CONFIG_RESPONSE}, args.timeout, request_id=config_request)
        config_body = decode_json(config_reply)
        if not config_body.get("accepted"):
            raise RuntimeError(f"board rejected config: {config_body}")
        start_request = client.send_json(MessageType.START_REQUEST, {"config_version": config_version}, priority=0)
        start_reply = wait_message(messages, {MessageType.START_ACCEPTED}, args.timeout, request_id=start_request)
        session = start_reply.header.session_id
        started = time.perf_counter()
        frame_id = 0
        deadline = None
        while (args.soak_seconds is not None and (deadline is None or time.perf_counter() < deadline)) or (args.soak_seconds is None and valid + invalid < args.frames):
            if measured_started is None and time.perf_counter() - started > args.warmup_timeout:
                raise TimeoutError('No VALID result before warmup deadline')
            frame_id += 1
            rgb = source.next()
            client.queue_visual(rgb.tobytes(), frame_id=frame_id, config_version=config_version,
                                width=64, height=64, channels=3, capture_timestamp_us=source.capture_timestamp_us)
            msg = wait_message(messages, RESULT_TYPES, args.timeout, frame_id=frame_id)
            elapsed_ms = (time.perf_counter() - source.captured_at) * 1000.0
            if msg.header.session_id != session or msg.header.config_version != config_version:
                raise RuntimeError('Result session/config correlation mismatch')
            body = decode_json(msg)
            if args.scope == 'physical' and body.get('fpga_latency_ms') is not None and body.get('timing_scope') != 'fpga_dma_job_wall':
                raise RuntimeError('Physical benchmark requires a REAL firmware wall-time result')
            if body.get('error', body.get('reason')) == 'WARMING_UP' and measured_started is None:
                warmup += 1
                continue
            if msg.header.message_type == MessageType.APPLICATION_RESULT and body.get("validity") == "VALID":
                if measured_started is None:
                    measured_started = source.captured_at
                    if args.soak_seconds is not None: deadline = measured_started + args.soak_seconds
                valid += 1
                e2e.append(elapsed_ms)
                if body.get("fpga_latency_ms") is not None:
                    fpga.append(float(body["fpga_latency_ms"]))
            else:
                invalid += 1
        run_seconds = time.perf_counter() - measured_started if measured_started is not None else 0
        for cycle in range(args.stop_cycles):
            if cycle:
                request = client.send_json(MessageType.START_REQUEST, {'config_version': config_version}, priority=0)
                wait_message(messages, {MessageType.START_ACCEPTED}, args.timeout, request_id=request)
            stop_sent = time.perf_counter()
            stop_request = client.send_json(MessageType.STOP_REQUEST, {}, priority=0)
            first_stop = wait_message(messages, {MessageType.STOP_ACCEPTED, MessageType.STOP_COMPLETED, MessageType.STOP_FAILED}, args.timeout,
                                      request_id=stop_request)
            if first_stop.header.message_type == MessageType.STOP_FAILED:
                raise RuntimeError('STOP failed')
            stop_ack_samples.append((time.perf_counter() - stop_sent) * 1000.0)
            if first_stop.header.message_type != MessageType.STOP_COMPLETED:
                wait_message(messages, {MessageType.STOP_COMPLETED}, args.timeout, request_id=stop_request)
            stop_complete_samples.append((time.perf_counter() - stop_sent) * 1000.0)
    finally:
        source.close()
        client.close()
    if not e2e or not fpga:
        raise RuntimeError("benchmark produced no valid results or FPGA latency values")
    return {
        "status": "COMPLETE", "scope": args.scope, "mode": args.mode, "host": args.host, "port": args.port,
        "source_sha256": source_fingerprint(), "config_sha256": hashlib.sha256(blob).hexdigest(),
        'hardware_artifacts': {str(path.relative_to(ROOT.parent)).replace('\\', '/'): sha(path) for path in (
            ROOT.parent/'fpga/builds/system_p8_idx32/zqnn_system_wrapper.bit',
            ROOT.parent/'fpga/builds/system_p8_idx32/zqnn_system.xsa',
            ROOT.parent/'artifacts/vitis/arm_ps_p8_idx32/zqnn_arm_ps/Debug/zqnn_arm_ps.elf') if path.is_file()},
        "warmup_results_excluded": warmup, "e2e_scope": 'capture completion through ROI and network to result',
        "stop_conditions": 'idle sessions after inference window', 'stop_samples': len(stop_ack_samples),
        'stop_ack_samples_ms': stop_ack_samples, 'stop_complete_samples_ms': stop_complete_samples,
        "config": str(args.config.resolve()), "config_version": config_version,
        "frames": frame_id, "valid": valid, "invalid": invalid, "measured_seconds": run_seconds,
        "throughput": valid / run_seconds, "e2e_mean_ms": statistics.fmean(e2e),
        "e2e_p50_ms": percentile(e2e, 0.5), "e2e_p95_ms": percentile(e2e, 0.95),
        "fpga_mean_ms": statistics.fmean(fpga), "fpga_p50_ms": percentile(fpga, 0.5),
        "fpga_p95_ms": percentile(fpga, 0.95), "stop_ack_ms": percentile(stop_ack_samples, .95),
        "stop_complete_ms": max(stop_complete_samples),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Headless physical-board latency/throughput benchmark")
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--config", type=Path, default=ROOT / "04_system/config/config_v1.qcfg")
    parser.add_argument("--frames", type=int, default=300)
    parser.add_argument("--mode", choices=["synthetic", "dataset", "camera"], default="synthetic")
    parser.add_argument("--dataset-index", type=Path)
    parser.add_argument("--camera-index", type=int, default=0)
    parser.add_argument("--timeout", type=float, default=5.0)
    parser.add_argument('--scope', choices=['physical', 'stub'], default='physical')
    parser.add_argument('--stop-cycles', type=int, default=20)
    parser.add_argument('--warmup-timeout', type=float, default=10.0)
    parser.add_argument("--soak-seconds", type=float,
                        help="Run for a duration instead of a frame count; >=3600 s in camera mode can clear soak")
    args = parser.parse_args()
    if args.frames <= 0 or args.stop_cycles < 20 or args.warmup_timeout <= 0 or (args.soak_seconds is not None and args.soak_seconds <= 0):
        raise SystemExit('frames/timeouts must be positive; at least 20 STOP cycles required')
    result = run(args)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    log = LOG if args.scope == 'physical' else LOG.with_name('stub_benchmark.json')
    log.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    update_performance_report(result)
    if args.soak_seconds is not None and args.scope == 'physical':
        soak_path = REPORTS / "soak_summary.json"
        previous = {}
        if soak_path.exists():
            try: previous = json.loads(soak_path.read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError): pass
        passed = args.mode == "camera" and result["measured_seconds"] >= 3600 and result["invalid"] == 0
        previous.update({
            "physical_board_status": "PASS" if passed else "FAIL",
            "physical_mode": args.mode,
            "physical_measured_seconds": result["measured_seconds"],
            "physical_frames": result["frames"],
            "physical_valid": result["valid"],
            "physical_invalid": result["invalid"],
            "physical_evidence": str(LOG),
        })
        soak_path.write_text(json.dumps(previous, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
