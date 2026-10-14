from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = _PROJECT_ROOT / 'code'
WORKSPACE = ROOT.parent
BUILD = WORKSPACE / "artifacts" / "bin"
REPORT = WORKSPACE / "artifacts" / "reports" / "system" / "fault_injection_results.csv"
sys.path.insert(0, str(ROOT / "01_host"))

from app.host_app import CameraWorker, DashboardState  # noqa: E402
from app.host_protocol import Header, MessageParser, MessageType, ProtocolError, encode_message, encode_visual_payload  # noqa: E402


class ClosedCapture:
    def set(self, *_): pass
    def isOpened(self): return False
    def release(self): pass


def check_raises(fn, exc=Exception):
    try: fn()
    except exc: return True
    return False


def main():
    rows=[]
    def add(name,status,evidence): rows.append([name,status,evidence])

    cfg={"index":0,"width":640,"height":480,"queue_depth":1}
    cam=CameraWorker(cfg, capture_factory=lambda _: ClosedCapture()); cam._run()
    add("camera unavailable", "PASS" if cam.error=="camera unavailable" else "FAIL", cam.error)

    add("malformed visual payload", "PASS" if check_raises(lambda: encode_visual_payload(b"x",width=64,height=64,channels=3), ProtocolError) else "FAIL", "Host visual structural validation")

    good=bytearray(encode_message(Header(MessageType.HELLO), b"{}"))
    bad=bytearray(good); bad[0]=0
    add("invalid magic", "PASS" if check_raises(lambda: MessageParser(32768).feed(bad), ProtocolError) else "FAIL", "Host parser rejects bad magic")
    bad=bytearray(good); bad[4]=9
    add("invalid version", "PASS" if check_raises(lambda: MessageParser(32768).feed(bad), ProtocolError) else "FAIL", "Host parser rejects non-1.0 protocol")
    bad=bytearray(good); bad[12:16]=(40000).to_bytes(4,"big")
    add("invalid length", "PASS" if check_raises(lambda: MessageParser(32768).feed(bad), ProtocolError) else "FAIL", "Host parser enforces 32768 max payload")
    bad=bytearray(good); bad[-1]^=1
    add("payload CRC", "PASS" if check_raises(lambda: MessageParser(32768).feed(bad), ProtocolError) else "FAIL", "Host parser rejects CRC mismatch")

    state=DashboardState(); state.apply_result({"validity":"VALID","score":50,"level":"WARNING","confidence":1,"trend":0}); state.apply_result({"validity":"ERROR","error":"DMA_TIMEOUT"})
    add("invalid result display", "PASS" if state.validity=="ERROR" and state.score is None else "FAIL", "Dashboard clears valid fields on ERROR")

    with tempfile.TemporaryDirectory() as temporary:
        blocked_parent = Path(temporary) / "not_a_directory"
        blocked_parent.write_text("file blocks directory creation", encoding="utf-8")
        storage_ok = check_raises(
            lambda: __import__('app.host_storage', fromlist=['AsyncStorage']).AsyncStorage(
                blocked_parent / "zqnn.sqlite"
            ),
            (OSError, RuntimeError),
        )
    add("storage failure", "PASS" if storage_ok else "FAIL", "SQLite initialization failure detected")

    suffix = '.exe' if sys.platform == 'win32' else ''
    arm=subprocess.run([str(BUILD/f'stage2_test{suffix}')],capture_output=True,text=True)
    arm_pass=arm.returncode==0
    for name,evidence in [
        ("queue full","Stage2 test_queue_full"),
        ("DMA timeout","Stage2 accelerator timeout path"),
        ("result/job mismatch","Stage2 unknown completion injection"),
        ("stop during in-flight job","Stage2 stop/drain regression"),
        ("TCP disconnect/reconnect","Stage2 connection state regression"),
    ]: add(name,"PASS" if arm_pass else "FAIL",evidence)

    fpga=subprocess.run([str(BUILD/f'stage3_test{suffix}'),
                         str(_PROJECT_ROOT / 'tests/fpga/vectors')],capture_output=True,text=True)
    add("invalid accelerator config","PASS" if fpga.returncode==0 else "FAIL","Stage3 CRC/atomic config replacement regression")

    import shutil
    hls_tool = shutil.which('vitis_hls')
    if hls_tool:
        # Exercise the frozen P8 interface using C-sim only; no synthesis/IP export.
        hls_log_dir = REPORT.parent / 'logs'
        hls_log_dir.mkdir(parents=True, exist_ok=True)
        hls=subprocess.run([hls_tool,'-f',str(_PROJECT_ROOT / 'fpga/source/hls/run_fault_csim_p8.tcl')],cwd=hls_log_dir,capture_output=True,text=True)
        (hls_log_dir / 'fault_csim_p8.log').write_text(
            (hls.stdout or '') + (hls.stderr or ''), encoding='utf-8'
        )
        add("incorrect TLAST","PASS" if hls.returncode==0 else "FAIL","P8 fault C-sim: malformed TLAST -> STREAM_ERROR (run_fault_csim_p8.tcl)")
    else:
        add("incorrect TLAST","BLOCKED","Fault test is implemented in qnn_accel_tb.cpp; Vitis HLS unavailable in this environment")

    with REPORT.open('w',newline='') as f:
        w=csv.writer(f); w.writerow(['fault','status','evidence']); w.writerows(rows)
    for r in rows: print(' | '.join(r))
    if any(r[1]=='FAIL' for r in rows): raise SystemExit(1)

if __name__=='__main__': main()
