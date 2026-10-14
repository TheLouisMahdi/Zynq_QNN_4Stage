from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import argparse
import json
import queue
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = _PROJECT_ROOT / 'code'
HERE = Path(__file__).resolve().parent
REPORT = ROOT.parent / "artifacts" / "reports" / "system" / "soak_summary.json"
sys.path.insert(0, str(ROOT / "01_host"))
from app.host_protocol import HostClient, MessageType, decode_json  # noqa: E402
from performance_stub import build_server, free_port, wait_type  # noqa: E402


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seconds", type=float, default=5.0); args = ap.parse_args()
    duration = max(.5, args.seconds)
    server_bin = build_server(); port = free_port(); q = queue.Queue()
    server = subprocess.Popen([str(server_bin), str(port), "--fast-temporal"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    frames = valid = mismatch = 0; errors = []
    started_at = time.perf_counter()
    try:
        if server.stdout.readline().strip() != f"READY {port}": raise RuntimeError("server startup failed")
        client = HostClient("127.0.0.1", port, max_payload=32768, heartbeat_s=.1, missed_heartbeats_dead=20, reconnect_backoff=(.05,), on_message=q.put)
        client.start(); assert client.wait_connected(2)
        client.send_json(MessageType.START_REQUEST, {"config_version":1}, priority=0)
        wait_type(q, MessageType.START_ACCEPTED)
        sid = client._session_id
        pixels = bytes([91]) * (64*64*3)
        deadline = time.perf_counter() + duration
        while time.perf_counter() < deadline:
            frames += 1
            client.queue_visual(pixels, frame_id=frames, config_version=1, width=64, height=64, channels=3)
            m = wait_type(q, MessageType.APPLICATION_RESULT, frame_id=frames, timeout=2)
            body = decode_json(m)
            if m.header.session_id != sid or m.header.frame_id != frames: mismatch += 1
            if body.get("validity") == "VALID": valid += 1
        client.send_json(MessageType.STOP_REQUEST, {}, priority=0); wait_type(q, MessageType.STOP_COMPLETED); client.close()
    except Exception as exc:
        errors.append(repr(exc))
    finally:
        try: server.wait(timeout=2)
        except subprocess.TimeoutExpired: server.terminate(); server.wait(timeout=2)
    measured = time.perf_counter() - started_at
    required = 3600
    status = "PASS_SMOKE" if not errors and mismatch == 0 and valid == frames else "FAIL_SMOKE"
    if duration >= required and status == "PASS_SMOKE": status = "PASS_SOFTWARE_60MIN"
    physical = {"physical_board_status": "BLOCKED"}
    if REPORT.exists():
        try:
            previous = json.loads(REPORT.read_text(encoding="utf-8"))
            physical = {key: value for key, value in previous.items() if key.startswith("physical_")}
            physical.setdefault("physical_board_status", "BLOCKED")
        except (OSError, ValueError, TypeError):
            pass
    data = {"status":status,"scope":"synthetic_stage2_stub_tcp","required_seconds":required,"requested_seconds":duration,"measured_seconds":measured,"frames":frames,"valid":valid,"correlation_mismatch":mismatch,"errors":errors, **physical}
    REPORT.write_text(json.dumps(data, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(data, indent=2))
    if errors or mismatch or valid != frames: raise SystemExit(1)

if __name__ == "__main__": main()
