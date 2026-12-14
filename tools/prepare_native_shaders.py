"""Extract only unique EOT shader containers for the native renderer's offline compiler."""
from pathlib import Path
import argparse, hashlib, json, struct, subprocess, sys, tempfile

ROOT = Path(__file__).resolve().parents[1]
DISC = {"Default.xex": "dd95da823f100c083629d410f276b2799d8847acb0137c7baaff1d8b176bc3c9",
        "Data/GameLogic.dll": "c93f64a58b91ac4f2ea64f3f79a7e84135241d7d4846f14569928e0a89a7d63b"}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def containers(data):
    offset = 0
    while True:
        offset = data.find(bytes.fromhex("102a11"), offset)
        if offset < 0:
            return
        begin = offset
        offset += 1
        if begin % 4 or len(data) - begin < 36:
            continue
        fields = struct.unpack_from(">9I", data, begin)
        flags, virtual, physical, _, constants, definitions, shader, end1, end2 = fields
        size = virtual + physical
        if flags & 0xffffff00 != 0x102a1100 or virtual < 36 or physical == 0:
            continue
        if size > len(data) - begin or end1 or end2:
            continue
        if shader >= virtual or constants >= virtual or definitions >= virtual:
            continue
        if shader + 24 > virtual:
            continue
        micro_offset, micro_size = struct.unpack_from(">2I", data, begin + shader)
        if not micro_size or micro_offset + micro_size > physical:
            continue
        yield begin, data[begin:begin + size], bool(flags & 0xff)
        offset = begin + size

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game-root", type=Path, default=ROOT / "assets/game_root")
    ap.add_argument("--compile", action="store_true", help="Prepare the full package + executable SPIR-V cache and validate every shader")
    args = ap.parse_args()
    for name, expected in DISC.items():
        if sha(args.game_root / name) != expected:
            sys.exit("FAIL: native shader preparation requires the reviewed original disc")
    unpacker = ROOT / "out/native-tools/pkz/pkztool.exe"
    compiler = ROOT / "out/native-tools/xenos/XenosRecomp/XenosRecomp.exe"
    if not unpacker.is_file() or (args.compile and not compiler.is_file()):
        sys.exit("Run tools/build_native_tools.ps1 first")
    target = ROOT / "out/native/shader-containers"
    manifest_path = ROOT / "out/reports/native-shader-inputs.json"
    target.mkdir(parents=True, exist_ok=True)
    packages = sorted(args.game_root.rglob("*.pkz"))
    inputs = {str(p.relative_to(args.game_root)): sha(p) for p in packages}
    manifest = None
    if manifest_path.is_file():
        saved = json.loads(manifest_path.read_text(encoding="utf-8"))
        if saved["package_sha256"] == inputs and saved["pkztool_sha256"] == sha(unpacker):
            if {p.name for p in target.glob("*.bin")} == set(saved["containers"]) and all(
                    sha(target / name) == meta["sha256"] for name, meta in saved["containers"].items()):
                manifest = saved
    if manifest is None:
        if any(target.iterdir()):
            sys.exit("FAIL: shader input directory is not empty and no matching verified receipt exists")
        manifest = {"disc": DISC, "package_sha256": inputs, "pkztool_sha256": sha(unpacker),
                    "packages": [], "containers": {}, "shader_container_format": "pinned EOT XenosRecomp big-endian container"}
        work = ROOT / "out/native/unpack-work"
        work.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="pkz-", dir=work) as tmp:
            raw = Path(tmp) / "package.pak"
            for index, package in enumerate(packages, 1):
                result = subprocess.run([str(unpacker), "unpack", str(package), str(raw)],
                                        capture_output=True, text=True)
                if result.returncode:
                    sys.exit(f"FAIL: {package.name}: {result.stderr}")
                data = raw.read_bytes()
                rows = []
                for offset, blob, vertex in containers(data):
                    digest = hashlib.sha256(blob).hexdigest()
                    name = digest + ".bin"
                    destination = target / name
                    if not destination.exists():
                        destination.write_bytes(blob)
                        manifest["containers"][name] = {"sha256": digest, "bytes": len(blob),
                                                       "stage": "vertex" if vertex else "pixel"}
                    elif destination.read_bytes() != blob:
                        raise ValueError("Shader container hash collision")
                    rows.append({"offset": offset, "container": name})
                manifest["packages"].append({"name": str(package.relative_to(args.game_root)),
                    "raw_bytes": len(data), "raw_sha256": hashlib.sha256(data).hexdigest(), "shaders": rows})
                print(f"{index}/{len(packages)} {package.name}: {len(rows)} containers; {len(manifest['containers'])} unique", flush=True)
        if not manifest["containers"]:
            sys.exit("FAIL: no validated shader containers found")
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {len(packages)} packages and {len(manifest['containers'])} unique shader containers", flush=True)
    if args.compile:
        subprocess.run([sys.executable, str(ROOT / "tools/prepare_native_cache.py")], check=True)

if __name__ == "__main__":
    main()
