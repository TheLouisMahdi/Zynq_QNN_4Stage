"""Send the prepared RGB U8 ROI over the complete Host/PS/PL protocol and compare logits."""

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import argparse
import json
import queue
import hashlib
import sys
from pathlib import Path

ROOT = _PROJECT_ROOT
sys.path.insert(0, str(ROOT/'code/01_host'))
from app.host_protocol import HostClient, MessageType, decode_json
from benchmark_board import wait_message, RESULT_TYPES

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', required=True); parser.add_argument('--port', type=int, default=5000)
    args = parser.parse_args()
    case_dir = ROOT/'artifacts/deployment/first_board_case'
    case = json.loads((case_dir/'case.json').read_text())
    version = case['config_version']; messages = queue.Queue()
    config_path = Path(case['config_path'])
    config = (config_path if config_path.is_absolute() else ROOT / config_path).read_bytes()
    roi = (case_dir/'roi_rgb_u8.bin').read_bytes()
    if hashlib.sha256(config).hexdigest() != case['qcfg_sha256'] or hashlib.sha256(roi).hexdigest() != case['roi_sha256']:
        raise ValueError('Golden case artifacts changed; regenerate the case')
    client = HostClient(args.host, args.port, max_payload=32768, on_message=messages.put)
    try:
        client.start()
        if not client.wait_connected(5): raise TimeoutError('Board did not HELLO_ACK')
        request = client.send_binary(MessageType.CONFIG_SET, config, config_version=version, priority=0)
        reply = wait_message(messages, {MessageType.CONFIG_RESPONSE}, 5, request_id=request)
        if not decode_json(reply).get('accepted'): raise RuntimeError('CONFIG rejected')
        request = client.send_json(MessageType.START_REQUEST, {'config_version': version}, priority=0)
        start = wait_message(messages, {MessageType.START_ACCEPTED}, 5, request_id=request)
        client.queue_visual(roi, frame_id=1, config_version=version, width=64, height=64, channels=3)
        reply = wait_message(messages, RESULT_TYPES, 5, frame_id=1)
        body = decode_json(reply)
        if reply.header.session_id != start.header.session_id or reply.header.config_version != version or body.get('logits') != case['logits']:
            raise RuntimeError(f'Golden/session/config mismatch: {body}')
        if body.get('timing_scope') != 'fpga_dma_job_wall': raise RuntimeError('Requires REAL FPGA backend')
        request = client.send_json(MessageType.STOP_REQUEST, {}, priority=0)
        wait_message(messages, {MessageType.STOP_COMPLETED}, 5, request_id=request)
        print(json.dumps({'status': 'PASS', 'session_id': start.header.session_id, 'frame_id': 1, 'result': body}, indent=2))
    finally: client.close()

if __name__ == '__main__': main()
