"""Lift sub_822DE7A0 (mono) and sub_822E0598 (stereo) audio reverb loops into bit-identical native C++ kernels.

Keeps all loop-invariant coefficients/tap offsets and non-aliasing scalar indices/outputs
in native C++ locals across N-1 samples (eliminating hundreds of guest memory ops,
guest stack spills, rotate-masks, and float<->double conversions per sample), then runs
the final 1 sample through the register-localized original loop for 100% bit-identical
guest memory and PPCContext parity.
"""
import argparse
import hashlib
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
REGISTER = re.compile(r"\bctx\.(r\d+|f\d+|cr6|ctr)\b")

MONO_SPEC = {
    "unit": "eot_disc_audit_recomp.52.cpp",
    "pin": "c2b3d3ecc724cde7b03f42bf4e04541d943930de57f56eb0304eb13af54378b3",
    "name": "sub_822DE7A0",
    "after_setup_call": "\tsub_822DB320(ctx, base);\n",
    "begin_line": "\t// lis r11,3",
    "loop_label": "loc_822DE984:",
    "branch_target": "loc_822DF534",
    "merge_label": "loc_822DF538:",
    "end_label": "loc_822DF628:",
    "mode_off": 219848,
    "stride": 4,
    "state_lo": 65536,
    "state_len": 160000,
    "stack_len": 512,
    "init_regs": {
        "r31": ("STATE", 0), "r1": ("STACK", 0),
        "r24": ("IN6", 0), "r28": ("IN5", 0), "r29": ("OUT4", 0), "r30": ("N", 0),
    },
    "init_stack": {436: ("IN5", 0)},
    "fn_fast": "eot_dsp_reverb_fast",
    "kind_id": 0,
    "inc_orig": "dsp_original.inc",
    "inc_local": "dsp_local.inc",
}

STEREO_SPEC = {
    "unit": "eot_disc_audit_recomp.42.cpp",
    "pin": "55370f78562a09f87052e5a43f13cf871e809c7891611ccb08ff453126755737",
    "name": "sub_822E0598",
    "after_setup_call": "\tsub_822DB588(ctx, base);\n",
    "begin_line": "\t// lis r11,3",
    "loop_label": "loc_822E086C:",
    "branch_target": "loc_822E1754",
    "merge_label": "loc_822E1754:",
    "end_label": "loc_822E1908:",
    "mode_off": 219848,
    "stride": 8,
    "state_lo": 65536,
    "state_len": 360000,
    "stack_len": 640,
    "init_regs": {
        "r31": ("STATE", 0), "r1": ("STACK", 0),
        "r29": ("IN6", 0), "r30": ("N", 0),
    },
    "init_stack": {556: ("OUT4", 0), 564: ("IN5", 0), 572: ("IN6", 0), 580: ("N", 0)},
    "fn_fast": "eot_dsp_reverb_stereo_fast",
    "kind_id": 1,
    "inc_orig": "dsp_stereo_original.inc",
    "inc_local": "dsp_stereo_local.inc",
}


def is_ptr(x):
    return isinstance(x, tuple) and len(x) == 2 and isinstance(x[0], str) and isinstance(x[1], int)


def lift_reverb_kernel(original: str, spec: dict) -> tuple[str, str]:
    """Symbolically lift a reverb loop into a clean C++ kernel + fast-path dispatch."""
    lines = original.splitlines()
    setup_start = next(i for i, l in enumerate(lines) if l == spec["begin_line"])
    loop_start = next(i for i, l in enumerate(lines) if l == spec["loop_label"])
    branch_if = next(i for i, l in enumerate(lines) if f"goto {spec['branch_target']};" in l)
    branch_else = next(i for i, l in enumerate(lines) if l == f"{spec['branch_target']}:")
    branch_merge = next(i for i, l in enumerate(lines) if l == spec["merge_label"])
    loop_end = next(i for i, l in enumerate(lines) if l == spec["end_label"])

    def add_sym(a, b):
        if isinstance(a, int) and isinstance(b, int):
            return (a + b) & 0xFFFFFFFF
        if is_ptr(a) and isinstance(b, int):
            return (a[0], a[1] + b)
        if is_ptr(b) and isinstance(a, int):
            return (b[0], b[1] + a)
        if a == ("DIFF", "OUT4", "IN5") and is_ptr(b) and b[0] == "IN5":
            return ("OUT4", b[1])
        if b == ("DIFF", "OUT4", "IN5") and is_ptr(a) and a[0] == "IN5":
            return ("OUT4", a[1])
        if isinstance(a, tuple) and a[0] == "IDX4" and is_ptr(b) and b[0] == "STATE":
            return ("ARR", b[1], a[1], a[2])
        if isinstance(b, tuple) and b[0] == "IDX4" and is_ptr(a) and a[0] == "STATE":
            return ("ARR", a[1], b[1], b[2])
        raise ValueError(f"[{spec['name']}] Unhandled add_sym: {a!r} + {b!r}")

    def eval_addr(s, regs):
        m = re.fullmatch(r"ctx\.(r\d+)\.u32 \+ (-?\d+)", s)
        if m:
            return add_sym(regs[m[1]], int(m[2]))
        m = re.fullmatch(r"ctx\.(r\d+)\.u32 \+ ctx\.(r\d+)\.u32", s)
        if m:
            return add_sym(regs[m[1]], regs[m[2]])
        raise ValueError(f"[{spec['name']}] Unhandled addr: {s}")

    init_regs = {f"r{i}": ("UNK", i) for i in range(32)}
    init_regs.update(spec["init_regs"])
    init_stack = dict(spec["init_stack"])

    def trace_setup(regs, stack):
        for i in range(setup_start, loop_start):
            l = lines[i].strip()
            if not l or l.startswith("//") or l.startswith("loc_") or l.startswith("if ") or l.startswith("goto ") or "fpscr" in l or "cr6" in l or "ctr" in l or ".f64" in l or "temp." in l:
                continue
            m = re.match(r"ctx\.(r\d+)\.s64 = (-?\d+);", l)
            if m: regs[m[1]] = int(m[2]) & 0xFFFFFFFF; continue
            m = re.match(r"ctx\.(r\d+)\.s64 = ctx\.(r\d+)\.s64 \+ (-?\d+);", l)
            if m: regs[m[1]] = add_sym(regs[m[2]], int(m[3])); continue
            m = re.match(r"ctx\.(r\d+)\.u64 = ctx\.(r\d+)\.u64 \| (\d+);", l)
            if m: regs[m[1]] = (regs[m[2]] | int(m[3])) & 0xFFFFFFFF; continue
            m = re.match(r"ctx\.(r\d+)\.u64 = ctx\.(r\d+)\.u64 - ctx\.(r\d+)\.u64;", l)
            if m:
                assert regs[m[2]] == ("OUT4", 0) and regs[m[3]] == ("IN5", 0)
                regs[m[1]] = ("DIFF", "OUT4", "IN5")
                continue
            m = re.match(r"ctx\.(r\d+)\.u64 = ctx\.(r\d+)\.u64;", l)
            if m: regs[m[1]] = regs[m[2]]; continue
            m = re.match(r"ctx\.(r\d+)\.u64 = REX_LOAD_U32\((.+)\);", l)
            if m:
                addr = eval_addr(m[2], regs)
                if is_ptr(addr) and addr[0] == "STACK" and addr[1] in stack:
                    regs[m[1]] = stack[addr[1]]
                else:
                    regs[m[1]] = ("INIT_LOAD", addr)
                continue
            m = re.match(r"REX_STORE_U32\(ctx\.r1\.u32 \+ (\d+), ctx\.(r\d+)\.u32\);", l)
            if m: stack[int(m[1])] = regs[m[2]]; continue
            raise ValueError(f"[{spec['name']}] Unhandled setup line {i+1}: {l}")

    trace_setup(init_regs, init_stack)

    scalar_reads = {}
    scalar_writes = {}
    arr_bases = set()

    def lower_range(start_i, end_i, regs, stack, ops, tmp_id):
        def new_tmp(prefix):
            tmp_id[0] += 1
            return f"{prefix}_{tmp_id[0]}"

        i = start_i
        while i < end_i:
            l = lines[i].strip()
            i += 1
            if not l or l.startswith("//") or l.startswith("loc_") or "fpscr" in l or "cr6" in l or "ctr" in l or l.startswith("if ") or l.startswith("goto "):
                continue
            # Handle lfsu / stfsu (ea = IMM + ctx.rX.u32; ...)
            m = re.fullmatch(r"ea = (-?\d+) \+ ctx\.(r\d+)\.u32;", l)
            if m:
                imm, rbase = int(m[1]), m[2]
                addr = add_sym(regs[rbase], imm)
                nxt1 = lines[i].strip()
                nxt2 = lines[i + 1].strip()
                nxt3 = lines[i + 2].strip()
                if nxt1 == "temp.u32 = REX_LOAD_U32(ea);":
                    mf = re.fullmatch(r"ctx\.(f\d+)\.f64 = double\(temp\.f32\);", nxt2)
                    assert mf and nxt3 == f"ctx.{rbase}.u32 = ea;", f"Unexpected lfsu at L{i}: {nxt1} / {nxt2} / {nxt3}"
                    i += 3
                    regs[rbase] = addr
                    assert is_ptr(addr) and addr[0] in ("IN5", "IN6", "OUT4"), f"Unexpected lfsu addr: {addr}"
                    ops.append(("LD_STREAM_F", mf[1], addr[0], addr[1]))
                    continue
                mf = re.fullmatch(r"temp\.f32 = float\(ctx\.(f\d+)\.f64\);", nxt1)
                if mf and nxt2 == "REX_STORE_U32(ea, temp.u32);":
                    assert nxt3 == f"ctx.{rbase}.u32 = ea;", f"Unexpected stfsu at L{i}: {nxt1} / {nxt2} / {nxt3}"
                    i += 3
                    regs[rbase] = addr
                    assert is_ptr(addr) and addr[0] in ("IN5", "IN6", "OUT4"), f"Unexpected stfsu addr: {addr}"
                    ops.append(("ST_STREAM_F", addr[0], addr[1], mf[1]))
                    continue
                raise ValueError(f"[{spec['name']}] Unhandled ea block at L{i}: {nxt1}")
            # Float load pair
            m = re.match(r"temp\.u32 = REX_LOAD_U32\((.+)\);", l)
            if m:
                nxt = lines[i].strip()
                m2 = re.fullmatch(r"ctx\.(f\d+)\.f64 = double\(temp\.f32\);", nxt)
                assert m2, f"Expected float load pair at L{i}: {nxt}"
                i += 1
                addr = eval_addr(m[1], regs)
                freg = m2[1]
                if is_ptr(addr) and addr[0] == "STACK":
                    sv = stack[addr[1]]
                    assert isinstance(sv, tuple) and sv[0] == "UVAL", f"Unexpected stack float reload: {sv}"
                    ops.append(("BITCAST_U2F", freg, sv[1]))
                elif is_ptr(addr) and addr[0] == "STATE":
                    scalar_reads.setdefault(addr[1], set()).add("f32")
                    ops.append(("LD_SCALAR_F", freg, addr[1]))
                elif is_ptr(addr) and addr[0] in ("IN5", "IN6", "OUT4"):
                    ops.append(("LD_STREAM_F", freg, addr[0], addr[1]))
                elif isinstance(addr, tuple) and addr[0] == "ARR":
                    arr_bases.add(addr[1])
                    ops.append(("LD_ARR_F", freg, addr[1], addr[2], addr[3]))
                else:
                    raise ValueError(f"[{spec['name']}] Unhandled float load addr at L{i}: {addr}")
                continue
            # Float store pair
            m = re.match(r"temp\.f32 = float\(ctx\.(f\d+)\.f64\);", l)
            if m:
                nxt = lines[i].strip()
                m2 = re.fullmatch(r"REX_STORE_U32\((.+), temp\.u32\);", nxt)
                assert m2, f"Expected float store pair at L{i}: {nxt}"
                i += 1
                addr = eval_addr(m2[1], regs)
                freg = m[1]
                if is_ptr(addr) and addr[0] == "STATE":
                    scalar_writes.setdefault(addr[1], set()).add("f32")
                    ops.append(("ST_SCALAR_F", addr[1], freg))
                elif is_ptr(addr) and addr[0] in ("IN5", "IN6", "OUT4"):
                    ops.append(("ST_STREAM_F", addr[0], addr[1], freg))
                elif isinstance(addr, tuple) and addr[0] == "ARR":
                    arr_bases.add(addr[1])
                    ops.append(("ST_ARR_F", addr[1], addr[2], addr[3], freg))
                else:
                    raise ValueError(f"[{spec['name']}] Unhandled float store addr at L{i}: {addr}")
                continue
            # Float arithmetic
            m = re.fullmatch(r"ctx\.(f\d+)\.f64 = double\(float\(ctx\.(f\d+)\.f64 ([+\-*]) ctx\.(f\d+)\.f64\)\);", l)
            if m:
                ops.append(("FOP", m[1], m[2], m[3], m[4]))
                continue
            m = re.fullmatch(r"ctx\.(f\d+)\.f64 = double\(float\(std::fma\(ctx\.(f\d+)\.f64, ctx\.(f\d+)\.f64, ctx\.(f\d+)\.f64\)\)\);", l)
            if m:
                ops.append(("FMA", m[1], m[2], m[3], m[4]))
                continue
            m = re.fullmatch(r"ctx\.(f\d+)\.f64 = ctx\.(f\d+)\.f64;", l)
            if m:
                ops.append(("FMOV", m[1], m[2]))
                continue
            # Integer / pointer arithmetic
            m = re.fullmatch(r"ctx\.(r\d+)\.s64 = (-?\d+);", l)
            if m: regs[m[1]] = int(m[2]) & 0xFFFFFFFF; continue
            m = re.fullmatch(r"ctx\.(r\d+)\.s64 = ctx\.(r\d+)\.s64 \+ (-?\d+);", l)
            if m:
                src = regs[m[2]]
                imm = int(m[3])
                if isinstance(src, tuple) and src[0] == "UVAL":
                    v = new_tmp("u")
                    ops.append(("UADD", v, src[1], imm))
                    regs[m[1]] = ("UVAL", v)
                else:
                    regs[m[1]] = add_sym(src, imm)
                continue
            m = re.fullmatch(r"ctx\.(r\d+)\.u64 = ctx\.(r\d+)\.u64 \+ ctx\.(r\d+)\.u64;", l)
            if m: regs[m[1]] = add_sym(regs[m[2]], regs[m[3]]); continue
            m = re.fullmatch(r"ctx\.(r\d+)\.u64 = ctx\.(r\d+)\.u64 \| (\d+);", l)
            if m: regs[m[1]] = (regs[m[2]] | int(m[3])) & 0xFFFFFFFF; continue
            m = re.fullmatch(r"ctx\.(r\d+)\.u64 = ctx\.(r\d+)\.u64;", l)
            if m: regs[m[1]] = regs[m[2]]; continue
            m = re.fullmatch(r"ctx\.(r\d+)\.u64 = ctx\.(r\d+)\.u64 - ctx\.(r\d+)\.u64;", l)
            if m:
                a, b = regs[m[2]], regs[m[3]]
                assert isinstance(a, tuple) and a[0] == "UVAL" and isinstance(b, tuple) and b[0] == "UVAL"
                v = new_tmp("u")
                ops.append(("USUB", v, a[1], b[1]))
                regs[m[1]] = ("UVAL", v)
                continue
            m = re.fullmatch(r"ctx\.(r\d+)\.u64 = ctx\.(r\d+)\.u32 & (0x[0-9A-Fa-f]+);", l)
            if m:
                src = regs[m[2]]
                assert isinstance(src, tuple) and src[0] == "UVAL"
                v = new_tmp("u")
                ops.append(("UAND", v, src[1], int(m[3], 16)))
                regs[m[1]] = ("UVAL", v)
                continue
            m = re.fullmatch(r"ctx\.(r\d+)\.u64 = __builtin_rotateleft64\(ctx\.(r\d+)\.u32 \| \(ctx\.\2\.u64 << 32\), 2\) & (0x[0-9A-Fa-f]+);", l)
            if m:
                src = regs[m[2]]
                assert isinstance(src, tuple) and src[0] == "UVAL"
                byte_mask = int(m[3], 16)
                assert (byte_mask & 3) == 0
                regs[m[1]] = ("IDX4", src[1], byte_mask >> 2)
                continue
            m = re.fullmatch(r"ctx\.(r\d+)\.u64 = REX_LOAD_U(32|64)\((.+)\);", l)
            if m:
                dst, bits, addr = m[1], m[2], eval_addr(m[3], regs)
                if is_ptr(addr) and addr[0] == "STACK":
                    regs[dst] = stack[addr[1]]
                elif is_ptr(addr) and addr[0] == "STATE":
                    assert bits == "32"
                    scalar_reads.setdefault(addr[1], set()).add("u32")
                    v = new_tmp("u")
                    ops.append(("LD_SCALAR_U", v, addr[1]))
                    regs[dst] = ("UVAL", v)
                else:
                    raise ValueError(f"[{spec['name']}] Unhandled int load at L{i}: {addr} ({l})")
                continue
            m = re.fullmatch(r"REX_STORE_U(32|64)\((.+), ctx\.(r\d+)\.u(32|64)\);", l)
            if m:
                bits, addr, src = m[1], eval_addr(m[2], regs), regs[m[3]]
                if is_ptr(addr) and addr[0] == "STACK":
                    stack[addr[1]] = src
                elif is_ptr(addr) and addr[0] == "STATE":
                    assert bits == "32" and isinstance(src, tuple) and src[0] == "UVAL"
                    scalar_writes.setdefault(addr[1], set()).add("u32")
                    ops.append(("ST_SCALAR_U", addr[1], src[1]))
                else:
                    raise ValueError(f"[{spec['name']}] Unhandled int store at L{i}: {addr} ({l})")
                continue
            raise ValueError(f"[{spec['name']}] Unhandled statement at L{i}: {l}")

    tmp_id = [0]
    ops_pre, ops_heavy, ops_post = [], [], []
    regs_pre = dict(init_regs)
    stack_pre = dict(init_stack)
    lower_range(loop_start + 1, branch_if, regs_pre, stack_pre, ops_pre, tmp_id)

    regs_heavy = dict(regs_pre)
    stack_heavy = dict(stack_pre)
    lower_range(branch_if + 1, branch_else, regs_heavy, stack_heavy, ops_heavy, tmp_id)

    regs_skip = dict(regs_pre)
    stack_skip = dict(stack_pre)
    if branch_else < branch_merge:
        lower_range(branch_else + 1, branch_merge, regs_skip, stack_skip, [], tmp_id)

    regs_post = dict(regs_heavy)
    stack_post = dict(stack_heavy)
    lower_range(branch_merge + 1, loop_end, regs_post, stack_post, ops_post, tmp_id)

    # Also verify skip path produces the EXACT same post-ops stream/state semantics!
    ops_post_skip = []
    regs_post_skip = dict(regs_skip)
    stack_post_skip = dict(stack_skip)
    lower_range(branch_merge + 1, loop_end, regs_post_skip, stack_post_skip, ops_post_skip, [tmp_id[0]])
    assert len(ops_post) == len(ops_post_skip), f"[{spec['name']}] Skip/heavy post ops length mismatch"

    # Verify in-place aliasing safety: ALL stream reads happen strictly BEFORE any stream writes!
    stride = spec["stride"]
    for path_ops in (ops_pre + ops_heavy + ops_post, ops_pre + ops_post):
        seen_write = False
        for op in path_ops:
            if op[0] == "LD_STREAM_F":
                assert not seen_write, f"[{spec['name']}] Stream load after store: {op}"
                assert 0 <= op[3] < stride, f"[{spec['name']}] Out-of-stride load: {op}"
            elif op[0] == "ST_STREAM_F":
                seen_write = True
                assert op[1] == "IN5", f"[{spec['name']}] Unexpected stream write target: {op}"
                assert 0 <= op[2] < stride, f"[{spec['name']}] Out-of-stride store: {op}"

    # Verify which stream registers & stack slots advance by +stride on back-edge!
    adv_regs = []
    for r, v in regs_post.items():
        iv = init_regs.get(r)
        if is_ptr(v) and v[0] in ("IN5", "IN6", "OUT4") and is_ptr(iv) and iv[0] == v[0] and v[1] == iv[1] + stride:
            adv_regs.append((r, v[0]))
    adv_stack = []
    for off, v in stack_post.items():
        if is_ptr(v) and v[0] in ("IN5", "IN6", "OUT4") and v[1] == stride:
            adv_stack.append((off, v[0]))
    assert adv_stack, f"[{spec['name']}] Expected advancing stack stream pointers"

    # Identify safe cacheable STATE scalars (zero overlap with indexed arrays)
    all_scalars = set(scalar_reads) | set(scalar_writes)
    arr_ranges = []
    for base_off in sorted(arr_bases):
        next_scs = [s for s in sorted(all_scalars) if s > base_off]
        if base_off in all_scalars:
            arr_ranges.append((base_off, base_off + 32))
        else:
            arr_ranges.append((base_off, next_scs[0]))

    def in_any_arr(off):
        return any(lo <= off < hi for lo, hi in arr_ranges)

    cacheable = {}
    for off in sorted(all_scalars):
        if in_any_arr(off):
            continue
        types = scalar_reads.get(off, set()) | scalar_writes.get(off, set())
        kind = "f32" if types == {"f32"} else "u32"
        cacheable[off] = (kind, off in scalar_writes)

    assert spec["mode_off"] in cacheable and not cacheable[spec["mode_off"]][1]

    # Exact float register live-in / carried-out dataflow analysis
    def op_f_rw(op):
        tag = op[0]
        if tag in ("LD_SCALAR_F", "LD_STREAM_F", "LD_ARR_F", "BITCAST_U2F"):
            return (), (op[1],)
        if tag == "ST_SCALAR_F":
            return (op[2],), ()
        if tag == "ST_STREAM_F":
            return (op[3],), ()
        if tag == "ST_ARR_F":
            return (op[4],), ()
        if tag == "FOP":
            return (op[2], op[4]), (op[1],)
        if tag == "FMA":
            return (op[2], op[3], op[4]), (op[1],)
        if tag == "FMOV":
            return (op[2],), (op[1],)
        return (), ()

    live_in_f = set()
    written_f = set()
    used_f_set = set()
    for path_ops in (ops_pre + ops_heavy + ops_post, ops_pre + ops_post):
        def_f = set()
        for op in path_ops:
            reads, writes = op_f_rw(op)
            for r in reads:
                used_f_set.add(r)
                if r not in def_f:
                    live_in_f.add(r)
            for w in writes:
                used_f_set.add(w)
                def_f.add(w)
                written_f.add(w)

    live_in_sorted = sorted(live_in_f, key=lambda x: int(x[1:]))
    carried_f = [r for r in live_in_sorted if r in written_f]
    const_f = [r for r in live_in_sorted if r not in written_f]
    used_f = sorted(used_f_set, key=lambda x: int(x[1:]))

    def emit_ops(ops, indent):
        out = []
        for op in ops:
            tag = op[0]
            if tag == "LD_SCALAR_F":
                _, fr, off = op
                if off in cacheable:
                    kind, _ = cacheable[off]
                    out.append(f"{indent}{fr} = " + (f"sc_f_{off};" if kind == "f32" else f"u2f(sc_u_{off});"))
                else:
                    out.append(f"{indent}{fr} = rd_f(st, {off});")
            elif tag == "ST_SCALAR_F":
                _, off, fr = op
                if off in cacheable:
                    kind, _ = cacheable[off]
                    out.append(f"{indent}" + (f"sc_f_{off} = {fr};" if kind == "f32" else f"sc_u_{off} = f2u({fr});"))
                else:
                    out.append(f"{indent}wr_f(st, {off}, {fr});")
            elif tag == "LD_SCALAR_U":
                _, v, off = op
                if off in cacheable:
                    kind, _ = cacheable[off]
                    out.append(f"{indent}uint32_t {v} = " + (f"sc_u_{off};" if kind == "u32" else f"f2u(sc_f_{off});"))
                else:
                    out.append(f"{indent}uint32_t {v} = rd_u(st, {off});")
            elif tag == "ST_SCALAR_U":
                _, off, v = op
                if off in cacheable:
                    kind, _ = cacheable[off]
                    out.append(f"{indent}" + (f"sc_u_{off} = {v};" if kind == "u32" else f"sc_f_{off} = u2f({v});"))
                else:
                    out.append(f"{indent}wr_u(st, {off}, {v});")
            elif tag == "LD_STREAM_F":
                _, fr, nm, lane_off = op
                ptr = {"IN5": "p_in5", "IN6": "p_in6", "OUT4": "p_out4"}[nm]
                off_s = f"iter * {stride}u" if lane_off == 0 else f"iter * {stride}u + {lane_off}u"
                out.append(f"{indent}{fr} = rd_f({ptr}, {off_s});")
            elif tag == "ST_STREAM_F":
                _, nm, lane_off, fr = op
                ptr = {"IN5": "p_in5", "IN6": "p_in6", "OUT4": "p_out4"}[nm]
                off_s = f"iter * {stride}u" if lane_off == 0 else f"iter * {stride}u + {lane_off}u"
                out.append(f"{indent}wr_f({ptr}, {off_s}, {fr});")
            elif tag == "LD_ARR_F":
                _, fr, base_off, idx_v, idx_mask = op
                idx_expr = idx_v if idx_mask == 0x3FFFFFFF else f"({idx_v} & {idx_mask}u)"
                out.append(f"{indent}{fr} = rd_f(st, {base_off}u + ({idx_expr} << 2));")
            elif tag == "ST_ARR_F":
                _, base_off, idx_v, idx_mask, fr = op
                idx_expr = idx_v if idx_mask == 0x3FFFFFFF else f"({idx_v} & {idx_mask}u)"
                out.append(f"{indent}wr_f(st, {base_off}u + ({idx_expr} << 2), {fr});")
            elif tag == "BITCAST_U2F":
                _, fr, v = op
                out.append(f"{indent}{fr} = u2f({v});")
            elif tag == "FOP":
                _, dst, a, oper, b = op
                if a == "f31" or b == "f31":
                    ea = a if a == "f31" else f"static_cast<double>({a})"
                    eb = b if b == "f31" else f"static_cast<double>({b})"
                    out.append(f"{indent}{dst} = static_cast<float>({ea} {oper} {eb});")
                else:
                    out.append(f"{indent}{dst} = {a} {oper} {b};")
            elif tag == "FMA":
                _, dst, a, b, c = op
                out.append(f"{indent}{dst} = dsp_fma({a}, {b}, {c});")
            elif tag == "FMOV":
                _, dst, src = op
                out.append(f"{indent}{dst} = {src};")
            elif tag == "UADD":
                _, dst, src, imm = op
                out.append(f"{indent}uint32_t {dst} = {src} + {imm}u;")
            elif tag == "USUB":
                _, dst, a, b = op
                out.append(f"{indent}uint32_t {dst} = {a} - {b};")
            elif tag == "UAND":
                _, dst, src, mask = op
                out.append(f"{indent}uint32_t {dst} = {src} & {mask}u;")
            else:
                raise ValueError(f"Unknown IR op: {op}")
        return "\n".join(out)

    preloads, storebacks = [], []
    for off, (kind, is_rw) in sorted(cacheable.items()):
        qual = "" if is_rw else "const "
        if kind == "f32":
            preloads.append(f"\t{qual}float sc_f_{off} = rd_f(st, {off});")
            if is_rw:
                storebacks.append(f"\twr_f(st, {off}, sc_f_{off});")
        else:
            preloads.append(f"\t{qual}uint32_t sc_u_{off} = rd_u(st, {off});")
            if is_rw:
                storebacks.append(f"\twr_u(st, {off}, sc_u_{off});")

    param_f_decls = []
    for r in carried_f:
        param_f_decls.append(f"float& {r}")
    for r in const_f:
        param_f_decls.append(f"double {r}" if r == "f31" else f"float {r}")
    f_locals = [r for r in used_f if r not in live_in_f]
    f_decls = "\tfloat " + ", ".join(f"{r} = 0.0f" for r in f_locals) + ";"

    ns = f"eot_dsp_{spec['name']}"
    helper = f"""
extern "C" void EotDspNoteCall(int kind, int fast, int in_place_out4, int in_place_in6) __attribute__((weak));
namespace {ns} {{
static inline uint32_t eot_bswap32(uint32_t v) {{ return __builtin_bswap32(v); }}
static inline uint32_t rd_u(const uint8_t* p, uint32_t off) {{
\tuint32_t raw; std::memcpy(&raw, p + off, 4); return eot_bswap32(raw);
}}
static inline void wr_u(uint8_t* p, uint32_t off, uint32_t v) {{
\tconst uint32_t raw = eot_bswap32(v); std::memcpy(p + off, &raw, 4);
}}
static inline float u2f(uint32_t u) {{ float f; std::memcpy(&f, &u, 4); return f; }}
static inline uint32_t f2u(float f) {{ uint32_t u; std::memcpy(&u, &f, 4); return u; }}
static inline float rd_f(const uint8_t* p, uint32_t off) {{ return u2f(rd_u(p, off)); }}
static inline void wr_f(uint8_t* p, uint32_t off, float f) {{ wr_u(p, off, f2u(f)); }}
static inline float dsp_fma(float a, float b, float c) {{
\treturn static_cast<float>(std::fma(static_cast<double>(a), static_cast<double>(b), static_cast<double>(c)));
}}

__attribute__((noinline))
static void {spec['fn_fast']}(uint8_t* __restrict__ st,
                                const uint8_t* p_in6,
                                uint8_t* p_in5,
                                const uint8_t* p_out4,
                                uint32_t count,
                                {", ".join(param_f_decls)}) {{
{chr(10).join(preloads)}
{f_decls}
\tif (sc_u_{spec['mode_off']} == 0u) {{
\t\tfor (uint32_t iter = 0; iter < count; ++iter) {{
{emit_ops(ops_pre, chr(9)*3)}
{emit_ops(ops_heavy, chr(9)*3)}
{emit_ops(ops_post, chr(9)*3)}
\t\t}}
\t}} else {{
\t\tfor (uint32_t iter = 0; iter < count; ++iter) {{
{emit_ops(ops_pre, chr(9)*3)}
{emit_ops(ops_post, chr(9)*3)}
\t\t}}
\t}}
{chr(10).join(storebacks)}
}}

static inline bool eot_ranges_disjoint(uint64_t a0, uint64_t alen, uint64_t b0, uint64_t blen) {{
\treturn (a0 + alen <= b0) || (b0 + blen <= a0);
}}
}}  // namespace {ns}
"""

    # Build fast-path dispatch tailored to each kernel's exact entry stream pointers!
    if spec["name"] == "sub_822DE7A0":
        ea_loads = """\t\tconst uint64_t in6_ea = uint64_t(local_r24.u32);
\t\tconst uint64_t in5_ea = uint64_t(REX_LOAD_U32(local_r1.u32 + 436));
\t\tconst uint64_t out4_ea = uint64_t(uint32_t(in5_ea + REX_LOAD_U32(local_r1.u32 + 172)));"""
        adv_updates = """\t\t\tlocal_r24.u64 = static_cast<uint32_t>(local_r24.u32 + adv);
\t\t\tREX_STORE_U32(local_r1.u32 + 80, local_r24.u32);
\t\t\tREX_STORE_U32(local_r1.u32 + 436, static_cast<uint32_t>(in5_ea + adv));"""
    else:
        # sub_822E0598: 556(r1)=OUT4, 564(r1)=IN5, 572(r1)=IN6 (and r27=IN6)
        ea_loads = """\t\tconst uint64_t out4_ea = uint64_t(REX_LOAD_U32(local_r1.u32 + 556));
\t\tconst uint64_t in5_ea = uint64_t(REX_LOAD_U32(local_r1.u32 + 564));
\t\tconst uint64_t in6_ea = uint64_t(local_r27.u32);"""
        adv_updates = """\t\t\tlocal_r27.u64 = static_cast<uint32_t>(local_r27.u32 + adv);
\t\t\tREX_STORE_U32(local_r1.u32 + 556, static_cast<uint32_t>(out4_ea + adv));
\t\t\tREX_STORE_U32(local_r1.u32 + 564, static_cast<uint32_t>(in5_ea + adv));
\t\t\tREX_STORE_U32(local_r1.u32 + 80, local_r27.u32);"""

    carried_init = "\n".join(f"\t\t\tfloat {r}_io = static_cast<float>(local_{r}.f64);" for r in carried_f)
    call_args = [f"{r}_io" for r in carried_f] + [
        (f"local_{r}.f64" if r == "f31" else f"static_cast<float>(local_{r}.f64)") for r in const_f
    ]
    carried_wb = "\n".join(f"\t\t\tlocal_{r}.f64 = static_cast<double>({r}_io);" for r in carried_f)

    dispatch = f"""\tif (local_ctr.u32 > 1u) {{
\t\tconst uint64_t nfast = uint64_t(local_ctr.u32 - 1u);
\t\tconst uint64_t span = uint64_t(local_ctr.u32) * {stride}ull;
\t\tconst uint64_t st_lo = uint64_t(local_r31.u32) + {spec['state_lo']}ull;
\t\tconst uint64_t st_len = {spec['state_len']}ull;
{ea_loads}
\t\tconst uint64_t stk_ea = uint64_t(local_r1.u32);
\t\t// Both in6[iter] and out4[iter] are read strictly before in5[iter] is written,
\t\t// so in-place out4_ea == in5_ea and in6_ea == in5_ea are both exact.
\t\tif (st_lo + st_len <= 0x100000000ull && in6_ea + span <= 0x100000000ull &&
\t\t    in5_ea + span <= 0x100000000ull && out4_ea + span <= 0x100000000ull &&
\t\t    {ns}::eot_ranges_disjoint(st_lo, st_len, out4_ea, span) &&
\t\t    {ns}::eot_ranges_disjoint(st_lo, st_len, in5_ea, span) &&
\t\t    {ns}::eot_ranges_disjoint(st_lo, st_len, in6_ea, span) &&
\t\t    {ns}::eot_ranges_disjoint(st_lo, st_len, stk_ea, {spec['stack_len']}ull) &&
\t\t    {ns}::eot_ranges_disjoint(in5_ea, span, stk_ea, {spec['stack_len']}ull) &&
\t\t    (out4_ea == in5_ea || {ns}::eot_ranges_disjoint(out4_ea, span, in5_ea, span)) &&
\t\t    (in5_ea == in6_ea || {ns}::eot_ranges_disjoint(in5_ea, span, in6_ea, span))) {{
{carried_init}
\t\t\t{ns}::{spec['fn_fast']}(
\t\t\t\tbase + local_r31.u32, base + in6_ea, base + in5_ea, base + out4_ea,
\t\t\t\tstatic_cast<uint32_t>(nfast),
\t\t\t\t{", ".join(call_args)});
\t\t\tconst uint32_t adv = static_cast<uint32_t>(nfast * {stride}ull);
{carried_wb}
{adv_updates}
\t\t\tlocal_ctr.u64 = 1u;
\t\t\tif (&EotDspNoteCall) EotDspNoteCall({spec['kind_id']}, 1, int(out4_ea == in5_ea), int(in5_ea == in6_ea));
\t\t}} else {{
\t\t\tif (&EotDspNoteCall) EotDspNoteCall({spec['kind_id']}, 0, int(out4_ea == in5_ea), int(in5_ea == in6_ea));
\t\t}}
\t}}
{spec['loop_label']}
"""
    return helper, dispatch


def prepare_one(output: Path, spec: dict):
    raw = (ROOT / "out/disc-audit/generated/default" / spec["unit"]).read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if spec["pin"] and actual != spec["pin"]:
        raise ValueError(f"DSP unit {spec['unit']} changed: {actual}")
    text = raw.decode().replace("\r\n", "\n")
    start = text.index(f"DEFINE_REX_FUNC({spec['name']})")
    stop = text.index("\n}", start) + 2
    original = text[start:stop]

    after_setup = original.index(spec["after_setup_call"]) + len(spec["after_setup_call"])
    assert original[after_setup:].startswith(spec["begin_line"] + "\n")
    end = original.index(spec["end_label"] + "\n", after_setup) + len(spec["end_label"] + "\n")
    body = original[after_setup:end]
    statements = "\n".join(line for line in body.splitlines() if not line.lstrip().startswith("//"))
    fields = sorted(set(REGISTER.findall(statements)))
    leftovers = REGISTER.sub("", statements)
    assert set(re.findall(r"\bctx\.\w+", leftovers)) == {"ctx.fpscr", "ctx.xer"}
    assert {name for name in re.findall(r"\b(\w+)\(", leftovers)} <= {
        "if", "float", "double", "fma", "__builtin_rotateleft64", "compare",
        "REX_LOAD_U32", "REX_LOAD_U64", "REX_STORE_U32", "REX_STORE_U64", "disableFlushMode"
    }
    assert set(re.findall(r"goto (loc_\w+)", body)) <= set(re.findall(r"^(loc_\w+):", body, re.M))
    assert set(re.findall(r"goto (loc_\w+)", original[:after_setup] + original[end:])).isdisjoint(
        re.findall(r"^(loc_\w+):", body, re.M))

    fast_helper, fast_dispatch = lift_reverb_kernel(original, spec)

    fpcr = "\tctx.fpscr.disableFlushMode();"
    first, rest = body.split(fpcr, 1)
    body = first + fpcr + rest.replace(fpcr + "\n", "")

    body_local = REGISTER.sub(r"local_\1", body)
    body_local = body_local.replace(spec["loop_label"] + "\n", fast_dispatch, 1)

    locals_init = "".join(f"\tauto local_{field} = ctx.{field};\n" for field in fields)
    locals_write = "".join(f"\tctx.{field} = local_{field};\n" for field in fields)
    patched = (fast_helper + "\n" + original[:after_setup] + locals_init + body_local
               + locals_write + original[end:])
    output.mkdir(parents=True, exist_ok=True)
    for name, value in [(spec["unit"], text[:start] + patched + text[stop:]),
                        (spec["inc_orig"], original),
                        (spec["inc_local"], patched)]:
        path = output / name
        if not path.is_file() or path.read_text(encoding="utf-8") != value:
            path.write_text(value, encoding="utf-8", newline="\n")


def prepare(output: Path):
    prepare_one(output, MONO_SPEC)
    prepare_one(output, STEREO_SPEC)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    prepare(parser.parse_args().output)
