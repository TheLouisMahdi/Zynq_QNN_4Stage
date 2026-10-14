
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import json
import socket
import threading
import time
import unittest

from app.host_protocol import (
    HEADER_SIZE, Header, HostClient, MessageParser, MessageType, ProtocolError,
    decode_json, decode_visual_payload, encode_json, encode_message, encode_visual_payload, now_us,
)


class MockBoard:
    def __init__(self, initial_credit=1, credit_on_start=False):
        self.initial_credit = initial_credit
        self.credit_on_start = credit_on_start
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0)); self.sock.listen(1)
        self.port = self.sock.getsockname()[1]
        self.received = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def start(self): self.thread.start()
    def close(self):
        self.stop.set()
        try: socket.create_connection(("127.0.0.1", self.port), timeout=.1).close()
        except OSError: pass
        self.thread.join(timeout=1); self.sock.close()

    def send(self, conn, mt, body, **ids):
        packet = encode_json(Header(message_type=mt, timestamp_us=now_us(), **ids), body)
        # Deliberately fragment to prove the host handles partial reads.
        conn.sendall(packet[:17]); conn.sendall(packet[17:])

    def run(self):
        try: conn, _ = self.sock.accept()
        except OSError: return
        with conn:
            conn.settimeout(.05); p = MessageParser(1 << 20)
            while not self.stop.is_set():
                try: data = conn.recv(65536)
                except socket.timeout: continue
                except (ConnectionResetError, OSError): return
                if not data: return
                for m in p.feed(data):
                    self.received.append(m)
                    mt = m.header.message_type
                    if mt == MessageType.HELLO:
                        self.send(conn, MessageType.HELLO_ACK, {"state":"READY","max_payload":1<<20})
                        self.send(conn, MessageType.FLOW_CONTROL, {"state":"RUNNING","available_slots":self.initial_credit,"max_inflight":1,"recommended_fps":30})
                    elif mt == MessageType.START_REQUEST and self.credit_on_start:
                        official_session = 0xABCDEF01
                        self.send(conn, MessageType.START_ACCEPTED,
                                  {"state":"RUNNING","session_id":official_session,"config_version":1},
                                  request_id=m.header.request_id, session_id=official_session, config_version=1)
                        self.send(conn, MessageType.FLOW_CONTROL, {"state":"RUNNING","available_slots":1,"max_inflight":1,"recommended_fps":30})
                    elif mt == MessageType.HEARTBEAT:
                        self.send(conn, MessageType.HEARTBEAT_ACK, {})
                    elif mt == MessageType.VISUAL_SAMPLE:
                        meta, pixels = decode_visual_payload(m.payload)
                        self.send(conn, MessageType.APPLICATION_RESULT,
                                  {"validity":"VALID","score":0.2,"level":"ALERT","confidence":0.9,"trend":0.0},
                                  session_id=m.header.session_id, frame_id=m.header.frame_id)
                    elif mt == MessageType.GOODBYE:
                        return


class ProtocolTests(unittest.TestCase):
    def test_header_is_64_bytes(self):
        self.assertEqual(len(Header(MessageType.HELLO).pack()), HEADER_SIZE)

    def test_parser_partial_and_multiple(self):
        a = encode_json(Header(MessageType.HELLO, sequence_number=1), {"a":1})
        b = encode_json(Header(MessageType.HEARTBEAT, sequence_number=2), {"b":2})
        p = MessageParser(1024)
        self.assertEqual(p.feed(a[:10]), [])
        out = p.feed(a[10:] + b)
        self.assertEqual([m.header.sequence_number for m in out], [1,2])
        self.assertEqual(decode_json(out[0]), {"a":1})

    def test_rejects_bad_crc_and_length(self):
        p = MessageParser(4)
        with self.assertRaises(ProtocolError):
            p.feed(encode_message(Header(MessageType.HELLO), b"12345"))
        packet = bytearray(encode_message(Header(MessageType.HELLO), b"x")); packet[-1] ^= 1
        with self.assertRaises(ProtocolError):
            MessageParser(100).feed(packet)

    def test_rejects_oversized_outbound_binary(self):
        client = HostClient("127.0.0.1", 1, max_payload=4)
        with self.assertRaises(ProtocolError):
            client.send_binary(MessageType.CONFIG_SET, b"12345", config_version=1)

    def test_disconnect_discards_session_credit_and_stale_queues(self):
        client = HostClient("127.0.0.1", 1)
        client._connected.set()
        client.set_session(99)
        client._credits = 1
        client._max_inflight = 1
        client.send_json(MessageType.START_REQUEST, {"config_version": 1})
        client.queue_visual(bytes(64 * 64 * 3), frame_id=1, config_version=1,
                            width=64, height=64, channels=3)
        client._close_socket()
        self.assertEqual(client._session_id, 0)
        self.assertEqual((client._credits, client._max_inflight), (0, 0))
        self.assertIsNone(client._latest_frame)
        self.assertTrue(client._control.empty())
        with self.assertRaises(ConnectionError):
            client.send_json(MessageType.START_REQUEST, {"config_version": 1})
        with self.assertRaises(ConnectionError):
            client.queue_visual(bytes(64 * 64 * 3), frame_id=2, config_version=1,
                                width=64, height=64, channels=3)

    def test_visual_metadata_roundtrip(self):
        pixels = bytes(range(256))*48
        payload = encode_visual_payload(pixels, width=64, height=64, channels=3, roi_geometry=(1,2,3,4))
        meta, out = decode_visual_payload(payload)
        self.assertEqual(meta["roi_geometry"], (1,2,3,4)); self.assertEqual(out, pixels)

    def test_control_priority_and_latest_frame_wins(self):
        board = MockBoard(initial_credit=0, credit_on_start=True); board.start()
        client = HostClient("127.0.0.1", board.port, heartbeat_s=.1, missed_heartbeats_dead=5, reconnect_backoff=(.05,))
        client.set_session(8); client.start(); self.assertTrue(client.wait_connected(2))
        pixels = bytes([1])*(64*64*3)
        for frame_id in (1, 2, 3):
            client.queue_visual(pixels, frame_id=frame_id, config_version=1, width=64, height=64, channels=3)
        client.send_json(MessageType.START_REQUEST, {"config_version":1}, priority=0)
        deadline = time.time()+2
        while time.time()<deadline and not any(m.header.message_type == MessageType.VISUAL_SAMPLE for m in board.received):
            time.sleep(.01)
        client.close(); board.close()
        types = [m.header.message_type for m in board.received]
        self.assertLess(types.index(MessageType.START_REQUEST), types.index(MessageType.VISUAL_SAMPLE))
        frames = [m for m in board.received if m.header.message_type == MessageType.VISUAL_SAMPLE]
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].header.frame_id, 3)

    def test_mock_board_handshake_and_frame(self):
        board = MockBoard(); board.start(); results = []
        client = HostClient("127.0.0.1", board.port, heartbeat_s=.1, missed_heartbeats_dead=5,
                            reconnect_backoff=(.05,), on_message=results.append)
        client.set_session(7); client.start()
        self.assertTrue(client.wait_connected(2))
        pixels = bytes([127])*(64*64*3)
        client.queue_visual(pixels, frame_id=9, config_version=2, width=64, height=64, channels=3)
        deadline = time.time()+2
        while time.time()<deadline and not any(m.header.message_type == MessageType.APPLICATION_RESULT for m in results):
            time.sleep(.01)
        client.close(); board.close()
        frames = [m for m in board.received if m.header.message_type == MessageType.VISUAL_SAMPLE]
        self.assertEqual(len(frames), 1)
        self.assertEqual((frames[0].header.session_id, frames[0].header.frame_id, frames[0].header.config_version), (7,9,2))
        self.assertTrue(any(m.header.message_type == MessageType.APPLICATION_RESULT for m in results))

if __name__ == "__main__": unittest.main()
