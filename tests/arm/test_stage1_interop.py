#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOST_DIR = _PROJECT_ROOT / "code/01_host"
QCFG = _PROJECT_ROOT / "code/04_system" / "config" / "config_v1.qcfg"
BUILD_DIR = _PROJECT_ROOT / "artifacts" / "bin"
sys.path.insert(0, str(HOST_DIR))

from app.host_protocol import HostClient, MessageType, decode_json  # noqa: E402


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def wait_for(messages, predicate, timeout: float = 2.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        for message in list(messages):
            if predicate(message):
                return message
        time.sleep(0.005)
    raise AssertionError("timed out waiting for protocol message")


def main() -> None:
    port = free_port()
    server_name = "stage2_server.exe" if sys.platform == "win32" else "stage2_server"
    server = subprocess.Popen(
        [str(BUILD_DIR / server_name), str(port)],
        cwd=HERE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    client = None
    try:
        line = server.stdout.readline().strip()
        assert line == f"READY {port}", line

        messages = []
        client = HostClient(
            "127.0.0.1",
            port,
            heartbeat_s=0.1,
            missed_heartbeats_dead=10,
            reconnect_backoff=(0.05,),
            on_message=messages.append,
        )
        peer_session = 0x12345678
        client.set_session(peer_session)
        client.start()
        assert client.wait_connected(2.0)

        config_request = client.send_binary(
            MessageType.CONFIG_SET, QCFG.read_bytes(), config_version=1, priority=0
        )
        configured = wait_for(
            messages,
            lambda m: m.header.message_type == MessageType.CONFIG_RESPONSE
            and m.header.request_id == config_request,
        )
        assert decode_json(configured)["accepted"] is True

        pixels = bytes([255]) * (64 * 64 * 3)
        previous_session = 0
        for _ in range(10):
            start_request = client.send_json(MessageType.START_REQUEST, {"config_version": 1}, priority=0)
            accepted = wait_for(
                messages, lambda m: m.header.message_type == MessageType.START_ACCEPTED
                and m.header.request_id == start_request,
            )
            official_session = accepted.header.session_id
            assert official_session and official_session not in (peer_session, previous_session)
            assert decode_json(accepted)["session_id"] == official_session

            client.queue_visual(
                pixels, frame_id=1, config_version=1, width=64, height=64, channels=3,
            )
            result = wait_for(
                messages,
                lambda m: m.header.session_id == official_session and m.header.frame_id == 1
                and m.header.message_type in (MessageType.APPLICATION_RESULT, MessageType.RESULT_INVALID),
            )
            body = decode_json(result)
            # Preserve production warm-up: every fresh session first returns its raw inference.
            assert body["validity"] != "VALID" and body["error"] == "WARMING_UP"
            assert body["logits"] == [-48, 16, 96]
            assert result.header.config_version == 1

            stop_request = client.send_json(MessageType.STOP_REQUEST, {}, priority=0)
            stopped = wait_for(
                messages, lambda m: m.header.message_type == MessageType.STOP_COMPLETED
                and m.header.request_id == stop_request and m.header.session_id == official_session,
            )
            assert stopped.header.config_version == 1
            previous_session = official_session
        print("Stage1 HostClient <-> Stage2 C TCP: 10 sessions with inference, one CONFIG_SET: PASS")
    finally:
        if client is not None:
            client.close()
        try:
            server.wait(timeout=2)
        except subprocess.TimeoutExpired:
            server.terminate()
            server.wait(timeout=2)
        if server.returncode not in (0, None):
            output = server.stdout.read() if server.stdout else ""
            raise SystemExit(f"POSIX Stage2 server failed ({server.returncode}): {output}")


if __name__ == "__main__":
    main()
