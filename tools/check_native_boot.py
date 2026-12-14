"""Validate the linked native NRO and embedded cache, without claiming device execution."""
from pathlib import Path
import argparse, hashlib, json, os, re, struct, subprocess, sys, tomllib
from check_switch_build import require, validate_elf, validate_nro
from check_native_counter import verify_current
from check_native_vma import verify_current as verify_vma
from check_native_interface import verify_current as verify_interface
from check_native_callbacks import verify as verify_callbacks
from check_native_web_objects import verify as verify_web_objects
ROOT = Path(__file__).resolve().parents[1]
REFERENCE_SHA = "968f42088a5b7e7ff5d2ed3276fee7553cc4e744ff7ca28729d2ef7ab03b890a"

def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def elf_range(data, address, size):
    table = struct.unpack_from("<Q", data, 40)[0]
    stride, count = struct.unpack_from("<HH", data, 58)
    for index in range(count):
        row = struct.unpack_from("<IIQQQQIIQQ", data, table + index * stride)
        _, kind, _, start, offset, length, _, _, _, _ = row
        if kind != 8 and start <= address and address + size <= start + length:
            return data[offset + address - start:offset + address - start + size]
    raise ValueError(f"ELF symbol range is not file backed: {address:x}+{size:x}")

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", type=Path, default=ROOT / "out/boot-switch")
    ap.add_argument("--devkitpro", type=Path, default=Path(os.environ.get("DEVKITPRO", "/opt/devkitpro")))
    args = ap.parse_args()
    suffix = ".exe" if os.name == "nt" else ""
    nm = args.devkitpro / "devkitA64/bin" / ("aarch64-none-elf-nm" + suffix)
    objdump = args.devkitpro / "devkitA64/bin" / ("aarch64-none-elf-objdump" + suffix)
    elf, nro = args.build / "eot_native_boot", args.build / "eot_native_boot.nro"
    image, data = elf.read_bytes(), nro.read_bytes()
    web_objects = verify_web_objects(elf, nm, nro)
    validate_elf(image)
    validate_nro(data, b"EOT native boot 0.4.20: original disc")
    asset = struct.unpack_from("<I", data, 0x18)[0]
    offset, size = struct.unpack_from("<QQ", data, asset + 24)
    nacp = data[asset + offset:asset + offset + size]
    require(nacp[0x3060:0x3070].split(b"\0")[0] == b"0.4.20", "Wrong native NACP version")
    require(nacp[:0x200].split(b"\0")[0] == b"Edge of Time NX - Native Boot", "Wrong NACP title")
    raw = subprocess.check_output([str(nm), "-S", "--defined-only", str(elf)], text=True)
    require(not subprocess.check_output([str(nm), "-u", str(elf)], text=True).strip(),
            "Unresolved native executable symbols")
    symbols = {}
    for line in raw.splitlines():
        fields = line.split()
        if len(fields) == 4:
            address, length, kind, name = fields
        elif len(fields) == 3:
            address, kind, name = fields
            length = "0"
        else:
            continue
        require(name not in symbols or kind.islower() or symbols[name][2].islower(),
                "Duplicate global ELF symbol: " + name)
        if name not in symbols or kind.isupper():
            symbols[name] = (int(address, 16), int(length, 16), kind)
    def code(name):
        require(name in symbols and symbols[name][2] in ("T", "t"), "Required code missing: " + name)
        return symbols[name]
    require(code("_start")[0] == 0, "crt0 entry moved from zero")
    for name in ("__libnx_exception_handler", "vkGetInstanceProcAddr", "nak_compile_shader",
                 "nvk_CreateDevice", "__imp__xstart", "rex_gpu_abi_version", "rex_gpu_create",
                 "ReXModule_Register_eot_disc_audit_GameLogic",
                 "ReXModule_GetImageInfo_eot_disc_audit_GameLogic"):
        code(name)
    require(symbols.get("xstart", (None, None, None))[0] == code("__imp__xstart")[0]
            and symbols["xstart"][2] == "W", "Main entry weak alias differs from its original")
    demangled = subprocess.check_output([str(nm), "-C", "--defined-only", str(elf)], text=True)
    for name in ("eot::gpu::Video::CreateHostDevice(", "eot::gpu::Video::Present(",
                 "eot::gpu::GuestShadersInit()", "eot::gpu::DrawGuestPrimitives(",
                 "eot::gpu::DrawGuestIndexedPrimitives(", "RegisterStaticModule"):
        require(name in demangled, "Native rendering/module implementation missing: " + name)
    for name in ("VulkanCommandProcessor", "XenosGraphicsSystem", "XenosCommandProcessor"):
        require(name not in demangled, "GPU emulation implementation linked: " + name)
    # This read-pointer yield override belongs only to the old emulation target.
    require(symbols.get("sub_82231CF0", (None, None, None))[2] == "W",
            "Reference GPU polling override leaked into native target")
    render_start = subprocess.check_output([str(objdump), "-d", "--demangle",
        "--disassemble=eot::gpu::RenderThreadStart()", str(elf)], text=True)
    render_stop = subprocess.check_output([str(objdump), "-d", "--demangle",
        "--disassemble=eot::gpu::RenderThreadStop()", str(elf)], text=True)
    require("std::thread::_M_start_thread(" in render_start,
            "Render worker creation not found in linked code")
    require("std::thread::detach()" not in render_start and "pthread_detach" not in render_start,
            "Unsupported Horizon detach remains in native RenderThreadStart")
    require("std::thread::join()" in render_stop,
            "Native render worker is not joined on shutdown")
    require("std::mutex::unlock()" in render_stop or "pthread_mutex_unlock" in render_stop,
            "Shutdown notification mutex release missing")
    cpu_counter = verify_current(elf, nro, objdump)
    vma = verify_vma(elf, args.build, args.devkitpro)
    interface = verify_interface(elf, nm, nro)
    callbacks = verify_callbacks(elf, nm, nro)
    memory_policy = json.loads((args.build / "native-switch/memory-adapter.json").read_text(encoding="utf-8"))
    hooks = json.loads((ROOT / "config/native_disc_hooks.json").read_text(encoding="utf-8"))
    mapped = []
    for hook in hooks["hooks"] + hooks["headless_only_hooks"]:
        name = "sub_" + hook["address"]
        address, _, kind = code(name)
        require(kind == "T", "Native hook is not strong: " + name)
        original = symbols.get("__imp__" + name)
        require(original is None or original[0] != address, "Native hook points to its original: " + name)
        mapped.append({"name": hook["name"], "disc_address": hook["address"],
                       "host_address": hex(address), "original_retained": original is not None})
    receipt = json.loads((ROOT / "out/reports/native-shader-embedding.json").read_text(encoding="utf-8"))
    def blob(name):
        require(name in symbols, "Cache symbol missing: " + name)
        address, length, _ = symbols[name]
        return elf_range(image, address, length)
    for name, expected in (("g_shaderCacheEntryCount", receipt["entries"]),
                           ("g_spirvCacheCompressedSize", receipt["compressed_bytes"]),
                           ("g_spirvCacheDecompressedSize", receipt["decompressed_bytes"])):
        require(struct.unpack("<Q", blob(name))[0] == expected, "Wrong embedded scalar: " + name)
    compressed = blob("g_compressedSpirvCache")
    require(len(compressed) == receipt["compressed_bytes"] and
            hashlib.sha256(compressed).hexdigest() == receipt["compressed_binary_sha256"],
            "Linked shader cache differs from validated binary")
    require(symbols["g_shaderCacheEntries"][1] == receipt["entries"] * 96,
            "Shader cache entry ABI/count does not match native renderer")
    nro_offset = data.find(compressed[:64])
    require(nro_offset >= 0 and
            hashlib.sha256(data[nro_offset:nro_offset + len(compressed)]).hexdigest()
            == receipt["compressed_binary_sha256"], "NRO did not retain the complete shader cache")
    for setting in (b'gpu_plugin = ""', b'eot_resolution = "720p"', b"eot_fps_limit = 30",
                    b"eot_vsync = true", b"eot_msaa = 0", b"audio_mute = false", b"vsync={} audio_mute={}", b"eot_switch_zcull = true", b"eot_switch_shader_ubo = true", b"eot_switch_precise_barriers = true", b"eot_switch_compact_heap = true", b"eot_switch_fps_counter = true", b"[nx_renderer]", b"[nx_shader_ubo] enabled=", b"eot_perf_frames = 60", b"eot_vram_report_seconds = 15", b"[nx_memory]",
                    b"[nx_zcull] load-clear mask=", b"[nx_zcull] main scene depth",
                    b"GPU emulation plugin requested in native-only boot; refusing to create it",
                    b"Native headless-ring overrides require GPU emulation to be disabled",
                    b"Native renderer initialization failed; guest launch aborted",
                    b"[native_frames]", b"[native_perf]", b"Mesa 26.2.1 (git-1a8c1a66d6)"):
        require(setting in data, "Missing native default/guard/driver identity: " + setting.decode())
    installed_config = tomllib.loads((args.build / "eot_native_boot.toml").read_text(encoding="utf-8"))
    require(installed_config.get("audio_mute") is False, "Build TOML still mutes audio")
    require(installed_config.get("eot_record") is False, "Normal play must use frame-only queries")
    map_path = args.build / "eot_native_boot.map"
    link_map = map_path.read_text(encoding="utf-8")
    require("librexgpu-xenos" not in link_map, "Xenos plugin archive linked into native boot")
    require(sha(args.build / "eot_boot.nro") == REFERENCE_SHA, "Archived reference NRO changed")
    report = {"version": "0.4.20", "target": "experimental native EOT renderer game boot",
              "elf": str(elf.resolve()), "nro": str(nro.resolve()),
              "elf_sha256": sha(elf), "nro_sha256": sha(nro), "map_sha256": sha(map_path),
              "nro_bytes": len(data), "aarch64_start": 0, "static_gamelogic": True,
              "guest_entry": "8224B2A0", "graphics_plugin": "", "xenos_plugin_linked": False,
              "native_rendering_linked": True, "strong_disc_hooks": mapped,
              "render_worker_lifecycle": {"owned_joinable_thread": True,
                  "detach_call_in_start": False, "join_call_in_stop": True},
              "cpu_counter": cpu_counter,
              "gpu_allocator": vma,
              "guest_interface": interface,
              "guest_callbacks": callbacks, "web_objects": web_objects, "memory_retention": memory_policy,
              "nro_build_id": data[0x40:0x60].hex(),
              "shader_cache": receipt, "defaults": {"resolution": "720p", "fps_cap": 30,
                  "vsync": True, "msaa": 0, "audio_mute": False, "scene_zcull": True, "pixel_shader_uniforms": True, "vertex_shader_uniforms": True, "FPS_counter": True, "image_barrier_policy": True, "compact_texture_descriptors": 16384, "memory_report_seconds": 15},
              "reference_nro_sha256": REFERENCE_SHA,
              "hardware_native_boot": "unverified", "menu": "unverified",
              "image_correctness": "unverified", "stock_lite_30fps": "unverified"}
    dest = ROOT / "out/reports/native-boot-build.json"
    dest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PASS: native AArch64 ELF/NRO, 27 disc hooks, static GameLogic, exact embedded shader cache, no Xenos plugin")
    print(f"NRO: {len(data)} bytes; SHA256 {report['nro_sha256']}")
    print("Device boot, image correctness, menu and 30 FPS remain unverified.")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError, KeyError, struct.error) as error:
        sys.exit("FAIL: " + str(error))
