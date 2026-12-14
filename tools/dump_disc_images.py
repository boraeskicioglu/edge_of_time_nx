"""Dump only the locked original-disc BASIC-compressed XEX images for local audit.
Uses the pinned SDK's format and key declaration; no title-update support.
Images and generated guest code remain private ignored build outputs.
"""
from pathlib import Path
import hashlib, json, re, struct
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from audit_game import xex_info

ROOT = Path(__file__).resolve().parents[1]
LOCKED = {
    "Default.xex": "dd95da823f100c083629d410f276b2799d8847acb0137c7baaff1d8b176bc3c9",
    "Data/GameLogic.dll": "c93f64a58b91ac4f2ea64f3f79a7e84135241d7d4846f14569928e0a89a7d63b",
}
def decrypt(key, data):
    if len(data) % 16:
        raise ValueError("XEX encrypted block length is not aligned")
    ctx = Cipher(algorithms.AES(key), modes.CBC(bytes(16))).decryptor()
    return ctx.update(data) + ctx.finalize()

def dump(path, expected, key):
    info = xex_info(path)
    if info["sha256"] != expected:
        raise ValueError("Disc executable hash mismatch: " + str(path))
    data = path.read_bytes()
    security, count = struct.unpack_from(">II", data, 16)
    headers = dict(struct.unpack_from(">II",data,24+i*8) for i in range(count))
    offset = headers[0x3FF]
    size, enc, comp = struct.unpack_from(">IHH",data,offset)
    if comp != 1 or enc not in (0,1) or size < 8 or (size - 8) % 8:
        raise ValueError("Only locked BASIC XEX images are supported")
    if offset + size > len(data):
        raise ValueError("Truncated block table")
    blocks = [struct.unpack_from(">II",data,offset+8+i*8) for i in range((size-8)//8)]
    payload_start = struct.unpack_from(">I",data,8)[0]
    total_data = sum(n for n,z in blocks)
    payload = data[payload_start:payload_start+total_data]
    if len(payload) != total_data or sum(n+z for n,z in blocks) > info["image_size"]:
        raise ValueError("Invalid BASIC XEX block sizes")
    if enc == 1:
        session = decrypt(key,data[security+0x150:security+0x160])
        payload = decrypt(session,payload)
    image = bytearray(info["image_size"])
    src = dst = 0
    for n,z in blocks:
        image[dst:dst+n] = payload[src:src+n]
        src += n
        dst += n+z
    if image[:2] != b"MZ":
        raise ValueError("Decrypted image has no DOS header")
    pe = struct.unpack_from("<I",image,0x3C)[0]
    if pe+24 > len(image) or image[pe:pe+4] != b"PE\0\0":
        raise ValueError("Decrypted image has no PE header")
    return info, image

def main():
    source = (ROOT/"sources/rexglue-sdk/src/system/xex_module.cpp").read_text()
    decl = re.search(r"xe_xex2_retail_key\[16\]\s*=\s*\{([^}]+)\}",source)
    if not decl:
        raise ValueError("Pinned SDK XEX loader key declaration unavailable")
    key = bytes(int(h,16) for h in re.findall(r"0x([0-9A-Fa-f]{2})",decl[1]))
    if len(key)!=16:
        raise ValueError("Invalid SDK key declaration")
    report = []
    out = ROOT/"out/disc-audit"
    out.mkdir(parents=True,exist_ok=True)
    for relative, digest in LOCKED.items():
        info,image = dump(ROOT/"assets/game_root"/relative,digest,key)
        name = "default_raw_image.bin" if relative=="Default.xex" else "gamelogic_image.bin"
        (out/name).write_bytes(image)
        report.append({"source":relative,"source_sha256":digest,
                       "base":info["load_address"],"bytes":len(image),
                       "image_sha256":hashlib.sha256(image).hexdigest()})
        print(f"PASS: {relative}, BASIC image {len(image)} bytes, PE verified")
    # The main code must match the SDK's runtime-loaded dump byte for byte.
    live = out/"default_image.bin"
    if live.exists():
        raw = (out/"default_raw_image.bin").read_bytes()
        observed = live.read_bytes()
        lo,hi=0x80000,0x38E4EC
        if raw[lo:hi]!=observed[lo:hi]:
            raise ValueError("Main code differs from runtime image; investigate before pointer audit")
        print("PASS: main .text exactly matches actual PC runtime image")
    destination=ROOT/"out/reports/disc-image-audit.json"
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")

if __name__=="__main__":
    main()
