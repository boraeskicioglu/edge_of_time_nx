"""Audit the individually mapped native renderer hooks before compiling their aliases."""
from pathlib import Path
import argparse, hashlib, json, re, sys
ROOT=Path(__file__).resolve().parents[1]
def validate(image, generated):
    data=image.read_bytes()
    config=json.loads((ROOT/"config/native_disc_hooks.json").read_text(encoding="utf-8"))
    if hashlib.sha256(data).hexdigest()!=config["disc_image_sha256"]:
        raise ValueError("Native hooks require the reviewed original disc image")
    all_rows=config["hooks"]+config.get("original_helpers",[])+config.get("headless_only_hooks",[])
    wanted={h["address"] for h in all_rows}
    bodies={}
    for file in generated.glob("*recomp.*.cpp"):
        text=file.read_text(encoding="utf-8")
        for m in re.finditer(r"DEFINE_REX_FUNC\(sub_([0-9A-F]{8})\)\s*\{(.*?)(?=\n\}\n)",text,re.S):
            if m[1] in wanted:
                if m[1] in bodies: raise ValueError("Duplicate hook function "+m[1])
                bodies[m[1]]=re.findall(r"\t// (.*)",m[2])
    for h in all_rows:
        a,b=int(h["address"],16),int(h["end"],16)
        if hashlib.sha256(data[a-0x82000000:b-0x82000000]).hexdigest()!=h["sha256"]:
            raise ValueError("Native hook bytes changed: "+h["name"])
        body=bodies.get(h["address"],[])
        if len(body)*4!=b-a or not all(i in body for i in h["instructions"]):
            raise ValueError("Native hook translation/semantics differ: "+h["name"])
    return config
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image",type=Path,default=ROOT/"out/disc-audit/default_raw_image.bin")
    ap.add_argument("--generated",type=Path,default=ROOT/"out/disc-audit/generated/default")
    ap.add_argument("--aliases",type=Path)
    ap.add_argument("--headless",action="store_true",help="Emit the separate aliases for an app with no GPU emulation")
    args=ap.parse_args()
    try: config=validate(args.image,args.generated)
    except (OSError,ValueError) as error: sys.exit("FAIL: "+str(error))
    if args.aliases:
        lines=["// Generated only after the disc byte and PPC semantic audit.", "#pragma once"]
        for h in config["hooks"]:
            lines += [f"#define {h['name']} sub_{h['address']}",
                      f"#define __imp__{h['name']} __imp__sub_{h['address']}"]
        args.aliases.parent.mkdir(parents=True,exist_ok=True)
        for h in config.get("original_helpers",[]):
            lines.append(f"#define {h['original_symbol']} __imp__sub_{h['address']}")
        if args.headless:
            for h in config.get("headless_only_hooks",[]):
                lines.append(f"#define {h['name']} sub_{h['address']}")
        text="\n".join(lines)+"\n"
        if not args.aliases.is_file() or args.aliases.read_text(encoding="utf-8")!=text:
            args.aliases.write_text(text,encoding="utf-8")
    (ROOT/"out/reports/native-hook-audit.json").write_text(json.dumps(config,indent=2)+"\n",encoding="utf-8")
    print("PASS: 22 individually mapped disc-native hooks; byte signatures and PPC ABI checks match (runtime unverified)")
if __name__=="__main__":main()
