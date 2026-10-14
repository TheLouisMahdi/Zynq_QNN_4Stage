"""Apply a reproducible JL2121 dispatch overlay to the generated BSP, not the SDK."""

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
from pathlib import Path

MARKER = '/* ZQNN_JL2121_BOARD_DISPATCH */'

def patch_phy(bsp: Path):
    files = list(bsp.glob('ps7_cortexa9_0/libsrc/lwip213_*/src/contrib/ports/xilinx/netif/xemacpsif_physpeed.c'))
    if len(files) != 1: raise ValueError('Expected exactly one lwIP213 PHY source')
    path = files[0]; source = path.read_text()
    if MARKER in source: return path
    changes = [
        ('#define PHY_REALTEK_IDENTIFIER', MARKER + '\n#define PHY_JL2121_IDENTIFIER 0x937c\nextern u32_t zqnn_jl2121_speed(XEmacPs *, u32_t);\n#define PHY_REALTEK_IDENTIFIER'),
        ('(phy_reg != PHY_ADI_IDENTIFIER)', '(phy_reg != PHY_ADI_IDENTIFIER) &&\n                (phy_reg != PHY_JL2121_IDENTIFIER)'),
        ('if (phy_identity == PHY_TI_IDENTIFIER)', 'if (phy_identity == PHY_JL2121_IDENTIFIER) {\n        RetStatus = zqnn_jl2121_speed(xemacpsp, phy_addr);\n    } else if (phy_identity == PHY_TI_IDENTIFIER)'),
    ]
    for before, after in changes:
        if source.count(before) != 1: raise ValueError(f'Unexpected SDK PHY source anchor: {before}')
        source = source.replace(before, after, 1)
    path.write_text(source)
    return path
