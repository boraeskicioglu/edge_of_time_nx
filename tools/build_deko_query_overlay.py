"""Precompile all observed LOD-zero sampler2D TXQ variants (with format+early-depth)."""
import concurrent.futures
import importlib.util
import json
import os
import re
import struct
from build_deko_format_overlay import ROOT, compile_shader, expanded, fnv, payload, stats, write_archive
from prepare_deko_validation import txq_stats

FOLDER = ROOT / "out/deko-query-overlay-v3"

def load_txq_module():
    optimizer = ROOT / "sources/research/sa2-deko/tools/deko3d_glsl_opt.py"
    spec = importlib.util.spec_from_file_location("eot_txq", optimizer)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def build():
    module = load_txq_module()
    manifest = json.loads((ROOT / "config/deko_observed_ps.json").read_text(encoding="utf-8"))
    hashes = list(manifest["txq_eligible"])
    env = dict(os.environ, UAM_BANJO_FLAGS="1471")
    env["PATH"] = "F:/msys2/mingw64/bin;" + env["PATH"]

    def one(h):
        fmt_dir = ROOT / f"out/deko-format-overlay-v2/{h}-0"
        source = (fmt_dir / "spec0-generic.glsl").read_text(encoding="utf-8")
        queries = list(module.TXQ_RE.finditer(source))
        assert queries and len(queries) == source.count("textureSize(")
        assert all(f"uniform sampler2D {q[1]};" in source for q in queries)
        table_source = module.pass_txq(source)
        assert f"txq=0x{sum(1 << n for n in {int(q[2]) for q in queries}):x}" in table_source
        early_available = "SPIRV_CROSS_CONSTANT_ID_2" in table_source
        reference = module.TXQ_RE.sub(lambda q: f"ivec2(g_UboTexSize.v[{q[2]}u].xy)", source)
        reference = re.sub(r"^// banjo-dk .*", table_source.splitlines()[1], reference, count=1, flags=re.M)
        reference = module.insert_before_main(reference, module.TXQ_DECL)
        folder = FOLDER / h
        folder.mkdir(parents=True, exist_ok=True)
        records, rows, default = [], [], None
        for alpha in (0, 2):
            for output in (0xffffffff, 0):
                for early in ((0, 1) if early_available else (0,)):
                    tag = f"{alpha}-{output}-{early}"
                    table_glsl = expanded(table_source, alpha, output, early)
                    code = compile_shader(table_glsl, folder / f"table-{tag}.dksh", env)
                    expected = compile_shader(expanded(reference, alpha, output, early), folder / f"ref-{tag}.dksh", env)
                    assert code == expected, (h, tag)
                    assert txq_stats(code)["txq"] == 0, (h, tag)
                    rows.append(dict(alpha=alpha, output=output, early=early, stats=stats(code)))
                    if alpha == 0 and output == 0xffffffff and early == 0:
                        default = code
                    else:
                        records.append(payload(1, 4, fnv(table_glsl.encode()), code))
        assert default
        glsl = table_source.encode()
        records.append(payload(0, 4, int(h, 16), struct.pack("<4I", 0x334b4442, 4, len(glsl), len(default)) + glsl + default))
        return (records, len(glsl), len(rows), 0), dict(hash=h, early_depth=early_available, variants=rows)

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        done = list(pool.map(one, hashes))
    batches = [d[0] for d in done]
    receipt = [d[1] for d in done]
    archive = write_archive(FOLDER / "eot_deko_queries.eotd", batches)
    (FOLDER / "report.json").write_text(json.dumps(dict(archive=archive, shaders=receipt), indent=2), encoding="utf-8")
    print(f"PASS: {len(receipt)} TXQ shaders, {sum(len(r['variants']) for r in receipt)} format+early+TXQ variants verified")

if __name__ == "__main__":
    build()
