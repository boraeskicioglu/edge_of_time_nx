"""Package the verified private native boot and archive matching crash symbols."""
from pathlib import Path
import hashlib, json, shutil, sys, zipfile, tomllib
ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.4.20"
def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
def copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
def main():
    build = ROOT / "out/boot-switch"
    receipt_path = ROOT / "out/reports/native-boot-build.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt["version"] != VERSION:
        raise ValueError("Native package and artifact receipt versions differ")
    for name, key in (("eot_native_boot", "elf_sha256"), ("eot_native_boot.nro", "nro_sha256"),
                      ("eot_native_boot.map", "map_sha256")):
        if sha(build / name) != receipt[key]:
            raise ValueError("Native artifact changed since validation: " + name)
    counter = json.loads((ROOT / "out/reports/native-counter-regression.json").read_text(encoding="utf-8"))
    if counter["version"] != VERSION or any(counter[key] != receipt[key]
            for key in ("elf_sha256", "nro_sha256")):
        raise ValueError("Counter regression report does not match the packaged executable")
    vma = json.loads((ROOT / "out/reports/native-vma-regression.json").read_text(encoding="utf-8"))
    if vma["version"] != VERSION or any(vma[key] != receipt[key]
            for key in ("elf_sha256", "nro_sha256")):
        raise ValueError("VMA regression report does not match the packaged executable")
    interface = json.loads((ROOT / "out/reports/native-interface-regression.json").read_text(encoding="utf-8"))
    if interface["version"] != VERSION or any(interface[key] != receipt[key]
            for key in ("elf_sha256", "nro_sha256")):
        raise ValueError("Interface regression does not match the packaged executable")
    if not interface["known_crashing_0_4_3_rejected"] or interface["host_behavior"]["cases"] != 120072:
        raise ValueError("Recovered interface entry was not tested")
    for kind, cases in (("callback", 9216), ("memory", 12)):
        proof = json.loads((ROOT / f"out/reports/native-{kind}-regression.json").read_text(encoding="utf-8"))
        if proof["version"] != VERSION or any(proof[key] != receipt[key] for key in ("elf_sha256", "nro_sha256")):
            raise ValueError(kind + " regression differs from the packaged executable")
        if proof["host_cases"] != cases:
            raise ValueError(kind + " behavior was not verified")
    performance = json.loads((ROOT / "out/reports/native-performance-regression.json").read_text(encoding="utf-8"))
    if performance["version"] != VERSION or any(performance[key] != receipt[key] for key in ("elf_sha256", "nro_sha256")):
        raise ValueError("Capture/timing proof differs from packaged executable")
    if performance["host_assertions"] < 9000 or performance["packet_header_consumer_count"] < 8:
        raise ValueError("Capture/timing behavior or header consumers not verified")
    web_objects = json.loads((ROOT / "out/reports/native-web-objects-regression.json").read_text(encoding="utf-8"))
    if web_objects["version"] != VERSION or any(web_objects[k] != receipt[k] for k in ("elf_sha256", "nro_sha256")):
        raise ValueError("Web-object proof differs from packaged executable")
    if not web_objects["known_crashing_0_4_7_rejected"] or web_objects["host_cases"] != 40988 or len(web_objects["current"]["interface_slots"]) != 28:
        raise ValueError("Original web-object functions not verified")
    uniforms = json.loads((ROOT / "out/reports/native-uniforms-regression.json").read_text(encoding="utf-8"))
    if uniforms["version"] != VERSION or any(uniforms[k] != receipt[k] for k in ("elf_sha256", "nro_sha256")):
        raise ValueError("Uniform regression differs from packaged executable")
    if uniforms["host_cases"] != 315 or uniforms["upload_cases"] != 15 or uniforms["shader_validation"]["unselected_entries_and_all_variants_byte_identical"] != 14367:
        raise ValueError("Uniform binding, upload, or unchanged shaders unverified")
    renderer = json.loads((ROOT / "out/reports/native-renderer-regression.json").read_text(encoding="utf-8"))
    if renderer["version"] != VERSION or any(renderer[k] != receipt[k] for k in ("elf_sha256", "nro_sha256")):
        raise ValueError("Renderer/FPS proof does not match package")
    if renderer["host_cases"] != {"barriers":30977,"FPS":473,"heap":24} or renderer["all_shader_descriptor_arrays"]["modules"] != 34981:
        raise ValueError("Renderer/FPS/descriptor verification incomplete")
    stutter = json.loads((ROOT / "out/reports/native-stutter-regression.json").read_text(encoding="utf-8"))
    if stutter["version"] != VERSION or any(stutter[k] != receipt[k] for k in ("elf_sha256", "nro_sha256")):
        raise ValueError("Pipeline cache/recovery proof differs from packaged executable")
    if stutter["host_cases"] != {"native_stutter_test.cpp":6012,"native_prewarm_test.cpp":21,"native_precompile_spec_test.cpp":65776}:
        raise ValueError("Pipeline lifecycle/recovery/prewarm tests incomplete")
    swap = json.loads((ROOT / "out/reports/native-swap-regression.json").read_text(encoding="utf-8"))
    if swap["version"] != VERSION or any(swap[k] != receipt[k] for k in ("elf_sha256", "nro_sha256")) or swap["host_cases"] != 67211:
        raise ValueError("Exact Swap/sampler/cache publication regression is incomplete")
    budget = json.loads((ROOT / "out/reports/native-gpu-budget-regression.json").read_text(encoding="utf-8"))
    if budget["version"] != VERSION or any(budget[k] != receipt[k] for k in ("elf_sha256", "nro_sha256")) or budget["host_cases"] != 34233:
        raise ValueError("GPU budget/scaling/census proof incomplete or differs from NRO")
    cpu = json.loads((ROOT / "out/reports/native-cpu-profile-regression.json").read_text(encoding="utf-8"))
    if cpu["version"] != VERSION or any(cpu[k] != receipt[k] for k in ("elf_sha256", "nro_sha256")) or cpu["host_cases"] != 6742:
        raise ValueError("CPU profile/window proof incomplete or differs from NRO")
    libraries = json.loads((ROOT / "out/reports/native-libraries-regression.json").read_text(encoding="utf-8"))
    if libraries["version"] != VERSION or any(libraries[k] != receipt[k] for k in ("elf_sha256", "nro_sha256")) or libraries["host_cases"] != 53481:
        raise ValueError("Graphics library proof incomplete or differs from NRO")
    camera = json.loads((ROOT / "out/reports/native-camera-regression.json").read_text(encoding="utf-8"))
    if camera["version"] != VERSION or any(camera[k] != receipt[k] for k in ("elf_sha256", "nro_sha256")) or camera["host_cases"] != 3999:
        raise ValueError("Secondary camera proof incomplete or differs from NRO")
    pixel = json.loads((ROOT / "out/reports/native-pixel-regression.json").read_text(encoding="utf-8"))
    if pixel["version"] != VERSION or any(pixel[k] != receipt[k] for k in ("elf_sha256", "nro_sha256")):
        raise ValueError("Pixel specialization proof differs from packaged executable")
    pc = pixel["shader_validation"]["counts"]
    if pixel["host_cases"] != 9401 or pc["modules"] != 34981 or pc["vertices_byte_identical"] != 12395 or pc["patched"] != 22586:
        raise ValueError("Pixel specialization cache coverage incomplete")
    if pc["structurally_proven_variants"] != pc["patched"] or pc["folded_hot_variants"] != 72 or pc["disabled_byte_identical_paths"] != 144 or pc["enabled_independent_reference_identical_paths"] != 144:
        raise ValueError("Pixel specialization independent checks incomplete")
    for name,digest in pixel["shader_validation"]["inputs"].items():
        if sha(ROOT/name) != digest: raise ValueError("Pixel specialization proof input changed: "+name)
    if sha(ROOT/f"out/reports/native-pixel-{VERSION}/modules.csv") != pixel["shader_validation"]["modules_csv_sha256"]:
        raise ValueError("Pixel specialization per-module results changed")
    progress=json.loads((ROOT/'out/reports/native-boot-progress-regression.json').read_text(encoding='utf-8'))
    if progress['version']!=VERSION or any(progress[k]!=receipt[k] for k in ('elf_sha256','nro_sha256')) or progress['host_cases']<300000:
        raise ValueError('Startup progress proof does not match package')
    config = ROOT / "native/eot_native_boot.toml"
    if (build / config.name).read_bytes() != config.read_bytes():
        raise ValueError("Native TOML differs from configured build")
    post = json.loads((ROOT / "out/reports/native-postprocess-regression.json").read_text(encoding="utf-8"))
    if post['version'] != VERSION or any(post[k] != receipt[k] for k in ('elf_sha256','nro_sha256')) or post['host_cases'] != 132915 or post['independent_shader_folds'] != 68:
        raise ValueError("Postprocess exact effect-word proof differs from packaged NRO")
    archive = ROOT / f"out/reports/native-boot-{VERSION}"
    archived_receipt = archive / receipt_path.name
    if archived_receipt.exists():
        old = json.loads(archived_receipt.read_text(encoding="utf-8"))
        if old["nro_sha256"] != receipt["nro_sha256"] or old["elf_sha256"] != receipt["elf_sha256"]:
            raise ValueError("Do not overwrite historical crash symbols; bump the version")
    archive.mkdir(parents=True, exist_ok=True)
    artifact_names = ("eot_native_boot", "eot_native_boot.map", "eot_native_boot.nro",
                      "eot_native_boot.nacp", "eot_native_boot.toml")
    for name in artifact_names:
        copy(build / name, archive / name)
    reports = ("native-boot-build.json", "native-hook-audit.json",
               "native-shader-merged.json", "native-shader-embedding.json",
               "native-cross-build.json", "native-validation-negative.json",
               "native-package-shader-build.json", "native-xex-shader-build.json",
               "native-thread-regression.json", "native-counter-regression.json", "native-vma-regression.json", "native-interface-regression.json", "native-zcull-regression.json", "native-callback-regression.json", "native-memory-regression.json", "native-performance-regression.json", "native-web-objects-regression.json", "native-uniforms-regression.json", "native-ubo-shader-validation.json", "native-ubo-inputs.json", "native-ubo-compiler.log", "native-ubo-device-comparison.json", "native-renderer-regression.json", "native-renderer-research.json", "native-stutter-regression.json", "native-swap-regression.json", "native-023-analysis.json", "native-024-025-analysis.json", "native-gpu-budget-regression.json", "native-cpu-profile-regression.json", "native-camera-regression.json", "native-pixel-regression.json", "native-boot-progress-regression.json", "native-034-analysis.json", "native-gpu-research-0.4.18.json", "deko-assessment.json", "native-028-analysis.json", "native-libraries-regression.json", "native-libraries-research.json", "native-026-analysis.json", "native-0.4.11-clock-comparison.json")
    for name in reports:
        copy(ROOT / "out/reports" / name, archive / name)
    for path in (ROOT/'out/reports/native-boot-0.4.18/switch-lite-034').iterdir():
        if path.is_file():copy(path,archive/'switch-lite-034-evidence'/path.name)
    for path in (ROOT / f"out/reports/native-counter-{VERSION}").glob("*.asm"):
        copy(path, archive / "counter-disassembly" / path.name)
    for path in (ROOT / f"out/reports/native-vma-{VERSION}").glob("*.asm"):
        copy(path, archive / "vma-disassembly" / path.name)
    copy(ROOT / f"out/reports/native-vma-{VERSION}/plume-header-dependencies.txt",
         archive / "vma-disassembly/plume-header-dependencies.txt")
    for path in (ROOT / f"out/reports/native-interface-{VERSION}").iterdir():
        if path.is_file():
            copy(path, archive / "interface-verification" / path.name)
    for kind in ("callback", "memory", "performance", "web-objects", "uniforms", "renderer", "stutter", "swap", "gpu-budget", "cpu-profile", "libraries", "camera", "pixel", "boot-progress", "postprocess"):
        for path in (ROOT / f"out/reports/native-{kind}-{VERSION}").iterdir():
            if path.is_file(): copy(path, archive / f"{kind}-verification" / path.name)
    plume_library = Path((build / "native-switch/plume-library.txt").read_text(encoding="utf-8").strip())
    if sha(plume_library) != receipt["gpu_allocator"]["plume_library_sha256"]:
        raise ValueError("Plume consumer archive changed since linked artifact verification")
    copy(plume_library, archive / "libplume.a")
    copy(build / "rexglue-sdk/src/ui/CMakeFiles/rexui.dir/vulkan/vulkan_mem_alloc.cpp.obj",
         archive / "sdk-vma-implementation.obj")
    sources = list((ROOT / "native").glob("*"))
    sources += list((ROOT / "cmake").glob("native*.cmake"))
    sources += [ROOT / "game/CMakeLists.txt", ROOT / "config/native_disc_hooks.json",
                ROOT / "source-lock.json", ROOT / "cmake/switch_diagnostics.cmake", ROOT / "tools/check_native_boot.py",
                ROOT / "tools/check_native_hooks.py", ROOT / "tools/build_native_boot.ps1",
                ROOT / "tools/package_native_boot.py", ROOT / "tools/check_native_counter.py", ROOT / "tools/check_native_vma.py",
                ROOT / "tools/check_native_interface.py", ROOT / "tools/native_interface_leaf_test.cpp",
                ROOT / "tools/prepare_native_zcull.py", ROOT / "tools/check_native_zcull.py", ROOT / "tools/native_zcull_test.cpp",
                ROOT / "tools/check_native_callbacks.py", ROOT / "tools/audit_disc_callbacks.py", ROOT / "tools/native_callback_test.cpp",
                ROOT / "tools/prepare_native_memory.py", ROOT / "tools/check_native_memory.py", ROOT / "tools/native_memory_retirement_test.cpp",
                ROOT / "tools/codegen_game.ps1", ROOT / "tools/prepare_native_performance.py",
                ROOT / "tools/check_native_performance.py", ROOT / "tools/native_performance_test.cpp",
                ROOT / "tools/check_native_web_objects.py", ROOT / "tools/native_web_object_test.cpp",
                ROOT / "tools/verify_native_delivery.py",
                ROOT / "tools/prepare_shader_uniforms.py", ROOT / "tools/prepare_native_uniforms.py",
                ROOT / "tools/check_native_uniforms.py", ROOT / "tools/check_uniform_shader_cache.py",
                ROOT / "tools/native_uniform_test.cpp", ROOT / "tools/native_uniform_upload_test.cpp",
                ROOT / "tools/build_shader_uniform_cache.py", ROOT / "tools/analyze_uniform_runs.py",
                ROOT / "tools/prepare_native_renderer_optimization.py", ROOT / "tools/check_native_renderer_optimization.py",
                ROOT / "tools/native_renderer_barrier_test.cpp", ROOT / "tools/native_fps_overlay_test.cpp",
                ROOT / "tools/check_native_cpu_profile.py", ROOT / "tools/native_cpu_profile_test.cpp",
                ROOT / "tools/check_native_boot_progress.py", ROOT / "tools/native_boot_progress_test.cpp", ROOT / "tools/prepare_native_pixel.py", ROOT / "tools/check_native_pixel.py", ROOT / "tools/native_pixel_test.cpp", ROOT / "tools/native_pixel_cache_test.cpp", ROOT / "tools/audit_shader_interfaces.py", ROOT / "tools/prepare_native_camera.py", ROOT / "tools/check_native_camera.py", ROOT / "tools/native_camera_test.cpp", ROOT / "tools/assess_deko.py",
                ROOT / "tools/check_native_libraries.py", ROOT / "tools/prepare_native_libraries.py", ROOT / "tools/native_libraries_test.cpp",
                ROOT / "tools/prepare_native_gpu_budget.py", ROOT / "tools/check_native_gpu_budget.py", ROOT / "tools/native_gpu_budget_test.cpp",
                ROOT / "tools/prepare_native_swap.py", ROOT / "tools/prepare_native_sampler.py", ROOT / "tools/check_native_swap.py", ROOT / "tools/native_swap_sampler_test.cpp", ROOT / "tools/prepare_native_stutter.py", ROOT / "tools/check_native_stutter.py",
                ROOT / "tools/native_stutter_test.cpp", ROOT / "tools/native_prewarm_test.cpp", ROOT / "tools/native_precompile_spec_test.cpp", ROOT / "tools/native_descriptor_audit.cpp", ROOT / "tools/native_texture_heap_test.cpp", ROOT / "tools/build_native_tools.ps1",
                ROOT / "tools/build_spirv_validation.ps1", ROOT / "tools/merge_native_shader_cache.py",
                ROOT / "native-tools/CMakeLists.txt", ROOT / "native-tools/shader_blob_check.cpp",
                ROOT / "out/native/shader_cache_switch.cpp", ROOT / "out/native/shader_spirv.zst",
                ROOT / "out/native/ubo-baseline-0.4.14/shader_cache_switch.cpp", ROOT / "out/native/ubo-baseline-0.4.14/shader_spirv.zst",
                ROOT / "out/ubo-tools/eot-shader-ubo/shader_common.h",
                ROOT / "out/ubo-tools/eot-shader-ubo/shader_recompiler.cpp",
                ROOT / "out/ubo-tools/eot-shader-ubo/adapter.json",
                ROOT / "sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/XenosRecomp/shader_common.h",
                ROOT / "sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/XenosRecomp/shader_recompiler.cpp",
                ROOT / "sources/sa2-nx/sdk/src/audio/switch/switch_audio_system.cpp",
                ROOT / "sources/sa2-nx/sdk/include/rex/audio/flags.h",
                ROOT / "config/disc_default_overrides.toml",
                ROOT / "config/disc_gamelogic_boundary.toml",
                ROOT / "sources/EdgeOfTimeRecomp/src/core/cpu.h",
                ROOT / "sources/EdgeOfTimeRecomp/thirdparty/plume/plume_vulkan.cpp",
                ROOT / "sources/EdgeOfTimeRecomp/thirdparty/plume/plume_vulkan.h",
                ROOT / "sources/EdgeOfTimeRecomp/thirdparty/plume/plume_render_interface_types.h",
                ROOT / "sources/sa2-nx/sdk/include/rex/graphics/xenos.h",
                ROOT / "sources/sa2-nx/sdk/thirdparty/vulkan-memory-allocator/include/vk_mem_alloc.h",
                ROOT / "sources/sa2-nx/sdk/src/ui/vulkan/vulkan_mem_alloc.cpp",
                ROOT / "sources/sa2-nx/sdk/include/rex/ui/vulkan/mem_alloc.h",
                ROOT / "sources/sa2-nx/sdk/include/rex/ppc/context.h",
                ROOT / "sources/sa2-nx/sdk/include/rex/ppc/func.h",
                ROOT / "sources/sa2-nx/sdk/include/rex/platform/fpscr.h",
                ROOT / "sources/sa2-nx/sdk/src/system/function_dispatcher.cpp",
                ROOT / "sources/sa2-nx/sdk/include/rex/types.h"]
    sources += [build / "native-switch" / name for name in
                ("device.cpp", "present.cpp", "render_thread.cpp", "surfaces.cpp", "frame_ring.cpp", "textures.cpp", "memory_report.cpp", "memory-adapter.json", "plume_vulkan.h", "core/cpu.h", "plume_vulkan.cpp", "plume-library.txt", "disc_hook_aliases.h", "headless_ring_aliases.h",
                 "core-objects.txt", "cache-objects.txt", "shader_blob.S", "gpu/render_thread.h", "resolve.cpp", "gpu_timing.cpp", "function_dispatcher.cpp", "performance-adapter.json", "draw.cpp", "uniform-adapter.json", "pipeline_cache.cpp", "pso_records.cpp", "pipeline_cache_id.h", "stutter-adapter.json", "state.cpp", "swap-adapter.json", "sampler-adapter.json", "gpu/settings.h", "gpu-budget-adapter.json", "camera-adapter.json", "guest_shaders.cpp", "pixel-adapter.json")]
    gen = ROOT / "out/disc-audit/generated/default"
    partition = json.loads((gen / "codegen.partition.json").read_text(encoding="utf-8"))
    for address in ("820AF7B8", "820B1AE0", "820D79E8", "820D83B0", "820D8440", "822352A0", "8223CA50", "8210B970", "821205D0"):
        unit = partition["assignments"][address]
        sources += [gen / f"eot_disc_audit_recomp.{unit}.cpp", gen / f"eot_disc_audit_funcs.{unit}.h"]
    sources += [gen / name for name in ("eot_disc_audit_init.cpp", "eot_disc_audit_register.cpp",
        "eot_disc_audit_funcs.h", "eot_disc_audit_pch.h", "codegen.partition.json")]
    gl = ROOT / "out/disc-audit/generated/gamelogic"
    part = json.loads((gl / "codegen.partition.json").read_text(encoding="utf-8"))
    for address in ("881332D0", "88133C40", "88133C50", "88133C60"):
        unit = part["assignments"][address]
        sources += [gl / f"eot_disc_audit_recomp.{unit}.cpp", gl / f"eot_disc_audit_funcs.{unit}.h"]
    sources += [gl / name for name in ("eot_disc_audit_init.cpp", "eot_disc_audit_register.cpp",
        "eot_disc_audit_funcs.h", "eot_disc_audit_pch.h", "codegen.partition.json")]
    gpu = ROOT / "sources/EdgeOfTimeRecomp/src/gpu"
    sources += list((gpu / "shaders/hlsl").glob("*.hlsl")) + list((gpu / "shaders/hlsl").glob("*.hlsli"))
    sources += list(gpu.glob("*.h")) + list(gpu.glob("*.cpp")) + list((gpu / "hooks").glob("*.cpp"))
    sources += list((gpu / "pipeline").glob("*.cpp")) + list((gpu / "shaders").glob("*.cpp"))
    research = json.loads((ROOT / "out/reports/native-renderer-research.json").read_text(encoding="utf-8"))
    for ref in research["references"]:
        for name, digest in ref["files"].items():
            if sha(ROOT / name) != digest: raise ValueError("Research source differs: " + name)
            sources.append(ROOT / name)
    library_research = json.loads((ROOT / 'out/reports/native-libraries-research.json').read_text(encoding='utf-8'))
    for name, digest in library_research['files_sha256'].items():
        if sha(ROOT / name) != digest: raise ValueError('Library research source changed: '+name)
        sources.append(ROOT / name)
    deko_research = json.loads((ROOT/'out/reports/deko-assessment.json').read_text(encoding='utf-8'))
    for name, digest in deko_research['files_sha256'].items():
        if sha(ROOT/name) != digest: raise ValueError('Deko assessment source changed: '+name)
        sources.append(ROOT/name)
    sources += list((ROOT/f'out/reports/deko-assessment-{VERSION}').glob('*'))
    sources += [ROOT/'native/postprocess_specialization.h',ROOT/'tools/prepare_native_postprocess.py',
                ROOT/'tools/check_native_postprocess.py',ROOT/'tools/native_postprocess_test.cpp',
                ROOT/'cmake/native_switch_postprocess.cmake',ROOT/'tools/analyze_native_gpu.py']
    for row in deko_research['actual_EOT_SPIRV_physical_address_examples']:
        if sha(ROOT/row['path']) != row['sha256']: raise ValueError('EOT deko input evidence changed')
        sources.append(ROOT/row['path'])
    current_research=json.loads((ROOT/'out/reports/native-gpu-research-0.4.18.json').read_text(encoding='utf-8'))
    for name,digest in current_research['files_sha256'].items():
        if sha(ROOT/name)!=digest: raise ValueError('Current GPU research changed: '+name)
        sources.append(ROOT/name)
    sources += [ROOT/'out/reports/shader-interface-audit/analysis.json']
    sources += [ROOT / "out/boot-switch/native-switch/renderer-adapter.json"]
    sources += [ROOT / "sources/sa2-nx/sdk/src/ui/switch_perf.cpp", ROOT / "out/boot-switch/eot-switch-diagnostics/switch_perf.cpp"]
    source_hashes = {}
    for path in sources:
        if path.is_file():
            relative = path.relative_to(ROOT).as_posix()
            copy(path, archive / "source_snapshot" / relative)
            source_hashes[relative] = sha(path)
    (archive / "source-snapshot.json").write_text(
        json.dumps(source_hashes, indent=2) + "\n", encoding="utf-8")
    package = ROOT / f"out/native-boot-{VERSION}-sdcard"
    files = {}
    def stage(path, relative):
        copy(path, package / relative)
        files[relative] = sha(path)
    for path in (build / "eot_native_boot.nro", config):
        stage(path, "switch/edge-of-time-nx/" + path.name)
    comparison = ROOT / "native/eot_native_boot_540p.toml"
    baseline = tomllib.loads(config.read_text(encoding="utf-8"))
    lower = tomllib.loads(comparison.read_text(encoding="utf-8"))
    changed = {key for key in baseline.keys() | lower.keys() if baseline.get(key) != lower.get(key)}
    if changed != {"eot_render_scale"} or baseline["eot_render_scale"] != 1.0 or lower["eot_render_scale"] != 0.75:
        raise ValueError("540p comparison must differ only in render scale")
    if baseline.get("audio_mute") is not False or lower.get("audio_mute") is not False:
        raise ValueError("New native profiles must enable audio output")
    stage(comparison, "profiles/540p/eot_native_boot.toml")
    for filename, folder, diff in (("eot_native_boot_540p_af16.toml","540p-af16",{"eot_switch_anisotropy_cap"}),
                                    ("eot_native_boot_540p_gpu_profile.toml","540p-gpu-profile",{"eot_switch_gpu_categories"})):
        profile = ROOT / "native" / filename
        options = tomllib.loads(profile.read_text(encoding="utf-8"))
        if {k for k in lower.keys() | options.keys() if lower.get(k) != options.get(k)} != diff:
            raise ValueError("540p control changed other settings: " + folder)
        stage(profile, "profiles/"+folder+"/eot_native_boot.toml")

    for folder, differences in {"540p-fast":{"eot_shadow_map_size","eot_upscale"}, "540p-fast-shadow-reference":{"eot_upscale"}, "540p-fast-upscale-reference":{"eot_shadow_map_size"}}.items():
        path = ROOT / ("native/eot_native_boot_" + folder.replace("-", "_") + ".toml")
        other = tomllib.loads(path.read_text(encoding="utf-8"))
        if {k for k in lower.keys() | other.keys() if lower.get(k) != other.get(k)} != differences:
            raise ValueError("GPU budget control changed unexpected settings: " + folder)
        stage(path, "profiles/" + folder + "/eot_native_boot.toml")

    stock_config = ROOT / "native/eot_native_boot_720p_stock.toml"
    stock_settings = tomllib.loads(stock_config.read_text(encoding="utf-8"))
    if {k for k in baseline.keys() | stock_settings.keys() if baseline.get(k) != stock_settings.get(k)} != {"eot_shadow_map_size", "eot_upscale"}:
        raise ValueError("720p stock profile changed unexpected settings")
    stage(stock_config, "profiles/720p-stock/eot_native_boot.toml")
    pixel_control = ROOT / "native/eot_native_boot_pixel_experimental.toml"
    pixel_options = tomllib.loads(pixel_control.read_text(encoding="utf-8"))
    if {k for k in stock_settings.keys() | pixel_options.keys() if stock_settings.get(k) != pixel_options.get(k)} != {"eot_switch_pixel_specialization"}:
        raise ValueError("Pixel specialization control changed other settings")
    stage(pixel_control, "profiles/pixel-experimental/eot_native_boot.toml")
    gpu_profile = ROOT / "native/eot_native_boot_720p_gpu_profile.toml"
    gpu_profile_settings = tomllib.loads(gpu_profile.read_text(encoding="utf-8"))
    if {k for k in stock_settings.keys() | gpu_profile_settings.keys() if stock_settings.get(k) != gpu_profile_settings.get(k)} != {"eot_switch_gpu_categories"}:
        raise ValueError("720p GPU diagnostic profile changed other settings")
    stage(gpu_profile, "profiles/720p-gpu-profile/eot_native_boot.toml")
    for folder, factor in (("720p-balanced", 0.75), ("720p-camera-half", 0.5)):
        path = ROOT / ("native/eot_native_boot_"+folder.replace("-", "_")+".toml")
        values = tomllib.loads(path.read_text(encoding="utf-8"))
        if {k for k in stock_settings.keys() | values.keys() if stock_settings.get(k) != values.get(k)} != {"eot_switch_camera_scale"} or values["eot_switch_camera_scale"] != factor:
            raise ValueError("Secondary camera profile changed other fields")
        stage(path, "profiles/"+folder+"/eot_native_boot.toml")
    libraries_off = ROOT / "native/eot_native_boot_libraries_off.toml"
    libraries_off_settings = tomllib.loads(libraries_off.read_text(encoding="utf-8"))
    if {k for k in stock_settings.keys() | libraries_off_settings.keys() if stock_settings.get(k) != libraries_off_settings.get(k)} != {"eot_switch_pipeline_libraries"}:
        raise ValueError("Library control changed other settings")
    stage(libraries_off, "profiles/libraries-off/eot_native_boot.toml")
    cpu_config = ROOT / "native/eot_native_boot_cpu_profile.toml"
    cpu_settings = tomllib.loads(cpu_config.read_text(encoding="utf-8"))
    if {k for k in stock_settings.keys() | cpu_settings.keys() if stock_settings.get(k) != cpu_settings.get(k)} != {"switch_profile_stacks"}:
        raise ValueError("CPU profile changed non-profiling settings")
    stage(cpu_config, "profiles/cpu-profile/eot_native_boot.toml")

    off = ROOT / "native/eot_native_boot_zcull_off.toml"
    disabled = tomllib.loads(off.read_text(encoding="utf-8"))
    changed = {key for key in baseline.keys() | disabled.keys() if baseline.get(key) != disabled.get(key)}
    if changed != {"eot_switch_zcull"} or baseline["eot_switch_zcull"] is not True or disabled["eot_switch_zcull"] is not False:
        raise ValueError("ZCULL comparison must differ only in the optimization switch")
    stage(off, "profiles/zcull-off/eot_native_boot.toml")
    timing_reference = ROOT / "native/eot_native_boot_timing_reference.toml"
    reference = tomllib.loads(timing_reference.read_text(encoding="utf-8"))
    if {key for key in baseline.keys() | reference.keys() if baseline.get(key) != reference.get(key)} != {"eot_switch_gpu_categories", "eot_switch_gpu_reset_used"}:
        raise ValueError("Timing reference must differ only in query controls")
    stage(timing_reference, "profiles/timing-reference/eot_native_boot.toml")
    capture = ROOT / "native/eot_native_boot_gpu_capture.toml"
    capture_settings = tomllib.loads(capture.read_text(encoding="utf-8"))
    if {k for k in baseline.keys() | capture_settings.keys() if baseline.get(k) != capture_settings.get(k)} != {"eot_record"} or capture_settings["eot_record"] is not True or baseline["eot_record"] is not False:
        raise ValueError("GPU capture must differ only in the recording switch")
    stage(capture, "profiles/gpu-capture/eot_native_boot.toml")
    ubo_off = ROOT / "native/eot_native_boot_ubo_off.toml"
    control = tomllib.loads(ubo_off.read_text(encoding="utf-8"))
    if {k for k in baseline.keys() | control.keys() if baseline.get(k) != control.get(k)} != {"eot_switch_shader_ubo"} or baseline["eot_switch_shader_ubo"] is not True or control["eot_switch_shader_ubo"] is not False:
        raise ValueError("Uniform comparison must differ only in shader UBO switch")
    stage(ubo_off, "profiles/ubo-off/eot_native_boot.toml")
    for name, differences in {"renderer-reference":{"eot_switch_precise_barriers","eot_switch_compact_heap"}, "barriers-off":{"eot_switch_precise_barriers"}, "heap-full":{"eot_switch_compact_heap"}}.items():
        path = ROOT / ("native/eot_native_boot_" + name.replace("-","_") + ".toml")
        other = tomllib.loads(path.read_text(encoding="utf-8"))
        if {k for k in baseline.keys() | other.keys() if baseline.get(k) != other.get(k)} != differences:
            raise ValueError("Renderer control profile changed unexpected settings: " + name)
        stage(path, "profiles/" + name + "/eot_native_boot.toml")

    post_off = ROOT / "native/eot_native_boot_postprocess_off.toml"
    post_options = tomllib.loads(post_off.read_text(encoding="utf-8"))
    if {k for k in baseline.keys() | post_options.keys() if baseline.get(k) != post_options.get(k)} != {'eot_switch_postprocess_specialization'}:
        raise ValueError("Postprocess control changes other settings")
    stage(post_off, "profiles/postprocess-off/eot_native_boot.toml")
    copy(ROOT/'out/reports/native-postprocess-regression.json',archive/'native-postprocess-regression.json')
    for p in (ROOT/'out/reports/native-gpu-research-037').rglob('*'):
        if p.is_file() and ('originals' in p.parts or p.name=='analysis.json'):
            copy(p,archive/'switch-lite-037'/p.relative_to(ROOT/'out/reports/native-gpu-research-037'))
    zcull = json.loads((ROOT / "out/reports/native-zcull-regression.json").read_text(encoding="utf-8"))
    if zcull["version"] != VERSION or any(zcull[key] != receipt[key] for key in ("elf_sha256", "nro_sha256")):
        raise ValueError("ZCULL regression does not match the packaged executable")
    for path in (ROOT / f"out/reports/native-zcull-{VERSION}").iterdir():
        if path.is_file(): copy(path, archive / "zcull-verification" / path.name)
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "source-lock.json"):
        stage(ROOT / name, name)
    for name in ("native-game-test.md", "native-renderer-progress.md", "native-thread-fix.md", "native-counter-fix.md", "native-vma-fix.md", "native-interface-fix.md", "native-zcull-optimization.md", "native-callback-fix.md", "native-performance-0.4.7.md", "native-performance-0.4.8.md", "native-shader-ubo-0.4.9.md", "native-shader-ubo-0.4.10.md", "native-renderer-0.4.11.md", "native-stutter-0.4.12.md", "native-swap-0.4.13.md", "native-gpu-budget-0.4.14.md", "native-shader-0.4.15.md", "native-libraries-0.4.16.md", "native-gpu-0.4.17.md", "native-shader-0.4.18.md", "native-boot-0.4.19.md", "native-postprocess-0.4.20.md", "native-gpu-research-036.md", "deko3d-assessment.md"):
        stage(ROOT / "docs" / name, name)
        copy(ROOT / "docs" / name, archive / name)
    stage(receipt_path, receipt_path.name)
    for path in (ROOT / "licenses").iterdir():
        if path.is_file():
            stage(path, "licenses/" + path.name)
    dep = "sources/rexglue-sdk/thirdparty"
    dependencies = {
        "eot-recomp.txt": "sources/EdgeOfTimeRecomp/LICENSE",
        "rexglue.txt": "sources/rexglue-sdk/LICENSE",
        "sa2-nx.txt": "sources/sa2-nx/LICENSE",
        "ffmpeg-LGPLv2.1.txt": dep + "/FFmpeg/COPYING.LGPLv2.1",
        "ffmpeg-license.md": dep + "/FFmpeg/LICENSE.md",
        "libmspack.txt": dep + "/libmspack/libmspack/COPYING.LIB",
        "glslang.txt": dep + "/glslang/LICENSE.txt",
        "spirv-tools.txt": dep + "/spirv-tools/LICENSE",
        "spirv-headers.txt": dep + "/spirv-headers/LICENSE",
        "o1heap.txt": dep + "/o1heap/LICENSE",
        "fmt.txt": dep + "/fmt/LICENSE",
        "spdlog.txt": dep + "/spdlog/LICENSE",
        "xxhash.txt": dep + "/xxHash/LICENSE",
        "simde.txt": dep + "/simde/COPYING",
        "tomlplusplus.txt": dep + "/tomlplusplus/LICENSE",
        "aes.txt": dep + "/aes_128/LICENSE",
        "des.txt": dep + "/crypto/des/LICENSE",
        "utfcpp.txt": dep + "/utfcpp/LICENSE",
        "smol-v.txt": "sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/thirdparty/smol-v/license.txt",
        "zstd.txt": "sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/thirdparty/zstd/LICENSE",
    }
    for name, relative in dependencies.items():
        stage(ROOT / relative, "licenses/" + name)
    manifest = {"version": VERSION, "nro_sha256": receipt["nro_sha256"],
                "files_sha256": files, "game_assets_included": False,
                "hardware_result": "unverified",
                "scope": "Private local translated game-code/shader test; game_root is separate"}
    manifest_path = package / "package-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    files[manifest_path.name] = sha(manifest_path)
    zip_path = ROOT / f"out/native-boot-{VERSION}-sdcard.zip"
    if zip_path.exists():
        with zipfile.ZipFile(zip_path) as old:
            old_manifest = json.loads(old.read("package-manifest.json"))
            if old_manifest["nro_sha256"] != receipt["nro_sha256"]:
                raise ValueError("Existing version ZIP has a different NRO; bump the version")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as output:
        for relative in sorted(files):
            output.write(package / relative, relative)
    with zipfile.ZipFile(zip_path) as result:
        if set(result.namelist()) != set(files) or result.testzip() is not None:
            raise ValueError("Native package file list or CRC verification failed")
        for relative, digest in files.items():
            if hashlib.sha256(result.read(relative)).hexdigest() != digest:
                raise ValueError("ZIP file hash differs: " + relative)
    # Add only the new native files to the user's existing private SD stage.
    private = ROOT / "out/boot-private-sdcard/switch/edge-of-time-nx"
    if (private / "game_root/Default.xex").is_file():
        for path in (build / "eot_native_boot.nro", config):
            copy(path, private / path.name)
    result = {"version": VERSION, "archive": str(zip_path.resolve()),
              "zip_sha256": sha(zip_path), "zip_bytes": zip_path.stat().st_size,
              "nro_sha256": receipt["nro_sha256"], "file_count": len(files),
              "crc_and_sha256": "PASS", "game_assets_included": False,
              "crash_symbols": str(archive.resolve()), "hardware_result": "unverified"}
    (ROOT / "out/reports/native-boot-package.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8")
    copy(ROOT / "out/reports/native-boot-package.json", archive / "native-boot-package.json")
    print(f"PASS: ZIP file list, all CRCs and all {len(files)} file hashes; matching crash symbols archived")
    print(f"{zip_path} ({result['zip_bytes']} bytes)")
    print(f"SHA256 {result['zip_sha256']}")
if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        sys.exit("FAIL: " + str(error))
