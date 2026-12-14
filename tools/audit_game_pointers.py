"""Audit EOT's locked disc modules using the pinned SA2 pointer-audit tool.
Run dump_disc_images.py first. Candidates need disassembly review before use.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sources/sa2-nx/tools"))
import pointer_audit
pointer_audit.ROOT = str(ROOT)
pointer_audit.MODULES = {
    "default": ("out/disc-audit/default_raw_image.bin", 0x82000000,
                0x82080000, 0x8238E4EC, "out/disc-audit/generated/default"),
    "gamelogic": ("out/disc-audit/gamelogic_image.bin", 0x88080000,
                 0x880A0000, 0x883B7D44, "out/disc-audit/generated/gamelogic"),
}
if __name__ == "__main__":
    pointer_audit.main()
