"""Read-only audit of local Edge of Time files and diagnostic function coverage."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import struct
import tomllib

TITLE_ID = "415608B2"

def xex_info(path):
    data = path.read_bytes()
    def bounds(offset, size):
        if offset < 0 or size < 0 or offset + size > len(data):
            raise ValueError(f"{path.name}: truncated XEX field at {offset:#x}")
    bounds(0, 24)
    if data[:4] != b"XEX2":
        raise ValueError(f"{path.name}: expected XEX2")
    count = struct.unpack_from(">I", data, 20)[0]
    if count > 4096:
        raise ValueError(f"{path.name}: unreasonable optional-header count")
    bounds(24, count * 8)
    headers = dict(struct.unpack_from(">II", data, 24 + i * 8) for i in range(count))
    security = struct.unpack_from(">I", data, 16)[0]
    bounds(security, 0x114)
    result = {"file": path.name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
              "load_address": f"{struct.unpack_from('>I', data, security + 0x110)[0]:08X}",
              "image_size": struct.unpack_from(">I", data, security + 4)[0]}
    if 0x40006 in headers:
        at = headers[0x40006]
        bounds(at, 24)
        media, version, base_version, title = struct.unpack_from(">IIII", data, at)
        version_text = lambda v: f"{v >> 28}.{(v >> 16) & 4095}.{(v >> 8) & 255}.{v & 255}"
        result.update(title_id=f"{title:08X}", media_id=f"{media:08X}",
                      version=version_text(version), base_version=version_text(base_version))
    if 0x10100 in headers:
        result["entry_point"] = f"{headers[0x10100]:08X}"
    if 0x3FF in headers:
        at = headers[0x3FF]
        bounds(at, 8)
        _, enc, comp = struct.unpack_from(">IHH", data, at)
        result.update(encryption=enc, compression=comp)
    return result

def coverage(root, module, config_names):
    register = root / "out/disc-audit/generated" / module / "eot_disc_audit_register.cpp"
    if not register.exists():
        return {"status": "diagnostic codegen not available"}
    observed = {int(a, 16) for a in re.findall(r"SetFunction\((0x[0-9A-Fa-f]+),", register.read_text())}
    expected = {}
    for name in config_names:
        path = root / "sources/EdgeOfTimeRecomp/config" / name
        if path.exists():
            config = tomllib.loads(path.read_text(encoding="utf-8-sig"))
            for address, value in config.get("functions", {}).items():
                expected[int(address, 0)] = value.get("name", "(boundary only)")
    missing = [{"address": f"{a:08X}", "name": expected[a]} for a in sorted(expected.keys() - observed)]
    return {"discovered_functions": len(observed), "upstream_addresses": len(expected),
            "matching_boundaries": len(expected.keys() & observed), "missing_boundaries": missing,
            "interpretation": "Boundary overlap only; no byte identity, hook semantics or runtime compatibility proven."}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    root = args.root.resolve()
    game = root / "assets/game_root"
    modules = [xex_info(game / "Default.xex"), xex_info(game / "Data/GameLogic.dll")]
    if any(m.get("title_id") != TITLE_ID for m in modules):
        raise ValueError("Expected Edge of Time Xbox 360 title ID in both modules")
    entries = [{"path": p.relative_to(game).as_posix(), "bytes": p.stat().st_size}
               for p in sorted(game.rglob("*")) if p.is_file()]
    report = {"game": "Spider-Man: Edge of Time (Xbox 360)", "files": len(entries),
              "total_bytes": sum(f["bytes"] for f in entries), "modules": modules,
              "edition_status": "User supplied original disc; no title update supplied.",
              "runtime_compatibility": "UNVERIFIED",
              "upstream_function_boundary_coverage": {
                  "default": coverage(root, "default", ["reeot_default_xex.toml", "reeot_default_xex_boundaries.toml"]),
                  "gamelogic": coverage(root, "gamelogic", ["reeot_gamelogic.toml", "reeot_gamelogic_boundaries.toml"])},
              "inventory": entries}
    output = root / "out/reports/game-audit.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{len(entries)} files; {report['total_bytes']:,} bytes")
    for m in modules:
        print(f"{m['file']}: title {m['title_id']}, media {m['media_id']}, version {m['version']}, SHA256 {m['sha256']}")
    for module, c in report["upstream_function_boundary_coverage"].items():
        if "matching_boundaries" in c:
            print(f"{module}: {c['matching_boundaries']}/{c['upstream_addresses']} upstream addresses match discovered boundaries")
    print(f"Report: {output}")
    print("Runtime and upstream hook compatibility remain unverified.")

if __name__ == "__main__":
    main()
