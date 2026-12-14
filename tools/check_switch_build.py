"""Validate Switch ELF/NRO startup and the actual Plume/NVK linkage."""
from pathlib import Path
import argparse
import os
import struct
import subprocess
import sys

PLATFORM_ID = b"Platform test only; this does not run the game."
GPU_ID = b"GPU test only; this does not run the game."

def require(condition, message):
    if not condition:
        raise ValueError(message)

def validate_elf(data):
    require(len(data) >= 64 and data[:6] == b"\x7fELF\x02\x01", "Expected a little-endian ELF64")
    kind, machine = struct.unpack_from("<HH", data, 16)
    require(kind == 3 and machine == 183, "Expected AArch64 position-independent executable")
    require(struct.unpack_from("<Q", data, 24)[0] == 0, "ELF entry must be address zero")

def validate_nro(data, identity=PLATFORM_ID):
    require(len(data) >= 0x80 and data[0x10:0x14] == b"NRO0", "Missing NRO0 header")
    size = struct.unpack_from("<I", data, 0x18)[0]
    require(0x80 <= size <= len(data), "Invalid NRO segment size")
    previous_end = 0
    for at in (0x20, 0x28, 0x30):
        offset, length = struct.unpack_from("<II", data, at)
        require(offset >= previous_end and offset + length <= size, "Invalid or overlapping NRO segments")
        previous_end = offset + length
    require(data[size:size + 4] == b"ASET", "Missing NRO asset header")
    require(len(data) >= size + 0x38, "Truncated NRO asset header")
    for at in (size + 8, size + 24, size + 40):
        offset, length = struct.unpack_from("<QQ", data, at)
        require(length == 0 or (offset >= 0x38 and size + offset + length <= len(data)), "Invalid NRO asset range")
    require(identity in data, "Probe identity missing")

def check_executable(build, nm, name, identity):
    elf, nro = build / (name + ".elf"), build / (name + ".nro")
    validate_elf(elf.read_bytes())
    validate_nro(nro.read_bytes(), identity)
    symbols = subprocess.check_output([str(nm), str(elf)], text=True)
    start = [line.split()[0] for line in symbols.splitlines() if line.endswith(" _start")]
    require(start and int(start[0], 16) == 0, "_start must be address zero")
    require(not any(len(line.split()) >= 2 and line.split()[-2] == "U"
                    for line in symbols.splitlines()), "Unresolved symbols in executable")
    print(f"PASS: {name}: AArch64 ELF; _start=0; NRO segments/assets valid ({nro.stat().st_size} bytes)")
    return symbols

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=Path("out/nx"))
    parser.add_argument("--devkitpro", type=Path, default=Path(os.environ.get("DEVKITPRO", "/opt/devkitpro")))
    args = parser.parse_args()
    suffix = ".exe" if os.name == "nt" else ""
    nm = args.devkitpro / "devkitA64/bin" / ("aarch64-none-elf-nm" + suffix)
    check_executable(args.build, nm, "eot-nx-probe", PLATFORM_ID)
    cache = (args.build / "CMakeCache.txt").read_text(encoding="utf-8")
    gpu = "EOT_BUILD_GPU_PROBE:BOOL=ON" in cache
    if "EOT_BUILD_PLUME_CHECK:BOOL=ON" in cache or gpu:
        plume = args.build / "plume/libplume.a"
        require(plume.is_file(), "Plume was requested but its archive is missing")
        undefined = subprocess.check_output([str(nm), "-u", str(plume)], text=True)
        require(not any(line.rstrip().endswith(" " + name) for line in undefined.splitlines()
                        for name in ("dlopen", "dlsym", "dlclose")), "Dynamic loader remains in Plume")
        defined = subprocess.check_output([str(nm), "-g", "--defined-only", str(plume)], text=True)
        require("_ZN4volk21vkGetInstanceProcAddrE" in defined, "Volk must use its C++ namespace")
        require(not any(line.rstrip().endswith(" vkGetInstanceProcAddr") for line in defined.splitlines()),
                "Volk collides with the NVK C entry point")
        print("Plume: ARM64 archive, namespaced Volk, no dynamic loader dependency")
    if gpu:
        symbols = check_executable(args.build, nm, "eot-nx-gpu-probe", GPU_ID)
        require(any(line.endswith(" vkGetInstanceProcAddr") and line.split()[-2] in ("T", "t")
                    for line in symbols.splitlines()), "Real static NVK loader entry point missing")
        require("_ZN4volk21vkGetInstanceProcAddrE" in symbols, "Namespaced Plume loader missing")
        require("nak_compile_shader" in symbols, "Real NAK shader compiler missing")
        require(any(line.endswith(" __libnx_exception_handler") and line.split()[-2] == "T"
                    for line in symbols.splitlines()), "Strong CPU exception handler missing")
        sized = subprocess.check_output([str(nm), "-S", str(args.build / "eot-nx-gpu-probe.elf")], text=True)
        stack = [line.split() for line in sized.splitlines() if line.endswith(" __nx_exception_stack")]
        require(stack and stack[0][-2] == "B" and int(stack[0][1], 16) == 64 * 1024,
                "CPU exception stack override must be 64 KiB")
        require(b"No CPU exception captured in this run." in (args.build / "eot-nx-gpu-probe.nro").read_bytes(),
                "CPU crash report identity missing")
        print("NVK: C loader and NAK compiler linked alongside namespaced Volk")
        print("CPU diagnostics: strong libnx handler and 64 KiB exception stack linked")
    print("Build verification only. GPU execution requires the console test.")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"FAIL: {error}")
