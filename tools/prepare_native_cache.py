"""Prepare and validate the complete native cache from PKZ packages and the disc executable."""
from pathlib import Path
import hashlib, importlib.util, json, re, shutil, subprocess, sys
ROOT=Path(__file__).resolve().parents[1]

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write_json(path,data):path.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
def count(path):
    text=path.read_text(encoding="utf-8")
    m=re.search(r"const size_t g_shaderCacheEntryCount = (\d+);",text)
    if not m:raise ValueError("Shader cache entry count missing")
    return int(m[1])
def run_compiler(label,directory,output,manifest,expected,compiler,common):
    receipt_path=ROOT/f"out/reports/native-{label}-shader-build.json"
    log_path=ROOT/f"out/reports/native-{label}-shader-compile.log"
    identity={"compiler_sha256":sha(compiler),"common_sha256":sha(common),
              "input_manifest_sha256":sha(manifest),
              "compiler_main_sha256":sha(ROOT/"out/native-tools/eot-shader-compiler/main.cpp")}
    if receipt_path.is_file() and output.is_file():
        old=json.loads(receipt_path.read_text(encoding="utf-8"))
        if all(old.get(k)==v for k,v in identity.items()) and old.get("cache_sha256")==sha(output) and old.get("entries")==expected and old.get("returncode")==0:
            return
    # Migrate the recorded package-only build that predates the combined cache.
    legacy=ROOT/"out/reports/native-shader-build.json"
    legacy_cache=ROOT/"out/native/shader_cache.cpp"
    legacy_log=ROOT/"out/reports/native-shader-compile.log"
    if label=="package" and legacy.is_file() and legacy_cache.is_file() and legacy_log.is_file():
        old=json.loads(legacy.read_text(encoding="utf-8"))
        if all(old.get(k)==identity[k] for k in ["compiler_sha256","common_sha256","input_manifest_sha256"]) and old.get("returncode")==0 and old.get("cache_sha256")==sha(legacy_cache) and count(legacy_cache)==expected and "WARNING:" not in legacy_log.read_text(encoding="utf-8"):
            shutil.copyfile(legacy_cache,output)
            shutil.copyfile(legacy_log,log_path)
            write_json(receipt_path,{**identity,"entries":expected,"cache_sha256":sha(output),"returncode":0,
                                     "adopted_recorded_package_cache":True,"runtime_renderer_verified":False})
            return
    print(f"Compiling {label}: {expected} shaders",flush=True)
    env=__import__("os").environ.copy()
    env["EOT_SHADER_PROGRESS"]=str(ROOT/f"out/reports/native-{label}-shader-progress.log")
    result=subprocess.run([str(compiler),str(directory),str(output),str(common)],capture_output=True,text=True,env=env)
    log_path.write_text(result.stdout+result.stderr,encoding="utf-8")
    valid=result.returncode==0 and "WARNING:" not in result.stderr and output.is_file() and count(output)==expected
    write_json(receipt_path,{**identity,"entries":count(output) if output.is_file() else 0,
                            "cache_sha256":sha(output) if output.is_file() else None,
                            "returncode":result.returncode,"all_shaders_compiled":valid,
                            "runtime_renderer_verified":False})
    if not valid:raise ValueError(f"{label} cache is incomplete or has shader/variant failures; see {log_path}")
def main():
    subprocess.run([sys.executable,str(ROOT/"tools/prepare_native_shaders.py")],check=True)
    manifest=ROOT/"out/reports/native-shader-inputs.json"
    package=json.loads(manifest.read_text(encoding="utf-8"))
    spec=importlib.util.spec_from_file_location("prep",ROOT/"tools/prepare_native_shaders.py")
    prep=importlib.util.module_from_spec(spec);spec.loader.exec_module(prep)
    image=ROOT/"out/disc-audit/default_raw_image.bin"
    if sha(image)!="3c67bc89af6c2a9d8d3e3c8af1a6a85b3d2c36af86d4c36c5d27ef0a69418a00":
        raise ValueError("Native XEX shaders require the reviewed original disc image")
    target=ROOT/"out/native/xex-shader-containers"
    target.mkdir(exist_ok=True)
    xex={}
    for offset,blob,vertex in prep.containers(image.read_bytes()):
        digest=hashlib.sha256(blob).hexdigest()
        name=digest+".bin"
        if name in package["containers"]:continue
        path=target/name
        if path.is_file():
            if path.read_bytes()!=blob:raise ValueError("XEX shader input mismatch: "+name)
        else:path.write_bytes(blob)
        xex[name]={"sha256":digest,"bytes":len(blob),"stage":"vertex" if vertex else "pixel","image":"default_raw_image.bin","offset":offset}
    if {p.name for p in target.iterdir()}!=set(xex):raise ValueError("Unexpected files in XEX shader input directory")
    xex_manifest=ROOT/"out/reports/native-xex-shader-inputs.json"
    write_json(xex_manifest,{"disc_image_sha256":sha(image),"containers":xex})
    compiler=ROOT/"out/native-tools/xenos/XenosRecomp/XenosRecomp.exe"
    common=ROOT/"sources/EdgeOfTimeRecomp/thirdparty/XenosRecomp/XenosRecomp/shader_common.h"
    package_cache=ROOT/"out/native/package_shader_cache.cpp"
    xex_cache=ROOT/"out/native/xex_shader_cache.cpp"
    run_compiler("package",ROOT/"out/native/shader-containers",package_cache,manifest,len(package["containers"]),compiler,common)
    run_compiler("xex",target,xex_cache,xex_manifest,len(xex),compiler,common)
    checker=ROOT/"out/native-tools/eot_shader_blob_check.exe"
    hashes=subprocess.run([str(checker),"--hash-inputs",str(ROOT/"out/native/shader-containers"),str(target)],capture_output=True,text=True,check=True)
    hash_manifest=ROOT/"out/reports/native-shader-hashes.json"
    data=json.loads(hashes.stdout)
    if len(data)!=len(package["containers"])+len(xex):raise ValueError("Shader hash coverage/count mismatch")
    write_json(hash_manifest,data)
    subprocess.run([sys.executable,str(ROOT/"tools/merge_native_shader_cache.py"),
                    "--input",str(package_cache),"--input",str(xex_cache),"--hash-manifest",str(hash_manifest)],check=True)
    subprocess.run([sys.executable,str(ROOT/"tools/split_native_cache.py")],check=True)
    print(f"PASS: complete {len(data)}-shader native cache verified; runtime rendering remains unverified")
if __name__=="__main__":
    try:main()
    except (ValueError,OSError,subprocess.CalledProcessError) as error:sys.exit("FAIL: "+str(error))
