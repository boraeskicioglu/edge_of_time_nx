"""Verify the cross-compiled native core, exact disc-hook symbols and optional cache object."""
from pathlib import Path
import argparse,hashlib,json,re,subprocess
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build",type=Path,default=ROOT/"out/boot-switch")
    ap.add_argument("--devkitpro",type=Path,default=Path("F:/msys2/opt/devkitpro"))
    ap.add_argument("--require-cache",action="store_true")
    args=ap.parse_args()
    lists=[args.build/"native-switch/core-objects.txt"]
    if args.require_cache:lists.append(args.build/"native-switch/cache-objects.txt")
    objects=[Path(s) for p in lists for s in p.read_text(encoding="utf-8").splitlines() if s]
    for p in objects:
        header=p.read_bytes()[:20]
        if header[:5]!=b"\x7fELF\x02" or header[5]!=1 or int.from_bytes(header[18:20],"little")!=183:
            raise ValueError("Non-AArch64 ELF64 native object: "+str(p))
    nm=args.devkitpro/"devkitA64/bin/aarch64-none-elf-nm.exe"
    text=subprocess.run([str(nm),"--defined-only",*[str(p) for p in objects]],capture_output=True,text=True,check=True).stdout
    hooks=json.loads((ROOT/"config/native_disc_hooks.json").read_text(encoding="utf-8"))["hooks"]
    for h in hooks:
        if len(re.findall(r"\bT sub_"+h["address"]+r"$",text,re.M))!=1:
            raise ValueError("Missing/duplicate strong native disc hook "+h["name"])
    nro=args.build/"eot_boot.nro"
    if sha(nro)!="968f42088a5b7e7ff5d2ed3276fee7553cc4e744ff7ca28729d2ef7ab03b890a":
        raise ValueError("The archived reference-GPU diagnostic NRO unexpectedly changed")
    receipt={"objects":{str(p.relative_to(ROOT)):sha(p) for p in objects},
             "aarch64_elf64_objects":len(objects),"strong_native_hooks":len(hooks),
             "full_cache_object_verified":args.require_cache,"existing_nro_sha256":sha(nro),
             "validation_scope":"cross-compiled objects; final NRO checked separately", "final_nro_link_checked":False,"native_runtime_rendering_verified":False}
    (ROOT/"out/reports/native-cross-build.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(f"PASS: {len(objects)} AArch64 ELF64 objects and 22 strong disc hook symbols; existing NRO unchanged")
if __name__=="__main__":main()
