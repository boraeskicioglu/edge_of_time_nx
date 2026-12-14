"""Create the Switch cache metadata and binary payload without a giant C++ byte initializer."""
from pathlib import Path
import hashlib,json,re,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    receipt_path=ROOT/"out/reports/native-shader-merged.json"
    receipt=json.loads(receipt_path.read_text(encoding="utf-8"))
    source=ROOT/"out/native/shader_cache.cpp"
    if sha(source)!=receipt["cache_sha256"] or receipt["entries"]!=14398:
        raise ValueError("Full native shader cache receipt differs")
    text=source.read_text(encoding="utf-8")
    declaration="const uint8_t g_compressedSpirvCache[] = {"
    start=text.index(declaration)
    end=text.index("};",start)+2
    packed=bytes(int(m[0]) for m in re.finditer(r"[0-9]+",text[start+len(declaration):end-2]))
    if len(packed)!=receipt["compressed_bytes"]:raise ValueError("Binary payload size differs")
    binary=ROOT/"out/native/shader_spirv.zst"
    binary.write_bytes(packed)
    metadata=ROOT/"out/native/shader_cache_switch.cpp"
    metadata.write_text(text[:start]+text[end:],encoding="utf-8")
    # Verify extraction by decompressing the resulting binary; shader decoding
    # and stage checks were performed on the exact source-cache bytes already.
    zstd=Path("F:/msys2/mingw64/bin/zstd.exe")
    decoded=subprocess.run([str(zstd),"-q","-d","-c",str(binary)],capture_output=True,check=True).stdout
    if len(decoded)!=receipt["decompressed_bytes"]:raise ValueError("Binary cache decompression size differs")
    result={"entries":receipt["entries"],"source_cache_sha256":sha(source),
            "metadata_sha256":sha(metadata),"compressed_binary_sha256":sha(binary),
            "decompressed_sha256":hashlib.sha256(decoded).hexdigest(),
            "compressed_bytes":len(packed),"decompressed_bytes":len(decoded),
            "runtime_renderer_verified":False}
    (ROOT/"out/reports/native-shader-embedding.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(f"PASS: Switch metadata + binary cache: {len(packed)} compressed bytes; no C++ byte initializer required")
if __name__=="__main__":
    try:main()
    except (OSError,ValueError,subprocess.CalledProcessError) as error:sys.exit("FAIL: "+str(error))
