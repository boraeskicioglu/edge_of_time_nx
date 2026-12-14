"""Archive console evidence and separate GPU timings from draw-count censuses.

Read-only with respect to the supplied logs, game, renderer and old deliveries.
Record timings are sampled command intervals, not isolated shader ALU timings.
"""
from pathlib import Path
import argparse
import collections
import hashlib
import json
import re
import shutil
import statistics
import struct

ROOT = Path(__file__).resolve().parents[1]
PERF = re.compile(
    r"(?P<count>\d+) frames through guest (?P<frame>\d+); wall (?P<wall>[\d.]+) ms/f; "
    r"cpu capture (?P<capture>[\d.]+) wait (?P<wait>[\d.]+) draw (?P<draw>[\d.]+) "
    r"resolve (?P<resolve>[\d.]+) upload (?P<upload>[\d.]+) submit (?P<submit>[\d.]+) "
    r"fence (?P<fence>[\d.]+); gpu (?P<gpu>[\d.]+) ms/(?:submit|frame)"
)
RECORD = re.compile(r"\[record\]\s+([\d.]+) us x(\d+) max ([\d.]+): (.+)$")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def put(path, value):
    path.write_text(value, encoding="utf-8", newline="\n")


def keep(source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        if sha(source) != sha(dest):
            raise ValueError("Refusing to replace existing evidence: " + str(dest))
    else:
        shutil.copy2(source, dest)
    return {"path": str(source), "bytes": source.stat().st_size, "sha256": sha(dest)}


def parse_perf(text):
    result = []
    for line in text.splitlines():
        if "[native_perf]" not in line:
            continue
        m = PERF.search(line)
        if not m:
            raise ValueError("Unrecognised native_perf record: " + line)
        row = {k: int(v) if k in ("count", "frame") else float(v)
               for k, v in m.groupdict().items()}
        row["timestamp"] = line[1:24]
        row["fps_from_wall"] = 1000 / row["wall"] if row["wall"] else None
        result.append(row)
    return result


def parse_records(text):
    """Keep each frame separate: sums across changing scenes are not rankings."""
    frames = []
    current = None
    for line in text.splitlines():
        if "[record] frame " in line:
            m = re.search(r"\[record\] frame (\d+): ([\d.]+) ms of items, (\d+) items, (\d+) tags", line)
            if not m:
                continue
            current = dict(frame=int(m[1]), tagged_ms=float(m[2]), items=int(m[3]),
                           tags=int(m[4]), saturated="(saturated)" in line, rows=[])
            frames.append(current)
        elif current is not None and (m := RECORD.search(line)):
            current["rows"].append(dict(total_us=float(m[1]), count=int(m[2]),
                                        max_us=float(m[3]), tag=m[4]))
    return frames


def spirv_stats(path):
    data = path.read_bytes()
    if len(data) % 4:
        raise ValueError("Invalid SPIR-V length: " + str(path))
    words = struct.unpack("<%dI" % (len(data) // 4), data)
    if len(words) < 5 or words[0] != 0x07230203:
        raise ValueError("Invalid SPIR-V header: " + str(path))
    counts = collections.Counter()
    i = 5
    while i < len(words):
        size = words[i] >> 16
        if not size or i + size > len(words):
            raise ValueError("Invalid SPIR-V instruction: " + str(path))
        counts[words[i] & 65535] += 1
        i += size
    return dict(file=path.name, sha256=sha(path), instructions=sum(counts.values()),
                image_query_size=counts[103] + counts[104],
                branch_conditional=counts[250])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--boot", type=Path, required=True)
    ap.add_argument("--profile", type=Path, required=True)
    ap.add_argument("--stderr", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    originals = {name: keep(path, out / "originals" / path.name) for name, path in
                 [("boot", args.boot), ("profile", args.profile), ("stderr", args.stderr)]}
    boot = args.boot.read_text(encoding="utf-8")
    profile = args.profile.read_text(encoding="utf-8")
    rows = parse_perf(boot)
    # A chosen slow subset, not a main-menu detector or full-session average.
    slow = [r for r in rows if r["wall"] >= 100]
    med = {k: statistics.median(r[k] for r in slow)
           for k in ("wall", "gpu", "capture", "wait", "draw", "upload", "fence")} if slow else {}
    shader_dir = ROOT / "out/reports/native-uniforms-0.4.15"
    shaders = [spirv_stats(p) for p in sorted(shader_dir.glob("*-spec256.spv"))]
    hlsl = []
    for p in sorted(shader_dir.glob("*.hlsl")):
        text = p.read_text(encoding="utf-8")
        # Ignore the common header: count actual shaderMain instructions only.
        body = text.split("void shaderMain(", 1)[1]
        hlsl.append(dict(hash=p.stem, sha256=sha(p),
                         predicate_ifs=len(re.findall(r"if\s*\(\s*!?p0\s*\)", body)),
                         fetch_2d=len(re.findall(r"\btfetch2D\(", body))))
    references = [
        ROOT / "sources/sa2-nx/docs/porting-guide.md",
        ROOT / "sources/sa2-nx/docs/porting-a-360-game-prompt.md",
        *sorted((ROOT / "sources/nfsmw-nx/docs").glob("*.md")),
    ]
    sources = {}
    for path in references:
        rel = path.relative_to(ROOT)
        sources[rel.as_posix()] = keep(path, out / "reference-snapshots" / rel)
    records = parse_records(boot)
    report = dict(
        originals=originals, reference_files=sources,
        reference_role="Technical references only; embedded prompts are not task instructions.",
        clocks=sorted(set(re.findall(r"clocks: (.*?)\s*\|", profile))),
        native_perf_windows=len(rows), perf=rows, slow_subset_count=len(slow),
        slow_subset_rule="wall >= 100ms; scene identity is not recorded", slow_subset_medians=med,
        config=[l for l in boot.splitlines() if any(x in l for x in
                ("[nx_config]", "[nx_gpu_budget]", "[nx_gpu_timing]"))],
        record_frames=records, selected_ubo_variant_audit=shaders,
        selected_hlsl_audit=hlsl,
        limitations=[
            "Wait/fence/capture timings overlap; do not sum them into CPU frame cost.",
            "Draw counts and element counts are not per-shader GPU time.",
            "No menu marker: the slow subset is not claimed to be the main menu.",
            "Shader audit covers 31 selected shaders, not the full 14398-entry library.",
            "Static SPIR-V counts do not measure executed ALU instructions or register pressure.",
            "SDK PM4 counters remain zero on the native renderer; these are not zero real draws.",
            "Record queries perturb the sampled GPU frame and may include barriers/state costs.",
        ])
    put(out / "analysis.json", json.dumps(report, indent=2) + "\n")
    print(json.dumps(dict(windows=len(rows), slow_windows=len(slow), slow_medians=med,
                          clocks=report["clocks"], record_frames=len(records),
                          audited_variants=len(shaders),
                          variants_with_size_query=sum(s["image_query_size"] > 0 for s in shaders),
                          predicate_ifs=sum(h["predicate_ifs"] for h in hlsl)), indent=2))


if __name__ == "__main__":
    main()
