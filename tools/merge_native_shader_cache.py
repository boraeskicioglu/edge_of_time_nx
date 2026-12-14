"""Combine SPIR-V cache shards and verify every decoded shader before embedding."""
from pathlib import Path
import argparse, hashlib, json, re, subprocess, tempfile
ROOT = Path(__file__).resolve().parents[1]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def scalar(text, name):
    m = re.search(r"const size_t " + name + r" = (\d+);", text)
    if not m:
        raise ValueError("Missing cache scalar " + name)
    return int(m[1])

def array_body(text, name):
    m = re.search(r"const (?:uint8_t|uint32_t) " + name + r"\[\] = \{(.*?)\};", text, re.S)
    if not m:
        raise ValueError("Missing cache array " + name)
    return m[1]

def array(text, name):
    return [int(m[0], 0) for m in re.finditer(r"0x[0-9a-fA-F]+|[0-9]+", array_body(text,name))]

def load(p, zstd, work):
    text = p.read_text(encoding="utf-8")
    m = re.search(r"ShaderCacheEntry g_shaderCacheEntries\[\] = \{(.*?)\};", text, re.S)
    if not m:
        raise ValueError("Missing cache entries")
    entries = []
    for row in re.findall(r"\{([^{}]+)\}", m[1]):
        values = [int(x.strip(), 0) for x in row.split(",")]
        if len(values) != 23 or any(v < 0 or v > 0xffffffff for v in values[1:]):
            raise ValueError("Wrong EOT cache entry ABI")
        entries.append(values)
    if len(entries) != scalar(text, "g_shaderCacheEntryCount"):
        raise ValueError("Cache entry count mismatch")
    compressed = bytes(int(m[0]) for m in re.finditer(r"[0-9]+", array_body(text,"g_compressedSpirvCache")))
    if len(compressed) != scalar(text, "g_spirvCacheCompressedSize"):
        raise ValueError("Compressed cache size mismatch")
    packed = work / "input.zst"
    packed.write_bytes(compressed)
    result = subprocess.run([str(zstd), "-q", "-d", "-c", str(packed)], capture_output=True, check=True)
    blob = result.stdout
    if len(blob) != scalar(text, "g_spirvCacheDecompressedSize"):
        raise ValueError("Decompressed cache size mismatch")
    layouts = array(text, "g_shaderVertexLayouts")
    return entries, blob, layouts

def merge(inputs, output, zstd, checker, expected, manifest, replacement_hashes=None):
    replacement_hashes = replacement_hashes or set()
    if replacement_hashes and len(inputs) != 2:
        raise ValueError("Replacement merge requires full baseline plus selected cache")
    all_entries, all_blobs, all_layouts = [], bytearray(), []
    hashes = set()
    blob_offsets = {}
    input_blob_bytes = 0
    with tempfile.TemporaryDirectory(prefix="cache-check-", dir=ROOT / "out/native") as temp:
        work = Path(temp)
        baseline_metadata = {}
        baseline_layouts = {}
        replaced = set()
        for input_index, path in enumerate(inputs):
            entries, blob, layouts = load(path, zstd, work)
            input_blob_bytes += len(blob)
            if replacement_hashes and input_index == 1 and {e[0] for e in entries} != replacement_hashes:
                raise ValueError("Replacement cache differs from selected vertex/pixel set")
            for e in entries:
                if replacement_hashes and input_index == 0 and e[0] in replacement_hashes:
                    baseline_metadata[e[0]] = e[:]
                    baseline_layouts[e[0]] = layouts[e[6]:e[6]+e[7]*2]
                    continue
                if replacement_hashes and input_index == 1:
                    old = baseline_metadata[e[0]]
                    ignored = {3,4,5,6,13,14,17,18,21,22}
                    if manifest[e[0]] not in (0,4) or e[5] != (old[5] | 256) or any(e[i] != old[i] for i in range(23) if i not in ignored):
                        raise ValueError("Shader replacement changed ABI/metadata beyond the uniform bit")
                    if baseline_layouts[e[0]] != layouts[e[6]:e[6]+e[7]*2]:
                        raise ValueError("Replacement vertex input layout changed")
                    if any(bool(e[i]) != bool(old[i]) for i in (4,14,18,22)):
                        raise ValueError("Replacement variant coverage changed")
                    replaced.add(e[0])
                if e[0] in hashes:
                    raise ValueError("Duplicate shader hash between cache shards")
                hashes.add(e[0])
                if e[2] or e[12] or e[16] or e[20]:
                    raise ValueError("DXIL bytes in Switch SPIR-V-only cache")
                if not e[4]:
                    raise ValueError("Shader without a primary SPIR-V blob")
                for off, size in [(3,4),(13,14),(17,18),(21,22)]:
                    if e[off] > len(blob) or e[size] > len(blob) - e[off]:
                        raise ValueError("Shader blob exceeds its cache")
                    if e[size]:
                        part = blob[e[off]:e[off]+e[size]]
                        digest = hashlib.sha256(part).digest()
                        prior = blob_offsets.get(digest)
                        if prior is not None:
                            start, n = prior
                            if n != len(part) or all_blobs[start:start+n] != part:
                                raise ValueError("Shader blob hash collision")
                            e[off] = start
                        else:
                            e[off] = len(all_blobs)
                            blob_offsets[digest] = (e[off], len(part))
                            all_blobs.extend(part)
                    else:
                        e[off] = 0
                if e[6] > len(layouts) or e[7] * 2 > len(layouts) - e[6]:
                    raise ValueError("Vertex layout exceeds its cache")
                e[6] = e[6] + len(all_layouts) if e[7] else 0
                all_entries.append(e)
            all_layouts.extend(layouts)
        if replaced != replacement_hashes: raise ValueError("Not all selected shaders were replaced")
        all_entries.sort(key=lambda e: e[0])
        if len(all_entries) != expected:
            raise ValueError(f"Cache has {len(all_entries)} entries, expected {expected}")
        # The manifest identifies fragment (4) versus vertex (0) execution models.
        if set(manifest) != hashes:
            raise ValueError("Shader hash coverage differs from the verified input manifest")
        raw = work / "spirv.bin"
        raw.write_bytes(all_blobs)
        slots = work / "slots.txt"
        rows = []
        for e in all_entries:
            stage = manifest[e[0]]
            for off, size in [(3,4),(13,14),(17,18),(21,22)]:
                if e[size]:
                    rows.append(f"{e[off]} {e[size]} {stage}")
        slots.write_text("\n".join(rows)+"\n", encoding="ascii")
        check = subprocess.run([str(checker), str(raw), str(slots)], capture_output=True, text=True)
        if check.returncode:
            raise ValueError(f"Decoded shader validation failed: {check.returncode} {check.stderr}")
        compressed = subprocess.run([str(zstd), "-q", "-19", "-c", str(raw)], capture_output=True, check=True).stdout
        # Verify the recompressed payload too.
        packed = work / "output.zst"
        packed.write_bytes(compressed)
        decoded = subprocess.run([str(zstd), "-q", "-d", "-c", str(packed)], capture_output=True, check=True).stdout
        if decoded != all_blobs:
            raise ValueError("Merged cache compression round trip differs")
        lines = ['// Generated from the reviewed disc. Private game-derived data.', '#include "shader_cache.h"',
                 'ShaderCacheEntry g_shaderCacheEntries[] = {']
        for e in all_entries:
            lines.append("  {0x%X, %s}," % (e[0], ", ".join(str(v) for v in e[1:])))
        pending = output.with_suffix(".pending")
        with pending.open("w",encoding="utf-8") as file:
            file.write("\n".join(lines)+"\n};\n")
            file.write("const uint32_t g_shaderVertexLayouts[] = {" + ",".join(hex(v) for v in (all_layouts or [0])) + "};\n")
            file.write("const uint8_t g_compressedSpirvCache[] = {")
            for start in range(0,len(compressed),65536):
                if start:file.write(",")
                file.write(",".join(map(str,compressed[start:start+65536])))
            file.write("};\n")
            file.write(f"const size_t g_spirvCacheCompressedSize = {len(compressed)};\n")
            file.write(f"const size_t g_spirvCacheDecompressedSize = {len(all_blobs)};\n")
            file.write(f"const size_t g_shaderCacheEntryCount = {len(all_entries)};\n")
        pending.replace(output)
        return {"cache_sha256":sha(output), "entries":len(all_entries), "decoded_blobs":len(rows),
                "compressed_bytes":len(compressed), "decompressed_bytes":len(all_blobs), "input_blob_bytes":input_blob_bytes,
                "unique_shader_blobs":len(blob_offsets), "deduplicated_blob_bytes":input_blob_bytes-len(all_blobs),
                "inputs":{str(p.relative_to(ROOT)):sha(p) for p in inputs},
                "checker_sha256":sha(checker), "zstd_sha256":sha(zstd),
                "validation":check.stdout.strip(), "runtime_renderer_verified":False,
                "replaced_shader_hashes": [f"{h:016x}" for h in sorted(replaced)],
                "unselected_entry_metadata_and_blobs_preserved": True if replaced else None}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input",type=Path,action="append",required=True)
    ap.add_argument("--output",type=Path,default=ROOT/"out/native/shader_cache.cpp")
    ap.add_argument("--hash-manifest",type=Path,required=True)
    ap.add_argument("--zstd",type=Path,default=Path("F:/msys2/mingw64/bin/zstd.exe"))
    ap.add_argument("--checker",type=Path,default=ROOT/"out/native-tools/eot_shader_blob_check.exe")
    args=ap.parse_args()
    source=json.loads(args.hash_manifest.read_text(encoding="utf-8"))
    hashes={int(k,16):int(v) for k,v in source.items()}
    receipt=merge(args.input,args.output,args.zstd,args.checker,len(hashes),hashes)
    (ROOT/"out/reports/native-shader-merged.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(receipt["validation"])
    print(f"PASS: {receipt['entries']} shaders in merged cache; runtime rendering remains unverified")

if __name__=="__main__":
    main()
