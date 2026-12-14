"""Check actual AArch64 instructions for the Horizon native CPU counter fix."""
from pathlib import Path
import argparse, hashlib, json, os, struct, subprocess, sys
ROOT = Path(__file__).resolve().parents[1]
VIRTUAL = 0xd53be040
PHYSICAL = 0xd53be020
FREQUENCY = 0xd53be000
MASK = 0xffffffe0

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def instruction_counts(data):
    result = {"cntvct_el0": 0, "cntpct_el0": 0, "cntfrq_el0": 0}
    for (word,) in struct.iter_unpack("<I", data):
        register = word & MASK
        for name, encoding in (("cntvct_el0", VIRTUAL), ("cntpct_el0", PHYSICAL),
                               ("cntfrq_el0", FREQUENCY)):
            if register == encoding:
                result[name] += 1
    return result

def executable_counts(image):
    table = struct.unpack_from("<Q", image, 40)[0]
    stride, count = struct.unpack_from("<HH", image, 58)
    total = {"cntvct_el0": 0, "cntpct_el0": 0, "cntfrq_el0": 0}
    for index in range(count):
        row = struct.unpack_from("<IIQQQQIIQQ", image, table + index * stride)
        _, kind, flags, _, offset, size, *_ = row
        if flags & 4 and kind != 8:
            assert size % 4 == 0
            counts = instruction_counts(image[offset:offset + size])
            for name, value in counts.items():
                total[name] += value
    return total

def disassemble(objdump, elf, function):
    return subprocess.check_output([str(objdump), "-d", "--demangle",
                                   "--disassemble=" + function, str(elf)], text=True)

def verify_current(elf, nro, objdump):
    counts = executable_counts(elf.read_bytes())
    if counts["cntvct_el0"]:
        raise ValueError("Trapping virtual counter remains in linked executable code")
    if not counts["cntpct_el0"] or not counts["cntfrq_el0"]:
        raise ValueError("Physical system counter or its frequency missing from linked code")
    image = nro.read_bytes()
    start, size = struct.unpack_from("<II", image, 0x20)
    nro_counts = instruction_counts(image[start:start + size])
    if counts != nro_counts:
        raise ValueError("NRO and ELF counter instruction counts differ")
    worker = disassemble(objdump, elf, "eot::gpu::(anonymous namespace)::WorkerMain()")
    frequency = disassemble(objdump, elf, "eot::gpu::PerfMsPerTickSlow()")
    if "cntpct_el0" not in worker or "cntvct_el0" in worker:
        raise ValueError("Native worker does not read the Horizon physical counter")
    if "cntfrq_el0" not in frequency or "std::chrono::" in frequency:
        raise ValueError("Native CPU tick conversion is not using the system counter frequency")
    return {"instruction_counts": counts, "nro_text_matches_elf": True,
            "worker_counter": "libnx armGetSystemTick / CNTPCT_EL0",
            "milliseconds_per_tick": "1000.0 / libnx armGetSystemTickFreq / CNTFRQ_EL0",
            "worker_counter_verified_in_linked_code": True,
            "frequency_verified_in_linked_code": True}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", type=Path, default=ROOT / "out/boot-switch")
    ap.add_argument("--devkitpro", type=Path, default=Path(os.environ.get("DEVKITPRO", "/opt/devkitpro")))
    args = ap.parse_args()
    suffix = ".exe" if os.name == "nt" else ""
    objdump = args.devkitpro / "devkitA64/bin" / ("aarch64-none-elf-objdump" + suffix)
    old = ROOT / "out/reports/native-boot-0.4.1"
    elf, nro = args.build / "eot_native_boot", args.build / "eot_native_boot.nro"
    old_receipt = json.loads((old / "native-boot-build.json").read_text())
    assert sha(old / elf.name) == old_receipt["elf_sha256"]
    assert sha(old / nro.name) == old_receipt["nro_sha256"]
    old_counts = executable_counts((old / elf.name).read_bytes())
    assert old_counts["cntvct_el0"] > 0
    old_rejected = False
    try:
        verify_current(old / elf.name, old / nro.name, objdump)
    except ValueError as error:
        old_rejected = "Trapping virtual counter" in str(error)
    assert old_rejected, "Regression check accepted the known crashing 0.4.1"
    current = verify_current(elf, nro, objdump)
    dest = ROOT / "out/reports/native-counter-0.4.20"
    dest.mkdir(parents=True, exist_ok=True)
    for version, source in (("0.4.1", old / elf.name), ("0.4.20", elf)):
        for name, function in (("worker", "eot::gpu::(anonymous namespace)::WorkerMain()"),
                               ("frequency", "eot::gpu::PerfMsPerTickSlow()")):
            (dest / f"{name}-{version}.asm").write_text(
                disassemble(objdump, source, function), encoding="utf-8")
    report = {"version": "0.4.20", "old_0_4_1_elf_sha256": old_receipt["elf_sha256"],
              "old_0_4_1_instruction_counts": old_counts,
              "known_crashing_old_binary_rejected": old_rejected,
              "elf_sha256": sha(elf), "nro_sha256": sha(nro),
              "current": current, "hardware_result": "unverified"}
    (ROOT / "out/reports/native-counter-regression.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PASS: known crashing 0.4.1 rejected; 0.4.20 ELF/NRO have no CNTVCT instructions")
    print(json.dumps(current, indent=2))

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, AssertionError, subprocess.SubprocessError, struct.error) as error:
        sys.exit("FAIL: " + str(error))
