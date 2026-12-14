"""Verify the recovered GameLogic interface entry in source and linked guest mapping."""
from pathlib import Path
import argparse, hashlib, json, os, re, shutil, struct, subprocess, sys
ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.4.20"
LEAF = 0x820AF7B8
LEAF_SHA = "d2f0489f015f9b0e90923e82c084e33cc329a81bf826a2b11cbc4b3daf7fe41a"

def sha(path):
    with path.open("rb") as f: return hashlib.file_digest(f, "sha256").hexdigest()

def body(address):
    gen = ROOT / "out/disc-audit/generated/default"
    partition = json.loads((gen / "codegen.partition.json").read_text(encoding="utf-8"))
    unit = partition["assignments"][f"{address:08X}"]
    path = gen / f"eot_disc_audit_recomp.{unit}.cpp"
    source = path.read_text(encoding="utf-8")
    start = source.index(f"DEFINE_REX_FUNC(sub_{address:08X})")
    return source[start:source.index("\n}", start) + 2], path

def interface_entries():
    """Track constants for this constructor, including lis/addi separated by >8 instructions.
    Branches invalidate constants; calls invalidate volatile registers. Values stored in r31's
    code-pointer slots are audited, excluding data and scratch stack stores.
    """
    source, _ = body(0x820B1AE0)
    regs, stores = {}, []
    for ins in re.findall(r"^\t// (.+)$", source, re.M):
        m = re.fullmatch(r"lis r(\d+),(-?\d+)", ins)
        if m: regs[int(m[1])] = (int(m[2]) << 16) & 0xffffffff; continue
        m = re.fullmatch(r"li r(\d+),(-?\d+)", ins)
        if m: regs[int(m[1])] = int(m[2]) & 0xffffffff; continue
        m = re.fullmatch(r"addi r(\d+),r(\d+),(-?\d+)", ins)
        if m:
            dest, src, imm = map(int, m.groups())
            if src == 0 or src in regs:
                regs[dest] = ((0 if src == 0 else regs[src]) + imm) & 0xffffffff
            else: regs.pop(dest, None)
            continue
        m = re.fullmatch(r"mr r(\d+),r(\d+)", ins)
        if m:
            dest, src = map(int, m.groups())
            if src in regs: regs[dest] = regs[src]
            else: regs.pop(dest, None)
            continue
        m = re.fullmatch(r"stw r(\d+),(\d+)\(r31\)", ins)
        if m:
            reg, offset = map(int, m.groups())
            value = regs.get(reg)
            if value is not None and 0x82080000 <= value < 0x8238e4ec:
                stores.append((offset, value))
            continue
        if ins.startswith(("bl ", "bctrl")):
            for reg in range(13): regs.pop(reg, None)
        elif ins.startswith("b"): regs.clear()
        elif not ins.startswith(("st", "cmp", "mt", "nop")):
            m = re.match(r"\S+ r(\d+)", ins)
            if m: regs.pop(int(m[1]), None)
    if len(stores) != 75 or (144, LEAF) not in stores:
        raise ValueError("Original 75-entry interface constructor changed")
    return stores

def read_elf_range(data, address, size):
    table = struct.unpack_from("<Q", data, 40)[0]
    stride, count = struct.unpack_from("<HH", data, 58)
    for index in range(count):
        row = struct.unpack_from("<IIQQQQIIQQ", data, table + index * stride)
        if row[1] != 8 and row[3] <= address and address + size <= row[3] + row[5]:
            return data[row[4] + address - row[3]:row[4] + address - row[3] + size]
    raise ValueError("Mapping range missing from executable")

def verify_current(elf, nm, nro=None):
    leaf, path = body(LEAF)
    image = (ROOT / "out/disc-audit/default_raw_image.bin").read_bytes()
    original = image[LEAF - 0x82000000:LEAF - 0x82000000 + 116]
    if hashlib.sha256(original).hexdigest() != LEAF_SHA:
        raise ValueError("Original-disc leaf bytes changed")
    instructions = re.findall(r"^\t// (.+)$", leaf, re.M)
    if len(instructions) != 29 or instructions[-1] != "blr ":
        raise ValueError("Recovered leaf is incomplete or contains padding")
    init = (ROOT / "out/disc-audit/generated/default/eot_disc_audit_init.cpp").read_text(encoding="utf-8")
    register = (ROOT / "out/disc-audit/generated/default/eot_disc_audit_register.cpp").read_text(encoding="utf-8")
    if init.count("{ 0x820AF7B8, sub_820AF7B8 }") != 1 or register.count("SetFunction(0x820AF7B8, sub_820AF7B8)") != 1:
        raise ValueError("Recovered leaf missing from generated registration")
    raw = subprocess.check_output([str(nm), "-S", "--defined-only", str(elf)], text=True)
    symbols = {}
    for line in raw.splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[2].isupper():
            symbols[fields[3]] = (int(fields[0], 16), int(fields[1], 16), fields[2])
    name = "sub_820AF7B8"
    original_symbol, alias = symbols.get("__imp__" + name), symbols.get(name)
    if not original_symbol or not alias or original_symbol[2] != "T" or alias[2] != "W" or alias[:2] != original_symbol[:2]:
        raise ValueError("Linked recovered leaf original/weak alias missing")
    mapping = symbols.get("PPCFuncMappings")
    if not mapping or mapping[2] != "D" or mapping[1] % 16:
        raise ValueError("Main guest mapping absent")
    values = dict(struct.iter_unpack("<QQ", read_elf_range(elf.read_bytes(), mapping[0], mapping[1])))
    if nro is not None:
        file = nro.read_bytes()
        for start, length in ((mapping[0], mapping[1]), (original_symbol[0], original_symbol[1])):
            if file[start:start+length] != read_elf_range(elf.read_bytes(), start, length):
                raise ValueError("NRO recovered code/mapping differs from ELF")
    audited = []
    for offset, target in interface_entries():
        entry = symbols.get(f"sub_{target:08X}")
        if not entry or values.get(target) != entry[0]:
            raise ValueError(f"Interface slot +{offset} / 0x{target:08X} absent from linked mapping")
        audited.append({"object_offset": offset, "guest_address": f"0x{target:08X}", "host_address": hex(entry[0])})
    return {"recovered_guest_address": "0x820AF7B8", "original_ppc_sha256": LEAF_SHA,
            "original_ppc_bytes": 116, "original_instruction_count": 29,
            "generated_leaf_sha256": hashlib.sha256(leaf.encode()).hexdigest(),
            "generated_source": path.relative_to(ROOT).as_posix(), "original_weak_alias_same_address": True,
            "nro_recovered_code_and_mapping_match_elf": nro is not None,
            "main_registered_functions": len(values) - 1, "interface_slots_verified": audited}

def run_leaf_test(clang, dest):
    leaf, _ = body(LEAF)
    pch = (ROOT / "out/disc-audit/generated/default/eot_disc_audit_pch.h").read_text(encoding="utf-8")
    start = pch.index("#if REX_PLATFORM_WIN32")
    macros = pch[start:pch.index("#define REX_MEMORY_SIZE", start)]
    (dest / "generated-leaf.inc").write_text(leaf + "\n", encoding="utf-8")
    (dest / "guest-memory-macros.inc").write_text(macros, encoding="utf-8")
    test = ROOT / "tools/native_interface_leaf_test.cpp"
    copy = dest / test.name
    shutil.copy2(test, copy)
    exe = dest / "generated-leaf-test.exe"
    subprocess.run([str(clang), "-std=c++23", "-O2", "-ffp-contract=off", "-fno-strict-aliasing",
        "-I" + str(ROOT / "sources/sa2-nx/sdk/include"),
        "-I" + str(ROOT / "sources/sa2-nx/sdk/thirdparty/simde"), str(copy), "-o", str(exe)], check=True)
    output = subprocess.check_output([str(exe), str(ROOT / "out/disc-audit/default_raw_image.bin")], text=True)
    if "PASS: 120072 actual generated-leaf cases" not in output:
        raise ValueError("Original generated-leaf behavior failed")
    (dest / "leaf-test-result.txt").write_text(output, encoding="utf-8")
    return {"cases": 120072, "actual_generated_leaf": True, "sdk_registers_and_original_memory_macros": True,
            "invalid_and_equal_values_leave_state_unchanged": True, "generation_wrap_and_abi": True,
            "test_source_sha256": sha(test), "result": output.strip(), "scope": "host; hardware scene unverified"}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", type=Path, default=ROOT / "out/boot-switch")
    ap.add_argument("--devkitpro", type=Path, default=Path(os.environ.get("DEVKITPRO", "/opt/devkitpro")))
    ap.add_argument("--clang", type=Path, default=Path("C:/Program Files/LLVM/bin/clang++.exe"))
    args = ap.parse_args()
    nm = args.devkitpro / "devkitA64/bin" / ("aarch64-none-elf-nm.exe" if os.name == "nt" else "aarch64-none-elf-nm")
    old = ROOT / "out/reports/native-boot-0.4.3"
    receipt = json.loads((old / "native-boot-build.json").read_text(encoding="utf-8"))
    if sha(old / "eot_native_boot") != receipt["elf_sha256"]:
        raise ValueError("Historical 0.4.3 binary changed")
    rejected = False
    try: verify_current(old / "eot_native_boot", nm)
    except ValueError as error: rejected = "Linked recovered leaf original/weak alias missing" in str(error)
    if not rejected: raise ValueError("Known crashing 0.4.3 was accepted")
    elf, nro = args.build / "eot_native_boot", args.build / "eot_native_boot.nro"
    current = verify_current(elf, nm, nro)
    dest = ROOT / f"out/reports/native-interface-{VERSION}"
    dest.mkdir(parents=True, exist_ok=True)
    host = run_leaf_test(args.clang, dest)
    report = {"version": VERSION, "elf_sha256": sha(elf), "nro_sha256": sha(nro),
              "old_0_4_3_elf_sha256": receipt["elf_sha256"], "known_crashing_0_4_3_rejected": rejected,
              "current": current, "host_behavior": host, "hardware_result": "unverified"}
    (ROOT / "out/reports/native-interface-regression.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PASS: 0.4.3 rejected; 75 interface slots registered in linked 0.4.18; 120072 leaf cases passed")
if __name__ == "__main__":
    try: main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, struct.error) as error:
        sys.exit("FAIL: " + str(error))
