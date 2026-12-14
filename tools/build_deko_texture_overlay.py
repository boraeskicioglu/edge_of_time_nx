"""Compile the no-conversion path of all observed EOT pixel programs (with format+early+TXQ)."""
import concurrent.futures
import json
import os
import re
import struct
from pathlib import Path
from build_deko_format_overlay import ROOT, compile_shader, expanded, fnv, payload, stats, write_archive
from build_deko_query_overlay import load_txq_module

TEST = re.compile(r"g_UboShared\.v\[24u\]\.([yz]) & (\d+)u")
FOLDER = ROOT / "out/deko-texture-overlay-v3"

def build():
    manifest = json.loads((ROOT / "config/deko_observed_ps.json").read_text(encoding="utf-8"))
    txq_set = set(manifest["txq_eligible"])
    txq_mod = load_txq_module()
    env = dict(os.environ, UAM_BANJO_FLAGS="1471")
    env["PATH"] = "F:/msys2/mingw64/bin;" + env["PATH"]

    jobs = []
    for h in manifest["observed_ps"]:
        old = ROOT / f"out/deko-format-overlay-v2/{h}-0"
        src = (old / "spec0-generic.glsl").read_text(encoding="utf-8")
        masks = {"y": 0, "z": 0}
        for lane, bit in TEST.findall(src):
            masks[lane] |= int(bit)
        if not (masks["y"] or masks["z"]):
            continue
        stripped = TEST.sub("", src)
        if any(f"g_UboShared.v[24u].{lane}" in stripped for lane, m in masks.items() if m):
            continue
        jobs.append((h, old, src, masks, h in txq_set))

    def one(job):
        h, old, src, masks, uses_txq = job
        base_src = txq_mod.pass_txq(src) if uses_txq else src
        fast = TEST.sub("0u", base_src)
        early_available = "SPIRV_CROSS_CONSTANT_ID_2" in fast
        # Independent reference: set every unrelated bit in the original words.
        reference = base_src
        for lane, mask in masks.items():
            if not mask:
                continue
            word = f"g_UboShared.v[24u].{lane}"
            assert word not in TEST.sub("", base_src)
            reference = reference.replace(word, f"{0xffffffff ^ mask}u")
        folder = FOLDER / h
        folder.mkdir(parents=True, exist_ok=True)
        records, variants, default = [], [], None
        for alpha in (0, 2):
            for output in (0xffffffff, 0):
                for early in ((0, 1) if early_available else (0,)):
                    name = f"{alpha}-{output}-{early}"
                    glsl = expanded(fast, alpha, output, early)
                    code = compile_shader(glsl, folder / (name + ".dksh"), env)
                    expected = compile_shader(expanded(reference, alpha, output, early),
                                              folder / (name + "-ref.dksh"), env)
                    assert code == expected, (h, name)
                    if not alpha and output == 0xffffffff and not early:
                        default = code
                    else:
                        records.append(payload(1, 4, fnv(glsl.encode()), code))
                    old_name = f"spec{alpha}-{output}-early" if early else f"spec{alpha}-" + ("linear" if output == 0 else "generic")
                    variants.append(dict(alpha=alpha, output=output, early=early, fast=stats(code),
                                         old=stats((old / (old_name + ".dksh")).read_bytes())))
        assert default
        data = fast.encode()
        blob = struct.pack("<4I", 0x334b4442, 4, len(data), len(default)) + data + default
        records.append(payload(0, 4, int(h, 16), blob))
        return (records, len(data), len(variants), 0), dict(hash=h, masks=masks, uses_txq=uses_txq, variants=variants)

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        done = list(pool.map(one, jobs))
    batches = [d[0] for d in done]
    rows = [d[1] for d in done]
    archive = write_archive(FOLDER / "eot_deko_textures.eotd", batches)
    (FOLDER / "report.json").write_text(json.dumps(dict(archive=archive, shaders=rows), indent=2), encoding="utf-8")
    print(f"PASS: {len(rows)} shaders, {sum(len(r['variants']) for r in rows)} independently compared variants")

if __name__ == "__main__":
    build()
