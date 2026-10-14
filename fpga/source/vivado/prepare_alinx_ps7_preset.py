#!/usr/bin/env python3
"""Extract the exact PS7 property dictionary from an official ALINX 2023.1 design_1.tcl.

This avoids guessing board-specific DDR/MIO values while keeping the Stage-3 PL build reproducible.
Use a simple AX7Z020B reference design from the official alinxalinx/AX7Z020B_2023.1 repository.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

CREATE = re.compile(
    r"set\s+processing_system7_0\s+\[\s*create_bd_cell[^\n]*processing_system7:5\.5\s+processing_system7_0\s*\]",
    re.MULTILINE,
)
SET = re.compile(
    r"set_property\s+-dict\s+\[list(?P<body>.*?)\]\s+\$processing_system7_0",
    re.DOTALL,
)

REQUIRED = (
    "CONFIG.PCW_DQ_WIDTH",
    "CONFIG.PCW_DDR_PERIPHERAL_CLKSRC",
    "CONFIG.PCW_CRYSTAL_PERIPHERAL_FREQMHZ",
    "CONFIG.PCW_ENET0_PERIPHERAL_ENABLE",
    "CONFIG.PCW_UART1_PERIPHERAL_ENABLE",
)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("vendor_design_tcl", type=Path)
    p.add_argument("output_tcl", type=Path)
    args = p.parse_args()
    text = args.vendor_design_tcl.read_text(encoding="utf-8", errors="replace")
    m = CREATE.search(text)
    if not m:
        raise SystemExit("processing_system7_0 creation not found")
    props = SET.search(text, m.end())
    if not props:
        raise SystemExit("PS7 set_property dictionary not found")
    body = props.group("body").strip()
    missing = [key for key in REQUIRED if key not in body]
    if missing:
        raise SystemExit(f"not an AX7Z020B-compatible PS7 reference block; missing: {missing}")

    out = (
        "# Auto-extracted from the user-supplied official ALINX Vivado 2023.1 design_1.tcl.\n"
        "# Do not hand-edit. Regenerate with prepare_alinx_ps7_preset.py.\n"
        "proc apply_alinx_ax7z020b_ps7 {cell} {\n"
        "  set_property -dict [list \\\n"
        f"{body}\n"
        "  ] $cell\n"
        "}\n"
    )
    args.output_tcl.parent.mkdir(parents=True, exist_ok=True)
    args.output_tcl.write_text(out, encoding="utf-8")
    print(f"wrote {args.output_tcl}")


if __name__ == "__main__":
    main()
