import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
report = (ROOT / "design/reports/hardware_freeze_2026-09-28.txt").read_text()
paths = [*(ROOT / "code/03_fpga_pl/hls" / name for name in
           ("qnn_core.cpp", "qnn_core.hpp", "qnn_accel.cpp", "qnn_accel.hpp")),
         *(ROOT / "artifacts/fpga/generated/system_p8_idx32" / name for name in
           ("zqnn_system_wrapper.bit", "zqnn_system.xsa")),
         *(ROOT / "artifacts/fpga/generated/system_p8_idx32/reports" / name for name in
           ("timing_summary.rpt", "utilization_impl.rpt", "drc.rpt"))]
rows = []
for path in paths:
    expected = re.search(re.escape(path.name) + r"\s+([A-F0-9]{64})", report).group(1)
    actual = hashlib.sha256(path.read_bytes()).hexdigest().upper()
    rows.append({"path": str(path.relative_to(ROOT)), "match": expected == actual,
                 "sha256": actual})
print(json.dumps(rows, indent=2))
