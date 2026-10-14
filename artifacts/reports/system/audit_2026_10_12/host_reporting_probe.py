"""Generated audit probes; no camera, board, or production source edits."""
import importlib.util
import json
import queue
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "code/01_host"))
from app.host_app import DashboardState, HostRuntime
from app.host_protocol import Header, Message, MessageType

runtime = HostRuntime.__new__(HostRuntime)
runtime._disconnect_pending = False
runtime.state = DashboardState()
runtime.state.apply_result({"validity": "VALID", "score": 70, "level": "DROWSY"})
runtime.cfg = {"ui": {"trend_points": 10}, "network": {"command_timeout_s": 2},
               "temporal_display": {"stale_after_ms": 500}}
runtime.storage = SimpleNamespace(add_event=lambda *a, **k: None)
runtime.session_id = 4
runtime.messages = queue.Queue()
runtime.camera = SimpleNamespace(error="camera read failed", thread=None, latest=queue.Queue())
runtime._process_message(Message(Header(MessageType.ERROR_EVENT),
                                 b'{"error":"ACCEL_TIMEOUT","state":"READY"}'))
results = {"error_event": {"validity": runtime.state.validity, "score": runtime.state.score,
                           "session_id": runtime.session_id, "error": runtime.state.error}}
with patch("app.host_app.time.monotonic", return_value=1e9), patch("app.host_app.time.time_ns", return_value=10**20):
    runtime.pump()
results["no_new_frames_after_time_advance"] = {"validity": runtime.state.validity,
                                              "score": runtime.state.score}

runtime.session_id = 0
runtime.config_loaded = True
runtime.config_version = 1
runtime._config_request_id = 0
runtime._start_request_id = 0
runtime._start_after_config = False
runtime.client = SimpleNamespace(connected=True, send_json=lambda *a, **k: 13)
runtime.start_session()
with patch("app.host_app.time.monotonic", return_value=1e9), patch("app.host_app.time.time_ns", return_value=10**20):
    runtime.pump()
results["unanswered_start_after_time_advance"] = {"request_id": runtime._start_request_id,
                                                 "second_start_allowed": runtime.start_session()}

spec = importlib.util.spec_from_file_location("evidence", ROOT / "code/04_system/final/collect_hardware_evidence.py")
evidence = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evidence)
timing = (ROOT / "fpga/builds/system_p8_idx32/reports/timing_summary.rpt").read_text()
results["timing_parser"] = {"actual_wns_ns": 0.209, "parsed_wns_ns": evidence.parse_wns(timing),
                            "parsed_after_negative_wns_injection": evidence.parse_wns(timing.replace("0.209", "-0.209"))}
cfg = json.loads((ROOT / "code/01_host/config/project_config.json").read_text())
results["gui_frame_rate_ceiling"] = {"refresh_ms": cfg["ui"]["refresh_ms"],
                                      "theoretical_frames_per_second": 1000 / cfg["ui"]["refresh_ms"]}
print(json.dumps(results, indent=2))
