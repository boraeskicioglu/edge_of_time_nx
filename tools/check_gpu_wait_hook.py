"""Reject GPU poll hooks built against unreviewed disc code or a mismatched translation."""
from pathlib import Path
import argparse, hashlib, json, sys

ROOT = Path(__file__).resolve().parents[1]
IMAGE_SHA = "3c67bc89af6c2a9d8d3e3c8af1a6a85b3d2c36af86d4c36c5d27ef0a69418a00"
FUNCTIONS = {
    "82231CF0": (0x82231CF0, 0x82231DC4, "fdc181977d06a437c2d4a7f302d75e88ec4924529c7f59028dc15884c0b1210a",
                 ("REX_LOAD_U8(ctx.r29.u32 + 11069)", "REX_LOAD_U32(ctx.r29.u32 + 11024)",
                  "REX_LOAD_U32(ctx.r31.u32 + 8)", "ctx.r11.u64 = __builtin_rotateleft64",
                  "& 0x2", "sub_8223ECE8(ctx, base);")),
    "82231310": (0x82231310, 0x82231400, "648de72a2d79e4ceef5f8b302aa69d3ec268fa30835df8ecb9d2deca54d11dbf",
                 ("sub_82231CF0(ctx, base);", "goto loc_822313C8")),
}

def validate(image, generated):
    data = image.read_bytes()
    if hashlib.sha256(data).hexdigest() != IMAGE_SHA:
        raise ValueError("GPU poll hook requires the reviewed original disc image")
    found = {}
    for source in generated.glob("*recomp.*.cpp"):
        text = source.read_text(encoding="utf-8")
        for name in FUNCTIONS:
            marker = f"DEFINE_REX_FUNC(sub_{name}) {{"
            if marker not in text:
                continue
            body = text.split(marker, 1)[1].split("\nDEFINE_REX_FUNC(", 1)[0]
            if name in found:
                raise ValueError("Duplicate generated poll function " + name)
            found[name] = (body, str(source))
    rows = []
    for name, (begin, end, expected, markers) in FUNCTIONS.items():
        code = data[begin - 0x82000000:end - 0x82000000]
        actual = hashlib.sha256(code).hexdigest()
        if actual != expected or name not in found:
            raise ValueError("Missing or mismatched disc function " + name)
        body, source = found[name]
        if not all(marker in body for marker in markers):
            raise ValueError("Translation no longer matches the reviewed poll semantics: " + name)
        rows.append({"function": name, "bytes": len(code), "sha256": actual, "source": source})
    return {"disc_image_sha256": IMAGE_SHA, "functions": rows,
            "device_read_pointer_offset": 11024, "device_recovery_flag_offset": 11069,
            "recovery_flag_mask": 2, "poll_previous_pointer_offset": 8}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image", type=Path, default=ROOT / "out/disc-audit/default_raw_image.bin")
    ap.add_argument("--generated", type=Path, default=ROOT / "out/disc-audit/generated/default")
    args = ap.parse_args()
    try:
        report = validate(args.image, args.generated)
    except (OSError, ValueError) as error:
        sys.exit("FAIL: " + str(error))
    target = ROOT / "out/reports/gpu-wait-audit.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PASS: disc image/poll/caller bytes and generated EOT progress/recovery checks")

if __name__ == "__main__":
    main()
