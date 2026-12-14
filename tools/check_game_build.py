"""Check the real guest/bootstrap NRO, without claiming game execution."""
from pathlib import Path
import argparse, hashlib, json, os, re, struct, subprocess
from check_switch_build import require, validate_elf, validate_nro

ROOT = Path(__file__).resolve().parents[1]

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", type=Path, default=ROOT / "out/boot-switch")
    ap.add_argument("--devkitpro", type=Path, default=Path(os.environ.get("DEVKITPRO", "/opt/devkitpro")))
    args = ap.parse_args()
    suffix = ".exe" if os.name == "nt" else ""
    nm = args.devkitpro / "devkitA64/bin" / ("aarch64-none-elf-nm" + suffix)
    elf, nro = args.build / "eot_boot", args.build / "eot_boot.nro"
    validate_elf(elf.read_bytes())
    data = nro.read_bytes()
    validate_nro(data, b"EOT boot 0.3.2: original disc")
    asset_start = struct.unpack_from("<I", data, 0x18)[0]
    nacp_offset, nacp_size = struct.unpack_from("<QQ", data, asset_start + 24)
    nacp = data[asset_start + nacp_offset:asset_start + nacp_offset + nacp_size]
    require(b"0.3.2" + bytes([0]) in nacp, "Wrong NACP version metadata")
    symbols = subprocess.check_output([str(nm), str(elf)], text=True)
    start = [line.split()[0] for line in symbols.splitlines() if line.endswith(" _start")]
    require(start and int(start[0], 16) == 0, "crt0 _start moved from zero")
    require(not re.search(r"^\s+U ", symbols, re.M), "Unresolved host symbols")
    for name in ("__libnx_exception_handler", "vkGetInstanceProcAddr", "nak_compile_shader",
                 "__imp__xstart",
                 "ReXModule_Register_eot_disc_audit_GameLogic",
                 "ReXModule_GetImageInfo_eot_disc_audit_GameLogic"):
        require(any(line.endswith(" " + name) and line.split()[-2] in ("T", "t")
                    for line in symbols.splitlines()), "Required code missing: " + name)
    rows = [line.split() for line in symbols.splitlines()]
    main_entry = [row for row in rows if len(row) == 3 and row[1:] == ["T", "__imp__xstart"]]
    require(len(main_entry) == 1, "Main guest entry must have one strong global definition")
    require(any(len(row) == 3 and row == [main_entry[0][0], "W", "xstart"] for row in rows),
            "Main guest entry weak alias does not match original")
    for name in ("sub_82231CF0", "__imp__sub_82231CF0"):
        require(any(len(row) == 3 and row[1:] == ["T", name] for row in rows),
                "Strong GPU hook/original missing: " + name)
    hook = next(row[0] for row in rows if len(row) == 3 and row[1:] == ["T", "sub_82231CF0"])
    original = next(row[0] for row in rows if len(row) == 3 and row[1:] == ["T", "__imp__sub_82231CF0"])
    require(hook != original, "GPU poll hook did not override the weak alias")
    require("RegisterStaticModule" in symbols, "Static GameLogic registry missing")
    require("eot_disc_audit_GameLogic" in data.decode("latin1"), "GameLogic lookup name missing")
    for setting in (b"present_wait_acquisition_in_cpu = true",
                    b"vulkan_pipeline_creation_threads = 1",
                    b"switch_profile_stacks = true", b"eot_gpu_poll_yield = true",
                    b"eot_gpu_poll_sleep_us = 200"):
        require(setting in data, "Missing built-in diagnostic default: " + setting.decode())
    require(b"EOT stack sampling stopped after 30 s; passive counters continue" in data,
            "Bounded diagnostic profiler missing")
    require(b"active (10 ms, at most 30 s)" in data, "Wrong profiler sampling interval/window")
    require(b"Mesa 26.2.1 (git-1a8c1a66d6)" in data, "Wrong NVK source revision linked")
    report = {"version": "0.3.2", "target": "game bootstrap / reference Xenos GPU",
              "elf": str(elf.resolve()), "nro": str(nro.resolve()),
              "elf_sha256": hashlib.sha256(elf.read_bytes()).hexdigest(),
              "nro_sha256": hashlib.sha256(data).hexdigest(),
              "nro_bytes": len(data), "entry": 0,
              "static_gamelogic": True, "actual_guest_entry": "8224B2A0",
              "native_eot_renderer": False, "hardware_game_boot": "unverified",
              "diagnostic_build_defaults": {"stack_interval_ms": 10, "stack_window_seconds": 30,
                              "cpu_swapchain_acquisition": True, "pipeline_workers": 1, "gpu_poll_yield": True, "gpu_poll_sleep_us": 200},
              "mesa_driver": "26.2.1 (git-1a8c1a66d6)"}
    dest = ROOT / "out/reports/game-boot-build.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PASS: real PPC entry, static GameLogic, NVK/NAK, CPU handler, AArch64 startup/NRO")
    print("Build checks only; menu/gameplay and performance need runtime evidence.")

if __name__ == "__main__":
    main()
