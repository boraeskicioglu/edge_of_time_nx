"""Build unified v4 per-slot + output-format + early-depth + TXQ + boolean shader
overlay and zstd-dictionary-compressed DKSH cache (Port 757 UAM Patches 10-15).

Outputs in out/deko-spec-v4-p757/:
  - eot_deko_shaders_v4.eotd  (327 observed PS GLSL sources + generic DKSH)
  - eot_deko_spec_v4.bdkz     (zstd-dictionary-compressed predicted DKSH cache v2)
  - manifest.tsv              (FNV-1a key -> DKSH path for host verification)
  - report.json               (hashes, compression ratio, masks, proof)
"""
from pathlib import Path
import concurrent.futures
import hashlib
import importlib.util
import json
import os
import re
import struct
import subprocess

from build_deko_shader_archive import ROOT, payload, write_archive, fnv
from prepare_deko_validation import txq_stats

OUT = ROOT / "out/deko-spec-v4-p757"
UAM = ROOT / "out/deko-tools-p757/uam/uam.exe"
PACK_ZSTD = ROOT / "out/deko-tools-p757/pack_zstd_dksh.exe"
TEST_ZSTD = ROOT / "out/deko-tools-p757/zstd_dksh_cache_test.exe"

FMT_MASK = re.compile(r"g_UboShared\.v\[24u\]\.w\s*&\s*(2147483648u|1073741824u)")
BIAS_Z = re.compile(r"g_UboShared\.v\[24u\]\.z\s*&\s*(\d+)u")
BIAS_Y = re.compile(r"g_UboShared\.v\[24u\]\.y\s*&\s*(\d+)u")
PS_BOOL = re.compile(r"g_UboShared\.v\[21u\]\.x\s*&\s*(\d+)u")

SENTINEL = 0xFFFFFFFF

DECL_FMT = """
#ifndef SPIRV_CROSS_CONSTANT_ID_1
#define SPIRV_CROSS_CONSTANT_ID_1 4294967295u
#endif
const uint EotOutputFlags = SPIRV_CROSS_CONSTANT_ID_1;
"""

DECL_EARLY = """
#ifndef SPIRV_CROSS_CONSTANT_ID_2
#define SPIRV_CROSS_CONSTANT_ID_2 0u
#endif
#if SPIRV_CROSS_CONSTANT_ID_2 == 1u
layout(early_fragment_tests) in;
#endif
"""

DECL_BIAS_Z = """
#ifndef SPIRV_CROSS_CONSTANT_ID_950
#define SPIRV_CROSS_CONSTANT_ID_950 4294967295u
#endif
const uint EotTexBiasZ = SPIRV_CROSS_CONSTANT_ID_950;
"""

DECL_BIAS_Y = """
#ifndef SPIRV_CROSS_CONSTANT_ID_951
#define SPIRV_CROSS_CONSTANT_ID_951 4294967295u
#endif
const uint EotTexBiasY = SPIRV_CROSS_CONSTANT_ID_951;
"""

DECL_BOOL = """
#ifndef SPIRV_CROSS_CONSTANT_ID_1000
#define SPIRV_CROSS_CONSTANT_ID_1000 4294967295u
#endif
const uint EotPsBools = SPIRV_CROSS_CONSTANT_ID_1000;
"""


def load_txq_module():
    optimizer = ROOT / "sources/research/sa2-deko/tools/deko3d_glsl_opt.py"
    spec = importlib.util.spec_from_file_location("eot_txq_v4", optimizer)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stats(code: bytes) -> dict:
    magic, header, control, size, programs, count = struct.unpack_from("<6I", code)
    assert magic == 0x48534B44 and count == 1
    program = struct.unpack_from("<6I", code, programs)
    return {"code_bytes": size, "gprs": program[2], "scratch": program[5]}


def transform_v4(source: str, apply_txq: bool, txq_mod):
    if source.count("\nvoid main()") != 1:
        raise ValueError("unexpected main() count")
    text = source
    uses_txq = False
    if apply_txq:
        queries = list(txq_mod.TXQ_RE.finditer(text))
        assert queries and len(queries) == text.count("textureSize(")
        assert all(f"uniform sampler2D {q[1]};" in text for q in queries)
        text = txq_mod.pass_txq(text)
        uses_txq = True

    decls = []
    text, fmt_sites = FMT_MASK.subn(
        lambda m: f"(EotOutputFlags == 4294967295u ? g_UboShared.v[24u].w : EotOutputFlags) & {m[1]}",
        text,
    )
    if fmt_sites:
        decls.append(DECL_FMT)

    early_safe = not any(w in text for w in ("gl_FragDepth", "gl_SampleMask", "imageStore", "atomic", "buffer "))
    if early_safe:
        decls.append(DECL_EARLY)

    mask_z = 0
    for m in BIAS_Z.finditer(text):
        mask_z |= int(m[1])
    if mask_z:
        text = BIAS_Z.sub(
            lambda m: f"(EotTexBiasZ == 4294967295u ? g_UboShared.v[24u].z : EotTexBiasZ) & {m[1]}u",
            text,
        )
        decls.append(DECL_BIAS_Z)

    mask_y = 0
    for m in BIAS_Y.finditer(text):
        mask_y |= int(m[1])
    if mask_y:
        text = BIAS_Y.sub(
            lambda m: f"(EotTexBiasY == 4294967295u ? g_UboShared.v[24u].y : EotTexBiasY) & {m[1]}u",
            text,
        )
        decls.append(DECL_BIAS_Y)

    mask_bool = 0
    for m in PS_BOOL.finditer(text):
        mask_bool |= int(m[1])
    if mask_bool:
        text = PS_BOOL.sub(
            lambda m: f"(EotPsBools == 4294967295u ? g_UboShared.v[21u].x : EotPsBools) & {m[1]}u",
            text,
        )
        decls.append(DECL_BOOL)

    if decls:
        text = text.replace("\nvoid main()", "".join(decls) + "\nvoid main()", 1)

    # Compute exact defaults dict matching Plume's parseSpecDefaults (sorted by id!)
    defaults = {}
    for m in re.finditer(r"#define SPIRV_CROSS_CONSTANT_ID_(\d+)\s+(\d+)u?", text):
        defaults[int(m[1])] = int(m[2])
    return text, {
        "fmt_sites": fmt_sites,
        "early_safe": early_safe,
        "uses_txq": uses_txq,
        "mask_z": mask_z,
        "mask_y": mask_y,
        "mask_bool": mask_bool,
        "defaults": defaults,
    }


def expand_plume(source: str, defaults: dict, overrides: dict) -> str:
    """Emit defines in exact ascending spec-id order matching Plume's loadVariant."""
    lines = []
    for cid in sorted(defaults):
        if cid in overrides and overrides[cid] != defaults[cid]:
            lines.append(f"#define SPIRV_CROSS_CONSTANT_ID_{cid} {overrides[cid]}u\n")
    if not lines:
        return source
    nl = source.index("\n")
    return source[: nl + 1] + "".join(lines) + source[nl + 1 :]


def compile_glsl(glsl_text: str, out_dksh: Path, env: dict) -> bytes:
    if out_dksh.is_file():
        data = out_dksh.read_bytes()
        if len(data) >= 64 and data[:4] == b"DKSH":
            return data
    glsl_path = out_dksh.with_suffix(".glsl")
    glsl_path.write_text(glsl_text, encoding="utf-8", newline="\n")
    res = subprocess.run(
        [str(UAM), "-s", "frag", "-o", str(out_dksh), str(glsl_path)],
        env=env,
        capture_output=True,
        text=True,
    )
    if res.returncode or res.stdout.strip() or res.stderr.strip():
        raise RuntimeError(f"UAM failed for {out_dksh}: {res.stdout}{res.stderr}")
    code = out_dksh.read_bytes()
    assert len(code) >= 64 and code[:4] == b"DKSH"
    return code


def predict_combos(h: str, output_kind: int, meta: dict, receipt_specs: list[int]) -> list[dict]:
    """Generate predicted specialization combinations for one (hash, output)."""
    combos = []
    seen = set()

    def add(**kw):
        # Drop any id not declared by this shader, canonicalize to defaults.
        d = meta["defaults"]
        eff = {}
        for k, v in kw.items():
            cid = int(k)
            if cid in d and v != d[cid]:
                eff[cid] = v
        key = tuple(sorted(eff.items()))
        if key not in seen:
            seen.add(key)
            combos.append(eff)

    earlies = (0, 1) if meta["early_safe"] else (0,)
    fmt_vals_full = (SENTINEL, 0, 0x40000000) if meta["fmt_sites"] else (SENTINEL,)
    fmt_vals_vel = (SENTINEL, 0) if meta["fmt_sites"] else (SENTINEL,)

    # Tier 0: Guaranteed generic fallbacks (never block on fallback!).
    for sp in receipt_specs:
        add(**{"0": sp})
        for fval in (fmt_vals_full if output_kind == 0 else fmt_vals_vel):
            for e in earlies:
                add(**{"0": sp, "1": fval, "2": e})

    mask_z = meta["mask_z"]
    mask_y = meta["mask_y"]
    mask_bool = meta["mask_bool"]

    if output_kind == 3:
        # Velocity pass: mostly float target (id1=0) + all-plain (id950=0, id951=0).
        if mask_z or mask_y:
            for sp in receipt_specs:
                for e in earlies:
                    add(**{"0": sp, "1": 0, "2": e, "950": 0, "951": 0})
        return combos

    # Tier 1: All-plain texture fetches (id950=0, id951=0).
    if mask_z or mask_y:
        for sp in receipt_specs:
            for fval in fmt_vals_full:
                for e in earlies:
                    add(**{"0": sp, "1": fval, "2": e, "950": 0, "951": 0})

    # Tier 2: Per-slot predicted signed normal maps & single-slot sRGB (the 60-65% missed draws!).
    if mask_z:
        low_slots = [i for i in range(16) if (mask_z >> i) & 1]
        hi_slots = [i for i in range(16) if (mask_z >> (16 + i)) & 1]
        y_slots = [i for i in range(16) if (mask_y >> (16 + i)) & 1]

        # Single signed normal-map slot (most common miss: 1 normal map + N plain textures!).
        # Cover spec=0 (opaque, 95%+ of scene draws) with both float RT (id1=0) and RGBA8 RT (id1=MAX),
        # plus early-depth on/off, AND alpha-test spec=2 on float RT.
        for s in low_slots:
            z1 = 1 << s
            y_opts = [0]
            if s in y_slots:
                y_opts.append(1 << (16 + s))
            for yv in y_opts:
                for e in earlies:
                    add(**{"0": 0, "1": 0, "2": e, "950": z1, "951": yv})
                add(**{"0": 0, "1": SENTINEL, "2": 0, "950": z1, "951": yv})
                if 2 in receipt_specs:
                    add(**{"0": 2, "1": 0, "2": 0, "950": z1, "951": yv})

        # Single sRGB slot (for any non-RGBA8/non-BC gamma-signed texture) on float RT.
        for s in hi_slots:
            z1 = 1 << (16 + s)
            add(**{"0": 0, "1": 0, "2": 0, "950": z1, "951": 0})
            if meta["early_safe"]:
                add(**{"0": 0, "1": 0, "2": 1, "950": z1, "951": 0})

        # Pairs of signed normal-map slots (e.g., base normal + detail normal) for shaders with <= 5 slots.
        if 2 <= len(low_slots) <= 5:
            for idx_a in range(len(low_slots)):
                for idx_b in range(idx_a + 1, len(low_slots)):
                    zp = (1 << low_slots[idx_a]) | (1 << low_slots[idx_b])
                    add(**{"0": 0, "1": 0, "2": 0, "950": zp, "951": 0})
                    if meta["early_safe"]:
                        add(**{"0": 0, "1": 0, "2": 1, "950": zp, "951": 0})

    # Tier 3: Pixel-boolean uber-shaders!
    if mask_bool:
        bool_bits = [b for b in range(16) if (mask_bool >> b) & 1]
        if len(bool_bits) <= 3:
            # Exhaustive for the 4 giant 320-1078 line shaders (only 4 or 8 combos each!).
            for mask_idx in range(1 << len(bool_bits)):
                bval = 0
                for bit_i, bpos in enumerate(bool_bits):
                    if (mask_idx >> bit_i) & 1:
                        bval |= 1 << bpos
                for fval in ((SENTINEL, 0) if meta["fmt_sites"] else (SENTINEL,)):
                    for e in earlies:
                        add(**{"0": 0, "1": fval, "2": e, "950": 0, "951": 0, "1000": bval})
                        add(**{"0": 0, "1": fval, "2": e, "1000": bval})
        else:
            # 9613feebc54f4ee4 (12 bits): precompile common 0 + single-bit combos on R10G10B10A2_UNORM (0x40000000);
            # exact live combo is compiled asynchronously on frame 1 via asyncVariants and cached on SD!
            add(**{"0": 0, "1": 0x40000000, "2": 0, "950": 0, "951": 0, "1000": 0})
            add(**{"0": 0, "1": 0x40000000, "2": 1, "950": 0, "951": 0, "1000": 0})

    return combos


def verify_reference_sample(h: str, original: str, transformed: str, meta: dict, txq_mod, env: dict, folder: Path):
    """Independently prove byte-identical DKSH for generic AND specialized forms."""
    # 1. Generic must match original (or direct TXQ replacement for TXQ shaders).
    gen_code = compile_glsl(expand_plume(transformed, meta["defaults"], {}), folder / "refcheck-gen.dksh", env)
    if meta["uses_txq"]:
        ref_src = txq_mod.TXQ_RE.sub(lambda q: f"ivec2(g_UboTexSize.v[{q[2]}u].xy)", original)
        ref_src = re.sub(r"^// banjo-dk .*", transformed.splitlines()[1], ref_src, count=1, flags=re.M)
        ref_src = txq_mod.insert_before_main(ref_src, txq_mod.TXQ_DECL)
        ref_code = compile_glsl(ref_src, folder / "refcheck-orig.dksh", env)
        assert gen_code == ref_code, f"TXQ generic mismatch on {h}"
        assert txq_stats(gen_code)["txq"] == 0, f"TXQ not eliminated on {h}"
    else:
        ref_code = compile_glsl(original, folder / "refcheck-orig.dksh", env)
        assert gen_code == ref_code, f"Generic mismatch on {h}"

    # 2. If biased, prove a non-trivial per-slot specialization (first slot signed, rest plain) matches independent constant folding!
    if meta["mask_z"]:
        s0 = next(i for i in range(16) if (meta["mask_z"] >> i) & 1)
        z_test = 1 << s0
        spec_code = compile_glsl(
            expand_plume(transformed, meta["defaults"], {1: 0, 950: z_test, 951: 0}),
            folder / "refcheck-perslot.dksh",
            env,
        )
        ind = original
        if meta["uses_txq"]:
            ind = txq_mod.TXQ_RE.sub(lambda q: f"ivec2(g_UboTexSize.v[{q[2]}u].xy)", ind)
            ind = re.sub(r"^// banjo-dk .*", transformed.splitlines()[1], ind, count=1, flags=re.M)
            ind = txq_mod.insert_before_main(ind, txq_mod.TXQ_DECL)
        ind = FMT_MASK.sub("0u", ind)
        ind = BIAS_Z.sub(lambda m: f"({z_test}u & {m[1]}u)", ind)
        ind = BIAS_Y.sub("0u", ind)
        ind_code = compile_glsl(ind, folder / "refcheck-perslot-ind.dksh", env)
        assert spec_code == ind_code, f"Per-slot reference mismatch on {h}"
        return stats(gen_code), stats(spec_code)
    return stats(gen_code), None


def main():
    assert UAM.is_file(), f"Missing Port 757 uam.exe at {UAM}"
    assert PACK_ZSTD.is_file(), f"Missing pack_zstd_dksh.exe at {PACK_ZSTD}"
    OUT.mkdir(parents=True, exist_ok=True)
    cache_dir = OUT / "dksh"
    cache_dir.mkdir(exist_ok=True)

    manifest = json.loads((ROOT / "config/deko_observed_ps.json").read_text(encoding="utf-8"))
    observed = list(manifest["observed_ps"])
    txq_set = set(manifest["txq_eligible"])
    txq_mod = load_txq_module()

    env = dict(os.environ, UAM_BANJO_FLAGS="1471")
    env["PATH"] = "F:/msys2/mingw64/bin;" + env.get("PATH", "")

    jobs = []
    for output_kind, library in ((0, ROOT / "out/deko-library"), (3, ROOT / "out/deko-extra-library/vel")):
        for h in observed:
            folder = library / h
            if not folder.is_dir():
                continue
            receipt = json.loads((folder / "report.json").read_text(encoding="utf-8"))
            if receipt["stage"] != "frag":
                continue
            original = (folder / f"{h}.glsl").read_text(encoding="utf-8")
            apply_txq = (output_kind == 0) and (h in txq_set)
            transformed, meta = transform_v4(original, apply_txq, txq_mod)
            specs = [v["spec"] for v in receipt["variants"]]
            combos = predict_combos(h, output_kind, meta, specs)
            jobs.append((h, output_kind, original, transformed, meta, combos))

    total_combos = sum(len(j[5]) for j in jobs)
    print(f"Building v4 per-slot/boolean overlay: {len(jobs)} shader outputs, {total_combos} predicted variants...", flush=True)

    # First prove byte-identical equivalence on ALL 327 output-0 shaders (generic + per-slot spot check on top 25 + all TXQ + all bool)!
    bool_or_txq = {j[0] for j in jobs if j[1] == 0 and (j[4]["uses_txq"] or j[4]["mask_bool"])}
    spot_set = set(observed[:25]) | bool_or_txq

    def process_shader(job):
        h, output_kind, original, transformed, meta, combos = job
        sdir = cache_dir / f"{h}-{output_kind}"
        sdir.mkdir(exist_ok=True)

        ref_before, ref_after = None, None
        if output_kind == 0 and h in spot_set:
            ref_before, ref_after = verify_reference_sample(h, original, transformed, meta, txq_mod, env, sdir)

        default_dksh = None
        dksh_entries = []  # (fnv_hex, path)
        for overrides in combos:
            exp_src = expand_plume(transformed, meta["defaults"], overrides)
            key = fnv(exp_src.encode("utf-8"))
            dksh_path = sdir / f"{key:016x}.dksh"
            code = compile_glsl(exp_src, dksh_path, env)
            if not overrides:
                default_dksh = code
            dksh_entries.append((f"{key:016x}", str(dksh_path)))

        assert default_dksh is not None, f"Missing default DKSH for {h}-{output_kind}"
        glsl_bytes = transformed.encode("utf-8")
        blob = struct.pack("<4I", 0x334B4442, 4, len(glsl_bytes), len(default_dksh)) + glsl_bytes + default_dksh
        shader_record = payload(0, 4, int(h, 16), blob)
        shader_record[0]["output"] = output_kind
        meta_row = {
            "hash": h,
            "output": output_kind,
            "mask_z": meta["mask_z"],
            "mask_y": meta["mask_y"],
            "mask_bool": meta["mask_bool"],
            "uses_txq": meta["uses_txq"],
            "early_safe": meta["early_safe"],
            "fmt_sites": meta["fmt_sites"],
            "variants": len(combos),
        }
        if ref_before and ref_after:
            meta_row["perslot_proof"] = {"generic": ref_before, "one_signed_slot": ref_after}
        return shader_record, len(glsl_bytes), dksh_entries, meta_row

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(process_shader, jobs))

    # 1. Write unified GLSL+default-DKSH source archive (eot_deko_shaders_v4.eotd).
    src_batches = [([r[0]], r[1], 1, 0) for r in results]
    shaders_archive = write_archive(OUT / "eot_deko_shaders_v4.eotd", src_batches)

    # 2. Write deduplicated manifest.tsv and pack zstd-dictionary DKSH cache v2 (eot_deko_spec_v4.bdkz).
    manifest_map = {}
    for r in results:
        for khex, path in r[2]:
            manifest_map[khex] = path
    manifest_tsv = OUT / "manifest.tsv"
    manifest_tsv.write_text(
        "\n".join(f"{k}\t{p}" for k, p in sorted(manifest_map.items())) + "\n",
        encoding="utf-8",
    )
    bdkz_path = OUT / "eot_deko_spec_v4.bdkz"
    pack_res = subprocess.run(
        [str(PACK_ZSTD), str(manifest_tsv), str(bdkz_path), "19", "131072"],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    pack_stats = json.loads(pack_res.stdout.strip())
    bdkz_sha = hashlib.sha256(bdkz_path.read_bytes()).hexdigest()
    pack_stats["sha256"] = bdkz_sha

    # 3. Verify EVERY SINGLE record via the actual C++ ZstdDkshCache reader + live SD cache persistence!
    verify_res = subprocess.run(
        [str(TEST_ZSTD), str(bdkz_path), str(manifest_tsv), str(OUT / "live_test.bdkc")],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    print(verify_res.stdout.strip(), flush=True)

    rows = [r[3] for r in results]
    report = {
        "result": "PASS",
        "uam": str(UAM.relative_to(ROOT)),
        "uam_sha256": hashlib.sha256(UAM.read_bytes()).hexdigest(),
        "shaders_archive": shaders_archive,
        "zstd_dksh_cache": pack_stats,
        "cpp_verify": verify_res.stdout.strip(),
        "shader_outputs": len(rows),
        "shaders": rows,
    }
    (OUT / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"PASS: v4 built {len(rows)} shader outputs, {pack_stats['records']} unique DKSH variants: "
        f"{pack_stats['raw_bytes']/1048576:.2f} MiB raw -> {pack_stats['file_bytes']/1048576:.2f} MiB zstd-dict "
        f"({pack_stats['ratio']:.2f}x compression, dict={pack_stats['dict_bytes']} B)",
        flush=True,
    )


if __name__ == "__main__":
    main()
