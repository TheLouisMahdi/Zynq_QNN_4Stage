from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import csv
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence import step_status, RUN, sha
from evidence import source_fingerprint

ROOT = Path(__file__).resolve().parents[2]
SYS = ROOT / "04_system"
WORKSPACE = ROOT.parent
R = WORKSPACE / "artifacts" / "reports" / "system"
MANIFEST = WORKSPACE / "artifacts" / "reports" / "release_manifest.json"


def text_status(path: Path):
    if not path.exists(): return "BLOCKED"
    try:
        run = json.loads(RUN.read_text())
        if run.get('report_hashes', {}).get(path.name) != sha(path) or step_status('hardware_evidence') != 'PASS': return 'BLOCKED'
    except (OSError, ValueError): return 'BLOCKED'
    for line in path.read_text(errors="ignore").splitlines():
        if line.startswith("STATUS:"): return line.split(":",1)[1].strip()
    return "UNKNOWN"


def load_perf():
    out={}
    p=R/"performance_summary.csv"
    if not p.exists(): return out
    with p.open(newline="") as f:
        for row in csv.DictReader(f): out[(row["metric"],row["scope"])]=row
    return out


def current_physical_evidence():
    path = R / 'logs/board_benchmark.json'
    try:
        report = json.loads(path.read_text())
        if report['scope'] != 'physical' or report['source_sha256'] != source_fingerprint(): return False
        config = Path(report['config'])
        return (report.get('stop_samples', 0) >= 20 and config.is_file() and
                sha(config) == report['config_sha256'] and arm_build_status() == 'PASS' and
                len(report.get('hardware_artifacts', {})) == 3 and
                all((WORKSPACE / file).is_file() and sha(WORKSPACE / file) == digest
                    for file, digest in report['hardware_artifacts'].items()))
    except (OSError, ValueError, KeyError): return False


def evidence_status(rows, required_keys):
    selected = [rows.get(key) for key in required_keys]
    if any(row and row.get("status") == "FAIL" for row in selected):
        return "FAIL"
    if selected and all(row and row.get("status") == "PASS" for row in selected):
        return "PASS"
    return "BLOCKED"


def power_status():
    path = R / "power_summary.csv"
    if not path.exists(): return "BLOCKED"
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    statuses = [row.get("status", "BLOCKED") for row in rows if row.get("path") in ("ARM-only", "FPGA")]
    if any(status == "FAIL" for status in statuses): return "FAIL"
    return "PASS" if len(statuses) == 2 and all(status == "PASS" for status in statuses) else "BLOCKED"


def arm_build_status():
    path = WORKSPACE / 'artifacts/vitis/arm_ps_p8_idx32/zqnn_arm_ps/Debug/build_manifest.json'
    try:
        build = json.loads(path.read_text())
        if build['backend'] != 'REAL' or build['status'] != 'PASS': return 'FAIL'
        if not all((WORKSPACE / file).is_file() and sha(WORKSPACE / file) == digest
                   for file, digest in build['files'].items()): return 'BLOCKED'
        return 'PASS'
    except (OSError, ValueError, KeyError): return 'BLOCKED'


def application_status(report):
    try:
        host = WORKSPACE / 'code/01_host/config/project_config.json'
        settings = json.loads(host.read_text())
        model_path = Path(settings['model_manifest'])
        if not model_path.is_absolute(): model_path = host.parent.parent / model_path
        model = json.loads(model_path.read_text())
        metrics_path = Path(report['evidence']); split_path = Path(report['split_manifest'])
        if (report['manifest_sha256'] != sha(model_path) or report['weights_sha256'] != model['weights_sha256'] or
            report['metrics_sha256'] != sha(metrics_path) or report['split_sha256'] != sha(split_path)):
            return 'BLOCKED'
        metrics = json.loads(metrics_path.read_text()); split = json.loads(split_path.read_text())
        if split['subject_leakage'] or metrics['samples'] <= 0: return 'FAIL'
        return 'PASS' if metrics['macro_f1'] >= .75 else 'FAIL'
    except (OSError, ValueError, KeyError): return 'BLOCKED'


def main():
    numerical=json.loads((R/"numerical_results.json").read_text())
    app=json.loads((R/"application_metrics.json").read_text())
    soak=json.loads((R/"soak_summary.json").read_text())
    timing=text_status(R/"timing_summary.txt")
    resource=text_status(R/"resource_utilization.txt")
    perf=load_perf()
    if not current_physical_evidence():
        perf = {key: row for key, row in perf.items() if not key[1].startswith('physical')}
    xsa=(WORKSPACE/"fpga/builds/system_p8_idx32/zqnn_system.xsa").exists()
    bit=(WORKSPACE/"fpga/builds/system_p8_idx32/zqnn_system_wrapper.bit").exists()

    fault_rows=[]
    fp=R/"fault_injection_results.csv"
    if fp.exists():
        with fp.open(newline="") as f: fault_rows=list(csv.DictReader(f))
    fault_fail=any(x["status"]=="FAIL" for x in fault_rows)
    fault_block=any(x["status"]=="BLOCKED" for x in fault_rows)
    fault_status="FAIL" if fault_fail else ("BLOCKED" if fault_block or not fault_rows else step_status('faults'))
    fpga_latency_status=evidence_status(perf, [("fpga_job_p95","physical_fpga")])
    real_fpga_status=evidence_status(perf, [("real_fpga_inference","physical_fpga")])
    if real_fpga_status == "BLOCKED" and fpga_latency_status in ("PASS", "FAIL"):
        real_fpga_status=fpga_latency_status
    rate_status=evidence_status(perf, [("valid_inference_rate","physical_end_to_end")])
    e2e_status=evidence_status(perf, [("e2e_p95","physical_end_to_end")])
    stop_status=evidence_status(perf, [("stop_ack","physical_end_to_end"),
                                       ("graceful_stop","physical_end_to_end")])

    rows=[
        ("REQ-PROTO","Host/ARM protocol/header/enum/endian compatibility",step_status('contracts'),"logs/contracts.log"),
        ("REQ-TRACE","session/frame/job/config/timestamp traceability",step_status('traceability'),"logs/traceability.log"),
        ("REQ-NUM","Required Golden integer mismatch count = 0",step_status('stage3_test'),"logs/stage3_test.log"),
        ("REQ-TWO-CFG","Two weight/config sets without resynthesis",step_status('stage3_test'),"logs/stage3_test.log"),
        ("REQ-HLS","HLS component C-sim incl. TLAST fault",fault_status,"fault_injection_results.csv"),
        ("REQ-XSA","Final bitstream/XSA generated","PASS" if xsa and bit else "BLOCKED","fpga/builds/system_p8_idx32"),
        ('REQ-ARM-ELF', 'Production REAL ARM executable matches current source/XSA', arm_build_status(), 'artifacts/vitis/arm_ps_p8_idx32/zqnn_arm_ps/Debug/build_manifest.json'),
        ("REQ-TIMING","100 MHz post-route WNS >= 0",timing,"reports/timing_summary.txt"),
        ("REQ-RESOURCE","LUT/FF/BRAM/DSP within budgets",resource,"reports/resource_utilization.txt"),
        ("REQ-REAL-FPGA","Real FPGA inference through Stage2 production backend",real_fpga_status,"reports/performance_summary.csv"),
        ("REQ-FPGA-LAT","FPGA job p95 <= 50 ms",fpga_latency_status,"reports/performance_summary.csv"),
        ("REQ-E2E-RATE",">=15 valid inference/s full live path",rate_status,"reports/performance_summary.csv"),
        ("REQ-E2E-LAT","E2E p95 <= 200 ms",e2e_status,"reports/performance_summary.csv"),
        ("REQ-STOP","STOP ack p95 <=100 ms; graceful <=2 s",stop_status,"reports/performance_summary.csv"),
        ("REQ-INVALID","No INVALID/STALE/ERROR displayed as valid",step_status('stage1'),"logs/stage1.log"),
        ("REQ-HISTORY","Persistent SQLite history keyed by official session/frame",step_status('traceability'),"logs/traceability.log"),
        ("REQ-RTL-WATCHDOG","Short stream stalls are bounded by supervisor; external reset restores RTL",step_status('rtl_watchdog'),"rtl_stream_watchdog/result.json"),
        ("REQ-FAULT","Fault injection suite",fault_status,"reports/fault_injection_results.csv"),
        ("REQ-SOAK","60-minute physical stable run","PASS" if soak.get("physical_board_status")=="PASS" and current_physical_evidence() else "BLOCKED","reports/soak_summary.json"),
        ("REQ-APP","Subject-independent active-model INT8 Macro-F1 >=0.75",application_status(app),"reports/application_metrics.json"),
        ("REQ-POWER","ARM-only baseline / FPGA speedup / available power method",power_status(),"reports/power_summary.csv"),
    ]
    with (R/"requirements_trace.csv").open("w",newline="") as f:
        w=csv.writer(f); w.writerow(["requirement_id","requirement","status","evidence"]); w.writerows(rows)

    fails=[r for r in rows if r[2]=="FAIL"]
    blocked=[r for r in rows if r[2] in ("BLOCKED","UNKNOWN")]
    overall="FAIL" if fails else ("BLOCKED" if blocked else "PASS")
    report=[
        "ZYNQ QNN FINAL ACCEPTANCE REPORT",
        "================================",
        f"OVERALL: {overall}",
        "",
        "Software/stub integration: PASS if run_release.py completed successfully.",
        f"Numerical Golden: {numerical.get('status')}; required mismatch={numerical.get('required_integer_mismatch_count')}",
        f"Timing: {timing}",
        f"Resources: {resource}",
        f"Fault injection: {fault_status}",
        f"Physical XSA/BIT present: {xsa and bit}",
        "",
        "Blocked items are not treated as failures when the required physical Vivado/board/dataset evidence does not exist.",
        "Final project acceptance requires clearing every BLOCKED item in requirements_trace.csv.",
        "",
        "Known integration limitation:",
        "- REAL ARM ELF has an independent build manifest; physical execution remains required.",
        "- Starved HLS streams use one bounded PS fabric reset and cached QCFG reload; physical reset qualification is pending. Failure remains ERROR with zero admission.",
    ]
    (R/"acceptance_report.txt").write_text("\n".join(report)+"\n")

    # Reproducibility manifest: hash relevant source/config/report files, excluding transient logs/binaries/cache.
    files=[]
    for base in [ROOT/"01_host", ROOT/"02_arm_ps", _PROJECT_ROOT / 'fpga/source', ROOT/"04_system"]:
        for p in base.rglob("*"):
            if not p.is_file(): continue
            rel=p.relative_to(WORKSPACE)
            parts=set(rel.parts)
            if "__pycache__" in parts or "logs" in parts or p.suffix in {".pyc",".o",".exe"} or p.name in {"test_stage2","test_core","stage2_server","stub_server"}: continue
            files.append((str(rel).replace('\\','/'), hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_size))
    manifest={"release":"1.0.0-rc1","overall_acceptance":overall,"files":[{"path":a,"sha256":b,"bytes":c} for a,b,c in sorted(files)]}
    MANIFEST.write_text(json.dumps(manifest,indent=2)+"\n")
    print(f"acceptance={overall}; blocked={len(blocked)}; fail={len(fails)}")

if __name__=="__main__": main()
