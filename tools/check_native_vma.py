"""Verify that Plume consumes a single SDK VMA implementation via the public C API."""
from pathlib import Path
import argparse, hashlib, json, os, re, subprocess, sys
ROOT = Path(__file__).resolve().parents[1]

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def symbols(tool, path, undefined=False):
    return subprocess.check_output([str(tool), "-C", "-u" if undefined else "--defined-only",
                                   str(path)], text=True)

def verify_current(elf, build, devkitpro):
    suffix = ".exe" if os.name == "nt" else ""
    nm = devkitpro / "devkitA64/bin" / ("aarch64-none-elf-nm" + suffix)
    objdump = devkitpro / "devkitA64/bin" / ("aarch64-none-elf-objdump" + suffix)
    library = Path((build / "native-switch/plume-library.txt").read_text(encoding="utf-8").strip())
    defined = symbols(nm, library)
    internals = re.findall(r"^[0-9a-f]+\s+\w\s+(Vma[A-Za-z_0-9]*::[^\n]+|vma[A-Z][^\n]*)$", defined, re.M)
    if internals:
        raise ValueError("A second VMA implementation is defined by Plume: " + internals[0])
    undefined = symbols(nm, library, True)
    required = ("vmaCreateAllocator", "vmaDestroyAllocator", "vmaCreateImage", "vmaDestroyImage",
                "vmaCreateBuffer", "vmaDestroyBuffer")
    for name in required:
        if not re.search(r"\bU " + name + r"$", undefined, re.M):
            raise ValueError("Plume public VMA dependency missing: " + name)
    final_symbols = symbols(nm, elf)
    link_map = (build / "eot_native_boot.map").read_text(encoding="utf-8")
    for name in required:
        if len(re.findall(r"^[0-9a-f]+\s+T\s+" + name + r"$", final_symbols, re.M)) != 1:
            raise ValueError("Final executable does not have exactly one VMA API: " + name)
        pattern = (r"(?m)^ \.text\." + name + r"\s*\n"
                   r"\s*0x[0-9a-f]+\s+0x[0-9a-f]+\s+([^\n]+)")
        contributors = re.findall(pattern, link_map)
        live = [p for p in contributors if "librexruntime.a(vulkan_mem_alloc.cpp.obj)" in p]
        if len(live) != 1:
            raise ValueError("Shared VMA API was not supplied once by SDK: " + name)
    destructor = subprocess.check_output([str(objdump), "-d", "--demangle",
        "--disassemble=plume::VulkanTexture::~VulkanTexture()", str(elf)], text=True)
    if "<vmaDestroyImage>" not in destructor or "VmaAllocation_T::" in destructor or "VmaBlockVector::" in destructor:
        raise ValueError("Texture destruction still mixes private VMA internals")
    sdk_header = ROOT / "sources/sa2-nx/sdk/thirdparty/vulkan-memory-allocator/include/vk_mem_alloc.h"
    adapted = build / "native-switch/plume_vulkan.cpp"
    if "#define VMA_IMPLEMENTATION" in adapted.read_text(encoding="utf-8"):
        raise ValueError("Duplicate VMA implementation reintroduced into adapted Plume source")
    if "Version 3.3.0" not in sdk_header.read_text(encoding="utf-8"):
        raise ValueError("Reviewed VMA version differs")
    return {"single_implementation": True, "implementation": "SDK VMA 3.3.0",
            "plume_defines_private_vma_or_c_api": False,
            "plume_calls_public_vma_api": list(required),
            "texture_destruction_calls_public_api": True,
            "sdk_header_sha256": sha(sdk_header), "plume_library_sha256": sha(library),
            "adapted_plume_sha256": sha(adapted)}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", type=Path, default=ROOT / "out/boot-switch")
    ap.add_argument("--devkitpro", type=Path, default=Path(os.environ.get("DEVKITPRO", "/opt/devkitpro")))
    args = ap.parse_args()
    suffix = ".exe" if os.name == "nt" else ""
    nm = args.devkitpro / "devkitA64/bin" / ("aarch64-none-elf-nm" + suffix)
    objdump = args.devkitpro / "devkitA64/bin" / ("aarch64-none-elf-objdump" + suffix)
    old = ROOT / "out/reports/native-boot-0.4.2"
    evidence = old / "switch-lite-005"
    originals = json.loads((evidence / "vma-originals.json").read_text(encoding="utf-8"))
    for name, digest in originals.items():
        if sha(evidence / name) != digest:
            raise ValueError("Original VMA evidence changed: " + name)
    old_defined = symbols(nm, evidence / "plume-vma-0.4.2.obj")
    old_count = len(re.findall(r"^[0-9a-f]+\s+\w\s+(?:Vma[A-Za-z_0-9]*::[^\n]+|vma[A-Z][^\n]*)$", old_defined, re.M))
    if old_count == 0:
        raise ValueError("Negative check failed to detect old duplicate VMA implementation")
    old_header = (evidence / "plume-vma-3.2.1.h").read_text(encoding="utf-8")
    sdk_header = (evidence / "sdk-vma-3.3.0.h").read_text(encoding="utf-8")
    declaration = "void GetAllocationInfo(VmaAllocation hAllocation, VmaAllocationInfo* pAllocationInfo);"
    if "    " + declaration not in old_header or "    static " + declaration not in sdk_header:
        raise ValueError("Original member/static ABI mismatch not present in evidence")
    old_destructor = subprocess.check_output([str(objdump), "-d", "--demangle",
        "--disassemble=plume::VulkanTexture::~VulkanTexture()", str(old / "eot_native_boot")], text=True)
    if "VmaBlockVector::Free" not in old_destructor:
        raise ValueError("Old crash path not found in archived executable")
    elf, nro = args.build / "eot_native_boot", args.build / "eot_native_boot.nro"
    old_constructor = subprocess.check_output([str(objdump), "-d", "--demangle",
        "--disassemble=plume::VulkanTexture::VulkanTexture(plume::VulkanDevice*, plume::VulkanPool*, plume::RenderTextureDesc const&)",
        str(old / "eot_native_boot")], text=True)
    old_info = subprocess.check_output([str(objdump), "-d", "--demangle",
        "--disassemble=VmaAllocator_T::GetAllocationInfo(VmaAllocation_T*, VmaAllocationInfo*)",
        str(old / "eot_native_boot")], text=True)
    if ("bl\t20ba00 <VmaAllocator_T::GetAllocationInfo(" not in old_constructor
            or "mov\tx2, x21" not in old_constructor or "mov\tx0, x20" not in old_constructor
            or "ldr\tw2, [x0, #72]" not in old_info or "str\tw2, [x1]" not in old_info):
        raise ValueError("Exact original member/static argument mismatch was not found in archived code")
    current = verify_current(elf, args.build, args.devkitpro)
    dest = ROOT / "out/reports/native-vma-0.4.20"
    dest.mkdir(parents=True, exist_ok=True)
    deps = subprocess.check_output(["C:/Users/bora-/AppData/Local/Microsoft/WinGet/Links/ninja.exe", "-C", str(args.build), "-t", "deps", "native-plume/CMakeFiles/plume.dir/__/native-switch/plume_vulkan.cpp.obj"], text=True)
    headers = [Path(line.strip()) for line in deps.splitlines() if line.strip().endswith("/vk_mem_alloc.h")]
    expected = ROOT / "sources/sa2-nx/sdk/thirdparty/vulkan-memory-allocator/include/vk_mem_alloc.h"
    if len(headers) != 1 or headers[0].resolve() != expected.resolve() or sha(headers[0]) != current["sdk_header_sha256"]:
        raise ValueError("Compiled Plume consumer did not use the exact SDK VMA header")
    (dest / "plume-header-dependencies.txt").write_text(deps, encoding="utf-8")
    current["compiled_header_matches_sdk"] = True
    (dest / "texture-destructor-0.4.2.asm").write_text(old_destructor, encoding="utf-8")
    for version, source in (("0.4.2", old / "eot_native_boot"), ("0.4.20", elf)):
        for name, func in (("texture-create", "plume::VulkanTexture::VulkanTexture(plume::VulkanDevice*, plume::VulkanPool*, plume::RenderTextureDesc const&)"),
                           ("texture-destroy", "plume::VulkanTexture::~VulkanTexture()"),
                           ("allocation-info", "VmaAllocator_T::GetAllocationInfo(VmaAllocation_T*, VmaAllocationInfo*)")):
            text = subprocess.check_output([str(objdump), "-d", "--demangle", "--disassemble=" + func, str(source)], text=True)
            (dest / f"{name}-{version}.asm").write_text(text, encoding="utf-8")
    report = {"version": "0.4.20", "elf_sha256": sha(elf), "nro_sha256": sha(nro),
              "old_0_4_2_duplicate_vma_definitions": old_count,
              "known_bad_plume_implementation_rejected": True,
              "member_static_abi_collision_confirmed": True,
              "old_caller": "x0=allocator, x1=allocation, x2=info",
              "old_bound_sdk_function": "x0=allocation, x1=info; overwrites actual allocation",
              "current": current,
              "hardware_result": "unverified"}
    (ROOT / "out/reports/native-vma-regression.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PASS: old mixed VMA detected; new Plume has no VMA implementation, uses six shared SDK APIs")
    print(json.dumps(current, indent=2))

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        sys.exit("FAIL: " + str(error))
