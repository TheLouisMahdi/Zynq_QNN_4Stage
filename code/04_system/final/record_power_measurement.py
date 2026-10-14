from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import argparse
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT.parent / "artifacts" / "reports" / "system" / "power_summary.csv"


def main() -> None:
    parser = argparse.ArgumentParser(description="Record measured ARM/FPGA latency and power without inventing evidence")
    parser.add_argument("path", choices=["ARM-only", "FPGA"])
    parser.add_argument("--latency-ms", type=float, required=True)
    parser.add_argument("--power-w", type=float, required=True)
    parser.add_argument("--evidence", type=Path, required=True,
                        help="Existing raw meter/log file supporting the values")
    args = parser.parse_args()
    if args.latency_ms <= 0 or args.power_w <= 0:
        raise SystemExit("latency and power must be positive")
    if not args.evidence.is_file():
        raise SystemExit(f"evidence file does not exist: {args.evidence}")
    rows = {}
    if REPORT.exists():
        with REPORT.open(newline="", encoding="utf-8") as f:
            rows = {row["path"]: row for row in csv.DictReader(f)}
    rows[args.path] = {
        "path": args.path,
        "latency_ms": f"{args.latency_ms:.6f}",
        "power_w": f"{args.power_w:.6f}",
        "energy_mj_per_inference": f"{args.latency_ms * args.power_w:.6f}",
        "status": "PASS",
        "evidence": str(args.evidence.resolve()),
    }
    for name in ("ARM-only", "FPGA"):
        rows.setdefault(name, {
            "path": name, "latency_ms": "", "power_w": "", "energy_mj_per_inference": "",
            "status": "BLOCKED", "evidence": "Measurement not recorded",
        })
    with REPORT.open("w", newline="", encoding="utf-8") as f:
        fields = ["path", "latency_ms", "power_w", "energy_mj_per_inference", "status", "evidence"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows[name] for name in ("ARM-only", "FPGA"))
    print(f"updated {REPORT}")


if __name__ == "__main__":
    main()
