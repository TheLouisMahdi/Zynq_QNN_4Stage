from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import json
import queue
import socket
import struct
import threading
import time
import zlib
from dataclasses import dataclass
from enum import IntEnum
from typing import Callable, Optional

MAGIC = b"ZQNN"
VERSION_MAJOR = 1
VERSION_MINOR = 0
HEADER_SIZE = 64
HEADER = struct.Struct("!4sBBHHHIQQQQQII")
assert HEADER.size == HEADER_SIZE

# Stage-1 protocol numbering. These values are deliberately centralized here so
# the ARM stage can mirror them exactly. The project sources define message names
# but do not assign numeric IDs.
class MessageType(IntEnum):
    HELLO = 0x0001
    HELLO_ACK = 0x0002
    HEARTBEAT = 0x0003
    HEARTBEAT_ACK = 0x0004
    FLOW_CONTROL = 0x0005
    PROTOCOL_ERROR = 0x0006
    GOODBYE = 0x0007

    START_REQUEST = 0x0101
    START_ACCEPTED = 0x0102
    START_REJECTED = 0x0103
    STOP_REQUEST = 0x0104
    STOP_ACCEPTED = 0x0105
    STOP_COMPLETED = 0x0106
    STOP_FAILED = 0x0107
    SESSION_STATE = 0x0108
    CONFIG_QUERY = 0x0110
    CONFIG_SET = 0x0111
    CONFIG_RESPONSE = 0x0112

    VISUAL_SAMPLE = 0x0201
    FRAME_REJECTED = 0x0202
    APPLICATION_RESULT = 0x0203
    RESULT_INVALID = 0x0204

    PERFORMANCE_REPORT = 0x0301
    HEALTH_STATUS = 0x0302
    WARNING_EVENT = 0x0303
    ERROR_EVENT = 0x0304


class ProtocolError(ValueError):
    pass


@dataclass(frozen=True)
class Header:
    message_type: int
    payload_length: int = 0
    flags: int = 0
    sequence_number: int = 0
    request_id: int = 0
    session_id: int = 0
    frame_id: int = 0
    timestamp_us: int = 0
    config_version: int = 0
    payload_crc32: int = 0
    version_major: int = VERSION_MAJOR
    version_minor: int = VERSION_MINOR

    def pack(self) -> bytes:
        return HEADER.pack(
            MAGIC,
            self.version_major,
            self.version_minor,
            HEADER_SIZE,
            int(self.message_type),
            self.flags,
            self.payload_length,
            self.sequence_number,
            self.request_id,
            self.session_id,
            self.frame_id,
            self.timestamp_us,
            self.config_version,
            self.payload_crc32,
        )

    @classmethod
    def unpack(cls, raw: bytes, max_payload: int) -> "Header":
        if len(raw) != HEADER_SIZE:
            raise ProtocolError("header must be exactly 64 bytes")
        fields = HEADER.unpack(raw)
        if fields[0] != MAGIC:
            raise ProtocolError("bad magic")
        if fields[1] != VERSION_MAJOR or fields[2] != VERSION_MINOR:
            raise ProtocolError("unsupported protocol version")
        if fields[3] != HEADER_SIZE:
            raise ProtocolError("unsupported header length")
        payload_length = fields[6]
        if payload_length > max_payload:
            raise ProtocolError(f"payload too large: {payload_length} > {max_payload}")
        return cls(
            message_type=fields[4],
            flags=fields[5],
            payload_length=payload_length,
            sequence_number=fields[7],
            request_id=fields[8],
            session_id=fields[9],
            frame_id=fields[10],
            timestamp_us=fields[11],
            config_version=fields[12],
            payload_crc32=fields[13],
            version_major=fields[1],
            version_minor=fields[2],
        )


@dataclass(frozen=True)
class Message:
    header: Header
    payload: bytes


def now_us() -> int:
    return time.time_ns() // 1000


def encode_message(header: Header, payload: bytes = b"") -> bytes:
    crc = zlib.crc32(payload) & 0xFFFFFFFF
    h = Header(**{**header.__dict__, "payload_length": len(payload), "payload_crc32": crc})
    return h.pack() + payload


def encode_json(header: Header, body: dict) -> bytes:
    return encode_message(header, json.dumps(body, separators=(",", ":")).encode("utf-8"))


def decode_json(message: Message) -> dict:
    try:
        value = json.loads(message.payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError("invalid JSON payload") from exc
    if not isinstance(value, dict):
        raise ProtocolError("JSON payload must be an object")
    return value


class MessageParser:
    def __init__(self, max_payload: int):
        self.max_payload = max_payload
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list[Message]:
        self._buffer.extend(data)
        out: list[Message] = []
        while len(self._buffer) >= HEADER_SIZE:
            header = Header.unpack(bytes(self._buffer[:HEADER_SIZE]), self.max_payload)
            total = HEADER_SIZE + header.payload_length
            if len(self._buffer) < total:
                break
            payload = bytes(self._buffer[HEADER_SIZE:total])
            del self._buffer[:total]
            if (zlib.crc32(payload) & 0xFFFFFFFF) != header.payload_crc32:
                raise ProtocolError("payload CRC32 mismatch")
            out.append(Message(header, payload))
        return out


# Versioned binary metadata for VISUAL_SAMPLE. The source documents specify the
# logical fields but not their packed byte layout. This explicit v1 layout is a
# Stage-1 freeze candidate and must be mirrored verbatim in Stage 2.
VISUAL_META = struct.Struct("!HHHHBBBBB3xHHHHII")
VISUAL_META_VERSION = 1
VISUAL_META_SIZE = VISUAL_META.size
assert VISUAL_META_SIZE == 32

class PixelFormat(IntEnum):
    RGB_U8 = 1

class TensorLayout(IntEnum):
    HWC = 1

class RoiType(IntEnum):
    FULL_FACE = 1

class QualityStatus(IntEnum):
    VALID = 1


def encode_visual_payload(
    pixels: bytes,
    *,
    width: int,
    height: int,
    channels: int,
    roi_geometry: tuple[int, int, int, int] = (0, 0, 0, 0),
    pixel_format: int = PixelFormat.RGB_U8,
    layout: int = TensorLayout.HWC,
    roi_type: int = RoiType.FULL_FACE,
    quality: int = QualityStatus.VALID,
) -> bytes:
    expected = width * height * channels
    if len(pixels) != expected:
        raise ProtocolError(f"pixel payload is {len(pixels)} bytes, expected {expected}")
    x, y, w, h = roi_geometry
    meta = VISUAL_META.pack(
        VISUAL_META_VERSION, VISUAL_META_SIZE, width, height, channels,
        int(pixel_format), int(layout), int(roi_type), int(quality),
        x, y, w, h, len(pixels), 0,
    )
    return meta + pixels


def decode_visual_payload(payload: bytes) -> tuple[dict, bytes]:
    if len(payload) < VISUAL_META_SIZE:
        raise ProtocolError("visual payload too short")
    fields = VISUAL_META.unpack(payload[:VISUAL_META_SIZE])
    if fields[0] != VISUAL_META_VERSION or fields[1] != VISUAL_META_SIZE:
        raise ProtocolError("unsupported visual metadata version")
    pixel_bytes = fields[13]
    pixels = payload[VISUAL_META_SIZE:]
    if len(pixels) != pixel_bytes:
        raise ProtocolError("visual pixel length mismatch")
    meta = {
        "version": fields[0], "width": fields[2], "height": fields[3],
        "channels": fields[4], "pixel_format": fields[5], "layout": fields[6],
        "roi_type": fields[7], "quality": fields[8],
        "roi_geometry": tuple(fields[9:13]), "pixel_bytes": pixel_bytes,
    }
    return meta, pixels


class HostClient:
    """Persistent bidirectional TCP client with priority control and Latest-Frame-Wins."""

    def __init__(
        self,
        host: str,
        port: int,
        *,
        max_payload: int = 1 << 20,
        connect_timeout: float = 5.0,
        send_timeout: float = 2.0,
        heartbeat_s: float = 1.0,
        missed_heartbeats_dead: int = 3,
        reconnect_backoff: tuple[float, ...] = (0.5, 1.0, 2.0, 4.0, 5.0),
        on_message: Optional[Callable[[Message], None]] = None,
        on_state: Optional[Callable[[str], None]] = None,
    ):
        self.host, self.port = host, port
        self.max_payload = max_payload
        if max_payload <= 0 or connect_timeout <= 0 or send_timeout <= 0 or heartbeat_s <= 0:
            raise ValueError("payload limit and network timeouts must be positive")
        if missed_heartbeats_dead <= 0 or not reconnect_backoff:
            raise ValueError("heartbeat count and reconnect backoff must be positive")
        self.connect_timeout = connect_timeout
        self.send_timeout = send_timeout
        self.heartbeat_s = heartbeat_s
        self.dead_after_s = heartbeat_s * missed_heartbeats_dead
        self.reconnect_backoff = reconnect_backoff
        self.on_message = on_message or (lambda _: None)
        self.on_state = on_state or (lambda _: None)
        self._stop = threading.Event()
        self._connected = threading.Event()
        self._manager: Optional[threading.Thread] = None
        self._sock: Optional[socket.socket] = None
        self._send_lock = threading.Lock()
        self._outbound_lock = threading.Lock()
        self._control: queue.PriorityQueue[tuple[int, int, bytes]] = queue.PriorityQueue(maxsize=128)
        self._latest_frame: Optional[bytes] = None
        self._frame_lock = threading.Lock()
        self._credit_lock = threading.Lock()
        self._credits = 0
        self._max_inflight = 0
        self._sequence = 0
        self._request = 0
        self._session_id = 0
        self._start_request = 0
        self._last_rx = 0.0

    @property
    def connected(self) -> bool:
        return self._connected.is_set()

    def next_request_id(self) -> int:
        with self._send_lock:
            self._request += 1
            return self._request

    def start(self) -> None:
        if self._manager and self._manager.is_alive():
            return
        self._stop.clear()
        self._manager = threading.Thread(target=self._run, name="host-network", daemon=True)
        self._manager.start()

    def close(self) -> None:
        self._stop.set()
        if self.connected:
            try:
                self.send_json(MessageType.GOODBYE, {}, priority=0)
                time.sleep(0.02)
            except Exception:
                pass
        self._close_socket()
        if self._manager:
            self._manager.join(timeout=2.0)

    def wait_connected(self, timeout: float = 5.0) -> bool:
        return self._connected.wait(timeout)

    def request_reconnect(self) -> None:
        """Wake the manager by shutting down its socket, without joining it."""
        self._connected.clear()
        sock = self._sock
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def set_session(self, session_id: int) -> None:
        with self._outbound_lock:
            self._session_id = session_id
            if not session_id:
                with self._credit_lock:
                    self._credits = self._max_inflight = 0
                with self._frame_lock:
                    self._latest_frame = None

    def send_json(self, message_type: int, body: dict, *, request_id: int = 0, priority: int = 1) -> int:
        if request_id == 0 and message_type not in (MessageType.HEARTBEAT, MessageType.GOODBYE):
            request_id = self.next_request_id()
        return self.send_binary(
            message_type,
            json.dumps(body, separators=(",", ":")).encode(),
            request_id=request_id,
            priority=priority,
        )

    def send_binary(self, message_type: int, payload: bytes, *, request_id: int = 0,
                    config_version: int = 0, priority: int = 1) -> int:
        if request_id == 0 and message_type not in (MessageType.HEARTBEAT, MessageType.GOODBYE):
            request_id = self.next_request_id()
        if len(payload) > self.max_payload:
            raise ProtocolError(f"payload too large: {len(payload)} > {self.max_payload}")
        with self._outbound_lock:
            if not self._connected.is_set():
                raise ConnectionError("socket is not connected")
            packet = self._build_packet(
                message_type, payload, request_id=request_id, config_version=config_version
            )
            try:
                self._control.put_nowait((priority, self._sequence, packet))
                if message_type == MessageType.START_REQUEST:
                    self._start_request = request_id
            except queue.Full as exc:
                raise RuntimeError("control queue full") from exc
        return request_id

    def queue_visual(
        self,
        pixels: bytes,
        *, frame_id: int,
        config_version: int,
        width: int,
        height: int,
        channels: int,
        roi_geometry: tuple[int, int, int, int] = (0, 0, 0, 0),
        capture_timestamp_us: Optional[int] = None,
    ) -> None:
        if frame_id <= 0 or config_version <= 0:
            raise ProtocolError("visual samples require positive frame_id and config_version")
        payload = encode_visual_payload(
            pixels, width=width, height=height, channels=channels, roi_geometry=roi_geometry
        )
        if len(payload) > self.max_payload:
            raise ProtocolError(f"payload too large: {len(payload)} > {self.max_payload}")
        with self._outbound_lock:
            if not self._connected.is_set():
                raise ConnectionError("socket is not connected")
            packet = self._build_packet(
                MessageType.VISUAL_SAMPLE,
                payload,
                frame_id=frame_id,
                config_version=config_version,
                timestamp_us=capture_timestamp_us or now_us(),
            )
            with self._frame_lock:
                self._latest_frame = packet

    def _build_packet(self, message_type: int, payload: bytes, *, request_id: int = 0,
                      frame_id: int = 0, config_version: int = 0, timestamp_us: Optional[int] = None) -> bytes:
        with self._send_lock:
            self._sequence += 1
            sequence = self._sequence
        return encode_message(Header(
            message_type=int(message_type), sequence_number=sequence, request_id=request_id,
            session_id=self._session_id, frame_id=frame_id,
            timestamp_us=timestamp_us or now_us(), config_version=config_version,
        ), payload)

    def _run(self) -> None:
        attempt = 0
        while not self._stop.is_set():
            try:
                self._connect_and_serve()
                attempt = 0
            except (OSError, ProtocolError, TimeoutError) as exc:
                self.on_state(f"DISCONNECTED: {exc}")
            finally:
                self._close_socket()
            if self._stop.is_set():
                break
            delay = self.reconnect_backoff[min(attempt, len(self.reconnect_backoff) - 1)]
            attempt += 1
            self._stop.wait(delay)

    def _connect_and_serve(self) -> None:
        self.on_state("CONNECTING")
        sock = socket.create_connection((self.host, self.port), timeout=self.connect_timeout)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        sock.settimeout(0.05)
        self._sock = sock
        self._last_rx = time.monotonic()
        parser = MessageParser(self.max_payload)

        hello = self._build_packet(MessageType.HELLO, json.dumps({
            "protocol": [VERSION_MAJOR, VERSION_MINOR],
            "app": "zynq-qnn-host",
            "capabilities": ["visual_rgb_u8", "flow_control", "heartbeat"],
            "previous_session_id": self._session_id,
        }, separators=(",", ":")).encode())
        self._send_all(hello)

        deadline = time.monotonic() + self.connect_timeout
        got_ack = False
        while time.monotonic() < deadline and not self._stop.is_set():
            for msg in self._recv_messages(parser):
                self._handle_incoming(msg)
                if msg.header.message_type == MessageType.HELLO_ACK:
                    got_ack = True
            if got_ack:
                self._connected.set()
                self.on_state("READY")
                return self._serve(parser)
        raise TimeoutError("HELLO_ACK timeout")

    def _serve(self, parser: MessageParser) -> None:
        next_hb = time.monotonic() + self.heartbeat_s
        while not self._stop.is_set():
            now = time.monotonic()
            if now - self._last_rx > self.dead_after_s:
                raise TimeoutError("heartbeat dead timeout")
            if now >= next_hb:
                self._send_all(self._build_packet(MessageType.HEARTBEAT, b"{}"))
                next_hb = now + self.heartbeat_s

            self._drain_one_outbound()
            for msg in self._recv_messages(parser):
                self._handle_incoming(msg)
            time.sleep(0.001)

    def _recv_messages(self, parser: MessageParser) -> list[Message]:
        if not self._sock:
            return []
        try:
            data = self._sock.recv(65536)
        except socket.timeout:
            return []
        if not data:
            raise ConnectionError("peer closed connection")
        self._last_rx = time.monotonic()
        return parser.feed(data)

    def _drain_one_outbound(self) -> None:
        try:
            _, _, packet = self._control.get_nowait()
        except queue.Empty:
            packet = None
        if packet is not None:
            self._send_all(packet)
            return

        with self._credit_lock:
            can_send = self._credits > 0
            if can_send:
                self._credits -= 1
        if not can_send:
            return
        with self._frame_lock:
            packet = self._latest_frame
            self._latest_frame = None
        if packet is None:
            with self._credit_lock:
                self._credits += 1
            return
        self._send_all(packet)

    def _handle_incoming(self, msg: Message) -> None:
        mt = msg.header.message_type
        if mt == MessageType.HEARTBEAT:
            self._send_all(self._build_packet(MessageType.HEARTBEAT_ACK, b"{}"))
        elif mt == MessageType.FLOW_CONTROL:
            body = decode_json(msg)
            with self._credit_lock:
                self._credits = max(0, int(body.get("available_slots", 0)))
                self._max_inflight = max(0, int(body.get("max_inflight", self._credits)))
        elif mt == MessageType.START_ACCEPTED:
            body = decode_json(msg)
            header_session = int(msg.header.session_id)
            body_session = int(body.get("session_id", header_session))
            if not header_session or body_session != header_session:
                raise ProtocolError("START_ACCEPTED session_id mismatch")
            if not msg.header.request_id or msg.header.request_id == self._start_request:
                self.set_session(header_session)
                self._start_request = 0
        elif mt in (MessageType.APPLICATION_RESULT, MessageType.RESULT_INVALID, MessageType.FRAME_REJECTED):
            with self._credit_lock:
                if self._max_inflight and msg.header.session_id == self._session_id:
                    self._credits = min(self._max_inflight, self._credits + 1)
        self.on_message(msg)
        if mt == MessageType.STOP_COMPLETED and msg.header.session_id == self._session_id:
            self.set_session(0)

    def _send_all(self, data: bytes) -> None:
        if not self._sock:
            raise ConnectionError("socket is not connected")
        view = memoryview(data)
        deadline = time.monotonic() + self.send_timeout
        while view:
            try:
                sent = self._sock.send(view)
            except socket.timeout:
                if time.monotonic() >= deadline:
                    raise TimeoutError("socket send timeout")
                continue
            if sent <= 0:
                raise ConnectionError("socket send failed")
            view = view[sent:]

    def _close_socket(self) -> None:
        self._connected.clear()
        with self._outbound_lock:
            self._session_id = 0
            self._start_request = 0
            with self._credit_lock:
                self._credits = 0
                self._max_inflight = 0
            with self._frame_lock:
                self._latest_frame = None
            while True:
                try:
                    self._control.get_nowait()
                except queue.Empty:
                    break
        sock, self._sock = self._sock, None
        if sock:
            try:
                sock.close()
            except OSError:
                pass
