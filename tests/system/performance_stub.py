from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import argparse
import csv
import queue
import socket
import statistics
import subprocess
import shutil
import sys
import time
from pathlib import Path

ROOT = _PROJECT_ROOT / 'code'
HERE = Path(__file__).resolve().parent
WORKSPACE = ROOT.parent
BUILD = WORKSPACE / "artifacts" / "bin"
REPORT = WORKSPACE / "artifacts" / "reports" / "system" / "performance_summary.csv"
sys.path.insert(0, str(ROOT / "01_host"))

from app.host_protocol import HostClient, MessageType, decode_json  # noqa: E402


def percentile(values, p):
    if not values:
        return None
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((len(s) - 1) * p))))
    return s[idx]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def build_server():
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc:
        raise RuntimeError("gcc or cc is required")
    BUILD.mkdir(parents=True, exist_ok=True)
    out = BUILD / ("stub_server.exe" if sys.platform == "win32" else "stub_server")
    src = [
        ROOT / "02_arm_ps/src/network_protocol.c",
        ROOT / "02_arm_ps/src/accelerator_runtime.c",
        ROOT / "02_arm_ps/src/temporal.c",
        ROOT / "02_arm_ps/src/main.c",
        _PROJECT_ROOT / 'tests/arm/stage2_server.c',
    ]
    cmd = [cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-DZQNN_ACCEL_STUB=1", "-DZQNN_HOST_TEST=1", f"-I{ROOT/'02_arm_ps/include'}", *map(str, src), "-lm", "-o", str(out)]
    if sys.platform == "win32":
        cmd.append("-lws2_32")
    subprocess.run(cmd, check=True)
    return out


def wait_type(q: queue.Queue, wanted, frame_id=None, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            m = q.get(timeout=min(.05, max(.001, deadline - time.monotonic())))
        except queue.Empty:
            continue
        if m.header.message_type == wanted and (frame_id is None or m.header.frame_id == frame_id):
            return m
    raise TimeoutError(f"timeout waiting for {wanted} frame={frame_id}")


def run(frames: int):
    server_bin = build_server()
    port = free_port()
    server = subprocess.Popen([str(server_bin), str(port), "--fast-temporal"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    q = queue.Queue()
    try:
        ready = server.stdout.readline().strip()
        if ready != f"READY {port}":
            raise RuntimeError(ready)
        client = HostClient("127.0.0.1", port, max_payload=32768, heartbeat_s=.1, missed_heartbeats_dead=20, reconnect_backoff=(.05,), on_message=q.put)
        client.start()
        if not client.wait_connected(2):
            raise RuntimeError("client did not connect")
        req = client.send_json(MessageType.START_REQUEST, {"config_version": 1}, priority=0)
        started = wait_type(q, MessageType.START_ACCEPTED)
        if started.header.request_id != req:
            raise RuntimeError("START correlation mismatch")
        pixels = bytes([127]) * (64 * 64 * 3)
        lat = []
        valid = 0
        t0 = time.perf_counter()
        for frame_id in range(1, frames + 1):
            a = time.perf_counter()
            client.queue_visual(pixels, frame_id=frame_id, config_version=1, width=64, height=64, channels=3)
            m = wait_type(q, MessageType.APPLICATION_RESULT, frame_id=frame_id)
            body = decode_json(m)
            if body.get("validity") == "VALID":
                valid += 1
            lat.append((time.perf_counter() - a) * 1000.0)
        elapsed = time.perf_counter() - t0
        a = time.perf_counter()
        stop_req = client.send_json(MessageType.STOP_REQUEST, {}, priority=0)
        stopped = wait_type(q, MessageType.STOP_COMPLETED)
        stop_ms = (time.perf_counter() - a) * 1000.0
        if stopped.header.request_id != stop_req:
            raise RuntimeError("STOP correlation mismatch")
        client.close()
        return {
            "frames": frames,
            "valid": valid,
            "throughput": valid / elapsed if elapsed else 0.0,
            "p50_ms": percentile(lat, .50),
            "p95_ms": percentile(lat, .95),
            "max_ms": max(lat),
            "stop_ms": stop_ms,
            "mean_ms": statistics.fmean(lat),
        }
    finally:
        try:
            server.wait(timeout=2)
        except subprocess.TimeoutExpired:
            server.terminate(); server.wait(timeout=2)


def write_report(r):
    synthetic_rows = [
        ["valid_inference_rate", "synthetic_stage2_stub_tcp", f"{r['throughput']:.3f}", "inference/s", "15", "30", "PASS_SYNTHETIC" if r['throughput'] >= 15 else "FAIL_SYNTHETIC", "Local TCP + ARM stub; not FPGA acceptance"],
        ["e2e_p95", "synthetic_stage2_stub_tcp", f"{r['p95_ms']:.3f}", "ms", "200", "120", "PASS_SYNTHETIC" if r['p95_ms'] <= 200 else "FAIL_SYNTHETIC", "Host queue -> C stub -> temporal -> Host"],
        ["stop_ack", "synthetic_stage2_stub_tcp", f"{r['stop_ms']:.3f}", "ms", "100", "", "PASS_SYNTHETIC" if r['stop_ms'] <= 100 else "FAIL_SYNTHETIC", "No in-flight job at stop"],
    ]
    header = ["metric","scope","value","unit","must","target","status","evidence"]
    existing = {}
    if REPORT.exists():
        with REPORT.open(newline="", encoding="utf-8") as f:
            existing = {(row["metric"], row["scope"]): [row[x] for x in header] for row in csv.DictReader(f)}
    for row in synthetic_rows:
        existing[(row[0], row[1])] = row
    defaults = [
        ["fpga_job_p95", "physical_fpga", "", "ms", "50", "30", "BLOCKED", "Requires real FPGA measurement"],
        ["valid_inference_rate", "physical_end_to_end", "", "inference/s", "15", "30", "BLOCKED", "Requires live camera + board"],
        ["e2e_p95", "physical_end_to_end", "", "ms", "200", "120", "BLOCKED", "Requires live camera + board"],
    ]
    for row in defaults:
        existing.setdefault((row[0], row[1]), row)
    with REPORT.open("w", newline="") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(existing.values())


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--frames", type=int, default=120); args = ap.parse_args()
    r = run(max(1, args.frames)); write_report(r)
    print("synthetic stub performance:", r)


if __name__ == "__main__":
    main()
