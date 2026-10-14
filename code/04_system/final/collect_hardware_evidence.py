from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = ROOT.parent
GEN = WORKSPACE / "fpga/builds/system_p8_idx32"
REPORTS = WORKSPACE / "artifacts/reports/system"


def parse_wns(text: str):
    # Only the first numeric row under the Design Timing Summary is authoritative.
    section = text.split("Design Timing Summary", 1)
    if len(section) != 2:
        return None
    lines = section[1].splitlines()
    for index, line in enumerate(lines):
        if line.strip().startswith("WNS(ns)"):
            for row in lines[index + 1:index + 5]:
                if not row.strip() or set(row.strip()) <= {"-", " "}:
                    continue
                match = re.fullmatch(r"\s*([-+]?\d+\.\d+)\s+([-+]?\d+\.\d+)\s+\d+\s+\d+.*", row)
                return float(match[1]) if match else None
    return None


def last_percent(line: str):
    vals = re.findall(r"([-+]?\d+(?:\.\d+)?)\s*%?", line)
    if not vals: return None
    try: return float(vals[-1])
    except ValueError: return None


def find_util(text: str, needles):
    for line in text.splitlines():
        if any(n.lower() in line.lower() for n in needles):
            p = last_percent(line)
            if p is not None: return p, line.strip()
    return None, ""


def main():
    REPORTS.mkdir(parents=True, exist_ok=True)
    timing = GEN / "reports/timing_summary.rpt"
    util = GEN / "reports/utilization_impl.rpt"
    xsa = GEN / "zqnn_system.xsa"
    bit = GEN / "zqnn_system_wrapper.bit"

    if timing.exists():
        text = timing.read_text(errors="ignore")
        wns = parse_wns(text)
        status = "PASS" if wns is not None and wns >= 0 else ("FAIL" if wns is not None else "UNKNOWN")
        (REPORTS / "timing_summary.txt").write_text(
            f"STATUS: {status}\nWNS_NS: {wns if wns is not None else 'UNPARSED'}\nREQUIRED: >= 0 ns @ 100 MHz\nSOURCE: {timing}\n"
        )
    else:
        (REPORTS / "timing_summary.txt").write_text(
            f"STATUS: BLOCKED\nReason: missing {timing}\nRequired: WNS >= 0 ns at 100 MHz.\n"
        )

    if util.exists():
        text = util.read_text(errors="ignore")
        lut,lut_line = find_util(text,["Slice LUTs"])
        ff,ff_line = find_util(text,["Slice Registers","Register as Flip Flop"])
        bram,bram_line = find_util(text,["Block RAM Tile","Block RAM"])
        dsp,dsp_line = find_util(text,["DSPs","DSP48"])
        vals={"LUT":(lut,70),"FF":(ff,70),"BRAM36":(bram,75),"DSP48":(dsp,80)}
        parsed=all(v is not None for v,_ in vals.values())
        passed=parsed and all(v <= lim for v,lim in vals.values())
        status="PASS" if passed else ("FAIL" if parsed else "UNKNOWN")
        lines=[f"STATUS: {status}",f"SOURCE: {util}"]
        for name,(v,lim) in vals.items(): lines.append(f"{name}_PCT: {v if v is not None else 'UNPARSED'} (limit {lim}%)")
        lines += ["",lut_line,ff_line,bram_line,dsp_line]
        (REPORTS / "resource_utilization.txt").write_text("\n".join(lines)+"\n")
    else:
        (REPORTS / "resource_utilization.txt").write_text(
            f"STATUS: BLOCKED\nReason: missing {util}\nLimits: LUT<=70%, FF<=70%, BRAM36<=75%, DSP48<=80%.\n"
        )

    print("XSA:", "PRESENT" if xsa.exists() else "MISSING", xsa)
    print("BIT:", "PRESENT" if bit.exists() else "MISSING", bit)
    print((REPORTS / "timing_summary.txt").read_text().splitlines()[0])
    print((REPORTS / "resource_utilization.txt").read_text().splitlines()[0])

if __name__ == "__main__": main()
