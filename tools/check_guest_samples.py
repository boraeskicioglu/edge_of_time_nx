"""Check real generated ARM64 objects: strong original and weak hook symbols."""
from pathlib import Path
import argparse
import os
import struct
import subprocess

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    ap.add_argument("--devkitpro", type=Path, default=Path(os.environ.get("DEVKITPRO", "/opt/devkitpro")))
    args = ap.parse_args()
    suffix = ".exe" if os.name == "nt" else ""
    nm = args.devkitpro / "devkitA64/bin" / ("aarch64-none-elf-nm" + suffix)
    for module in ("default", "gamelogic"):
        path = args.root / "out/disc-audit" / f"{module}-sample.o"
        data = path.read_bytes()
        if data[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<HH", data, 16) != (1, 183):
            raise ValueError(f"{module}: expected AArch64 relocatable ELF64")
        text = subprocess.check_output([str(nm), str(path)], text=True)
        symbols = {}
        for line in text.splitlines():
            fields = line.split()
            if len(fields) == 3:
                symbols[fields[2]] = (fields[0], fields[1])
        count = 0
        for name, (address, kind) in symbols.items():
            if name.startswith("sub_"):
                original = symbols.get("__imp__" + name)
                if kind != "W" or original != (address, "T"):
                    raise ValueError(f"{module}: missing same-address strong original/weak alias for {name}")
                count += 1
        if not count:
            raise ValueError(f"{module}: no generated guest hook aliases found")
        print(f"PASS {module}: ARM64 object, {count} original/weak alias pairs")

if __name__ == "__main__":
    main()
