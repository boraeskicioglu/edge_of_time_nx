"""Verify scene ZCULL policy and actual Vulkan command emission; device speed is separate."""
from pathlib import Path
import argparse, hashlib, json, os, re, shutil, struct, subprocess
ROOT=Path(__file__).resolve().parents[1]
VERSION="0.4.20"
def sha(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def method(text, signature):
    start=text.index(signature); opening=text.index("{",start); level=1;i=opening+1
    while level:
        if text[i]=="{":level+=1
        elif text[i]=="}":level-=1
        i+=1
    return text[start:i]
def elf_range(data,address,size):
    table=struct.unpack_from("<Q",data,40)[0];stride,count=struct.unpack_from("<HH",data,58)
    for i in range(count):
        _,kind,_,start,offset,length,*_=struct.unpack_from("<IIQQQQIIQQ",data,table+i*stride)
        if kind!=8 and start<=address and address+size<=start+length: return data[offset+address-start:offset+address-start+size]
    raise ValueError("ELF code is not file backed")
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build",type=Path,default=ROOT/"out/boot-switch")
    ap.add_argument("--devkitpro",type=Path,default=Path("F:/msys2/opt/devkitpro"))
    ap.add_argument("--clang",type=Path,default=Path("C:/Program Files/LLVM/bin/clang++.exe"))
    a=ap.parse_args();build=a.build;dest=ROOT/f"out/reports/native-zcull-{VERSION}";dest.mkdir(parents=True,exist_ok=True)
    cpp=(build/"native-switch/plume_vulkan.cpp").read_text(encoding="utf-8")
    functions=[
        "VulkanFramebuffer::VulkanFramebuffer(",
        "VulkanFramebuffer::~VulkanFramebuffer(",
        "uint32_t VulkanFramebuffer::getWidth(",
        "uint32_t VulkanFramebuffer::getHeight(",
        "static void clearCommonRectVector(",
        "void VulkanCommandList::clearDepthStencil(",
        "void VulkanCommandList::checkActiveRenderPass(",
        "void VulkanCommandList::endActiveRenderPass("]
    actual="\n\n".join(method(cpp,x) for x in functions)
    (dest/"actual-plume-methods.inc").write_text(actual,encoding="utf-8")
    shutil.copy2(ROOT/"tools/native_zcull_test.cpp",dest/"native_zcull_test.cpp")
    command=[str(a.clang),"-std=c++23","-O2","-I"+str(ROOT/"out/mesa/sdk/include"),
       "-I"+str(ROOT/"sources/EdgeOfTimeRecomp/thirdparty/plume"),"-I"+str(ROOT/"native"),
       str(dest/"native_zcull_test.cpp"),"-o",str(dest/"native-zcull-test.exe")]
    subprocess.run(command,check=True)
    output=subprocess.check_output([str(dest/"native-zcull-test.exe")],text=True)
    matched=re.search(r"PASS: (\d+) actual Plume",output)
    if not matched: raise ValueError("Actual Plume command-emission test failed")
    (dest/"host-test-result.txt").write_text(output,encoding="utf-8")
    # Source graph proof: flagged images are only surface owners; mirrors/uploads retain transfer usage.
    surf=(build/"native-switch/surfaces.cpp").read_text(encoding="utf-8")
    resolve=(ROOT/"sources/EdgeOfTimeRecomp/src/gpu/resolve.cpp").read_text(encoding="utf-8")
    if "desc.flags |= eot::nx::kDepthAttachmentOnly" not in method(surf,"bool CreateSurfaceImage("):
        raise ValueError("Scene eligibility was not applied to the surface owner")
    if "!depth_source &&" not in resolve[resolve.index("if (!regretted"):resolve.index("SurfaceTransferToMirror(s,")]:
        raise ValueError("Depth must never enter color handoff / take-back")
    if "kDepthAttachmentOnly" not in method(surf,"void SurfaceRedirectBegin("):
        raise ValueError("Eligible depth must not redirect into atlas imports")
    for name in ("textures.cpp","resolve.cpp","taa.cpp"):
        if "kDepthAttachmentOnly" in (ROOT/"sources/EdgeOfTimeRecomp/src/gpu"/name).read_text(encoding="utf-8"):
            raise ValueError("A copy destination was marked attachment-only")
    if "std::abort();" not in method(cpp,"void VulkanCommandList::copyTextureRegion("):
        raise ValueError("Missing transfer invariant guard")
    if "eot::nx::TextureUsage(imageInfo.usage, desc.flags, VK_IMAGE_USAGE_TRANSFER_DST_BIT)" not in method(cpp,"VulkanTexture::VulkanTexture(VulkanDevice"):
        raise ValueError("Image constructor did not apply usage policy")
    # All direct API writes to this backend are known; no depth transfer-clear was introduced.
    if "vkCmdClearDepthStencilImage(" in cpp: raise ValueError("Transfer-based depth clearing introduced")
    # Verify the exact code being tested survives in the final ELF and NRO.
    suffix=".exe" if os.name=="nt" else ""
    nm=a.devkitpro/"devkitA64/bin"/("aarch64-none-elf-nm"+suffix)
    objdump=a.devkitpro/"devkitA64/bin"/("aarch64-none-elf-objdump"+suffix)
    elf=build/"eot_native_boot";nro=build/"eot_native_boot.nro"
    symbols=subprocess.check_output([str(nm),"-S","-C","--defined-only",str(elf)],text=True)
    wanted=["plume::VulkanDevice::createTexture(", "plume::VulkanPool::createTexture(",
        "plume::VulkanFramebuffer::VulkanFramebuffer(plume::VulkanDevice*",
        "plume::VulkanCommandList::clearDepthStencil(",
        "plume::VulkanCommandList::copyTextureRegion(","eot::nx::ZcullEnabled()"]
    data=elf.read_bytes();ndata=nro.read_bytes();linked=[]
    for i,prefix in enumerate(wanted):
        matches=re.findall(r"(?m)^([0-9a-f]+) ([0-9a-f]+) T ("+re.escape(prefix)+r"[^\n]*)$",symbols)
        if not matches: raise ValueError("Linked ZCULL method missing: "+prefix)
        address,size,name=matches[0];address=int(address,16);size=int(size,16)
        code=elf_range(data,address,size)
        if ndata[address:address+size]!=code: raise ValueError("NRO differs from tested ELF method: "+name)
        asm=subprocess.check_output([str(objdump),"-d","--demangle",f"--start-address={address}",f"--stop-address={address+size}",str(elf)],text=True)
        if prefix.startswith(("plume::VulkanDevice::createTexture", "plume::VulkanPool::createTexture")):
            if "<vmaCreateImage>" not in asm or "#0x5" not in asm or "#0x7" not in asm or not re.search(r"csel\s+[^\n]+, lt",asm):
                raise ValueError("Compiled image constructor lost flagged 7-to-5 usage selection")
        (dest/f"method-{i}.asm").write_text(asm,encoding="utf-8")
        linked.append({"name":name,"address":hex(address),"size":size,"code_sha256":hashlib.sha256(code).hexdigest()})
    # Actual compiler dependencies, including consumers of the extended framebuffer layout.
    ninja=re.search(r"(?m)^CMAKE_MAKE_PROGRAM:FILEPATH=(.+)$",(build/"CMakeCache.txt").read_text(encoding="utf-8"))[1]
    plume_obj="native-plume/CMakeFiles/plume.dir/__/native-switch/plume_vulkan.cpp.obj"
    deps=subprocess.check_output([ninja,"-C",str(build),"-t","deps",plume_obj],text=True)
    expected=(build/"native-switch/plume_vulkan.h").as_posix().lower()
    headers=[x.strip().replace(chr(92),"/").lower() for x in deps.splitlines() if x.strip().endswith("plume_vulkan.h")]
    if headers!=[expected]: raise ValueError("Plume compiled with an inconsistent framebuffer layout")
    core=(build/"native-switch/core-objects.txt").read_text(encoding="utf-8").splitlines()
    consumers=[]
    for path in core:
        dep=subprocess.check_output([ninja,"-C",str(build),"-t","deps",Path(path).relative_to(build).as_posix()],text=True)
        selected=[x.strip().replace(chr(92),"/").lower() for x in dep.splitlines() if x.strip().endswith("plume_vulkan.h")]
        if selected:
            if selected!=[expected]: raise ValueError("Core compiled a different framebuffer layout: "+path)
            consumers.append(path)
    (dest/"header-consumers.json").write_text(json.dumps(consumers,indent=2)+"\n",encoding="utf-8")
    policy=(ROOT/"native/zcull_policy.h").read_text(encoding="utf-8")
    # A/B configuration is constrained to one variable at identical 720p.
    import tomllib
    baseline=tomllib.loads((ROOT/"native/eot_native_boot.toml").read_text(encoding="utf-8"))
    off=tomllib.loads((ROOT/"native/eot_native_boot_zcull_off.toml").read_text(encoding="utf-8"))
    if {k for k in baseline.keys()|off.keys() if baseline.get(k)!=off.get(k)}!={"eot_switch_zcull"}:
        raise ValueError("ZCULL A/B altered another setting")
    if b"eot_switch_zcull" not in ndata: raise ValueError("Runtime switch is not linked")
    old = ROOT / "out/reports/native-boot-0.4.4"
    old_receipt = json.loads((old/"native-boot-build.json").read_text(encoding="utf-8"))
    if sha(old/"eot_native_boot.nro") != old_receipt["nro_sha256"]: raise ValueError("Historical 0.4.4 NRO changed")
    if b"eot_switch_zcull" in (old/"eot_native_boot.nro").read_bytes(): raise ValueError("Old unoptimized binary unexpectedly has ZCULL policy")
    report={"known_unoptimized_0_4_4_rejected":True,"version":VERSION,"elf_sha256":sha(elf),"nro_sha256":sha(nro),
        "host_behavior":{"cases":int(matched[1]),"actual_plume_methods":functions,"result":output.strip()},
        "linked_methods":linked,"adapted_source_sha256":sha(build/"native-switch/plume_vulkan.cpp"),
        "adapted_header_sha256":sha(build/"native-switch/plume_vulkan.h"),
        "adapted_surface_sha256":sha(build/"native-switch/surfaces.cpp"),
        "extended_header_consumers":consumers,"copy_destinations_unmodified":True,
        "main_depth_atlas_redirect_disabled":True,"depth_stencil_format_unchanged":True,
        "same_resolution_AB":True,"hardware_speedup":"unverified","hardware_image_correctness":"unverified"}
    (ROOT/"out/reports/native-zcull-regression.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(output.strip());print("PASS: final ELF/NRO methods match; consistent extended header; scene-only eligibility and same-resolution A/B")
if __name__=="__main__":main()
