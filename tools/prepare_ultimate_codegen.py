"""Run the 15 verified, bit-exact Ultimate (Port 757) codegen passes for EOT."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

PASSES = (
    ("guest_cas.py", ()),
    ("vec_byteswap.py", ()),
    ("vperm_one_source.py", ()),
    ("fp_sign_ops.py", ()),
    ("single_floats.py", ()),
    ("vec_unaligned_stores.py", ()),
    ("vec_lane_index.py", ()),
    ("vec_cvt_fixed.py", ()),
    ("vec_shift_whole.py", ()),
    ("vupkd3d_neon.py", ()),
    ("vsel_neon.py", ()),
    ("float_loads.py", ("--any-mode", "--doubles")),
    ("dot_merge.py", ()),
    ("vec_unaligned_loads.py", ()),
    ("single_stores.py", ()),
)
SUFFIXES = {".cpp", ".h", ".cmake"}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def prepare(base, source, destination):
    source_files = sorted(file for module in ("default", "gamelogic")
                          for file in (source/module).iterdir() if file.suffix in SUFFIXES)
    tools = [(base/"tools"/name, extra) for name, extra in PASSES]
    inputs = {str(file):digest(file) for file in [*source_files, *(t for t, _ in tools), Path(__file__).resolve()]}
    receipt = destination/"codegen.json"
    if receipt.is_file():
        before=json.loads(receipt.read_text(encoding="utf-8"))
        if before["inputs"]==inputs and all((destination/key).is_file() and digest(destination/key)==value
                                             for key,value in before["outputs"].items()):
            return

    for file in source_files:
        target = destination/file.relative_to(source)
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(file,target)
    log = {}
    for module in ("default","gamelogic"):
        log[module] = []
        for tool, extra in tools:
            result=subprocess.run([sys.executable,str(tool),"--gen",str(destination/module),*extra],
                                  check=True,text=True,capture_output=True)
            log[module].append(result.stdout.strip())
            print(result.stdout.strip(),flush=True)
        # single_floats.py emits REX_FMADDS_KNOWN(...) which calls rex::ppc::FmaddsSingleKnown
        # from <rex/ppc/fma_single.h> (exact Xenon single-rounding fmadd s).
        for pch in (destination/module).glob("*_pch.h"):
            text = pch.read_text(encoding="utf-8")
            if "#include <rex/ppc/fma_single.h>" not in text:
                assert "#include <rex/ppc.h>" in text
                pch.write_text(text.replace("#include <rex/ppc.h>",
                    "#include <rex/ppc.h>\n#include <rex/ppc/fma_single.h>", 1),
                    encoding="utf-8", newline="\n")
    outputs={str(file.relative_to(source)):digest(destination/file.relative_to(source)) for file in source_files}
    receipt.write_text(json.dumps(dict(inputs=inputs,outputs=outputs,log=log),indent=2)+"\n",encoding="utf-8")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("base",type=Path)
    parser.add_argument("source",type=Path)
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    prepare(args.base.resolve(),args.source.resolve(),args.destination.resolve())
