"""Pack reviewed private base-output shaders for indexed, on-demand loading.

Does not compile shaders, rewrite GLSL, enable TXQ globally, or touch NVK/game
artifacts. All old specialization DKSH is retained, keyed exactly as Plume's
loadVariant hashes it. Full/PositionOnly/Velocity outputs are not substituted.
"""
from pathlib import Path
import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import struct
import time
import zlib

ROOT = Path(__file__).resolve().parents[1]
HEADER = struct.Struct('<8sIIIIQQQIIQ')
ENTRY = struct.Struct('<IIQIIQIIII')
MAX_BLOB = 16 * 1024 * 1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fnv(data):
    value = 0xcbf29ce484222325
    for byte in data:
        value = ((value ^ byte) * 0x100000001b3) & 0xffffffffffffffff
    return value


def payload(kind, stage, key, raw):
    if not 0 < len(raw) <= MAX_BLOB:
        raise ValueError('shader record exceeds loader bounds')
    return dict(kind=kind, stage=stage, key=key, output=0,
                raw=len(raw), crc=zlib.crc32(raw), sha256=sha(raw)), zlib.compress(raw, 6)


def prepare(item):
    library, name, fingerprint, output_kind = item
    folder = Path(library) / name
    receipt = json.loads((folder / 'report.json').read_text(encoding='utf-8'))
    if receipt['toolchain'] != fingerprint:
        raise ValueError('shader toolchain changed ' + name)
    source = (folder / (name + '.glsl')).read_text(encoding='utf-8').encode()
    defaults = re.findall(rb'^#define SPIRV_CROSS_CONSTANT_ID_(\d+) (\d+)u$', source, re.M)
    if any(pair != (b'0', b'0') for pair in defaults) or len(defaults) > 1:
        raise ValueError('unhandled specialization defaults ' + name)
    if not source.startswith(b'#version 460\n'):
        raise ValueError('unexpected GLSL version ' + name)
    stage = 4 if receipt['stage'] == 'frag' else 0
    default_variant = next((v for v in receipt['variants'] if v['spec'] == 0), None)
    if default_variant is None:
        raise ValueError('missing default DKSH ' + name)
    default = (ROOT / default_variant['file']).read_bytes()
    records, unused_spec_aliases = [], 0
    for variant in receipt['variants']:
        value = variant['spec']
        path = ROOT / variant['file']
        dksh = path.read_bytes()
        if dksh[:4] != b'DKSH' or sha(dksh) != variant['sha256'] or variant['log'].strip():
            raise ValueError('unreviewed DKSH/diagnostic ' + str(path))
        compiled_source = source.replace(b'\n', f'\n#define SPIRV_CROSS_CONSTANT_ID_0 {value}u\n'.encode(), 1)
        # Do not invent a cache hit from a different compiler input.
        if path.with_suffix('.glsl').read_text(encoding='utf-8').encode() != compiled_source:
            raise ValueError('specialized GLSL no longer matches ' + str(path))
        if value == 0:
            default = dksh
        else:
            # Plume omits defines whose value equals the parsed default; these
            # nonzero values differ from ID 0's default 0, so its source is exact.
            if not defaults:
                # DXC/Cross can remove an unused specialization declaration.
                # Plume ignores ID 0 for this shader. Accept the alias only if
                # all its precompiled DKSH bytes equal the default exactly.
                if dksh != default:
                    raise ValueError('unused specialization changed code ' + name)
                unused_spec_aliases += 1
                continue
            records.append(payload(1, stage, fnv(compiled_source), dksh))
    if default is None:
        raise ValueError('missing default DKSH ' + name)
    blob = struct.pack('<4I', 0x334b4442, stage, len(source), len(default)) + source + default
    record=payload(0, stage, int(name, 16), blob)
    record[0]['output']=output_kind
    records.append(record)
    return records, len(source), len(receipt['variants']), unused_spec_aliases


def write_archive(output, prepared):
    """Metadata stays resident; payloads spool to disk, never the full corpus RAM."""
    if output.exists():
        raise FileExistsError('choose a new archive path: ' + str(output))
    output.parent.mkdir(parents=True, exist_ok=True)
    spool = output.with_suffix(output.suffix + '.payload.tmp')
    temp = output.with_suffix(output.suffix + '.tmp')
    records, keys = [], {}
    total_source = variants = duplicates = unused_spec_aliases = 0
    own_spool = own_temp = False
    try:
        with spool.open('xb') as stream:
            own_spool = True
            for count, (batch, source_bytes, variant_count, unused_count) in enumerate(prepared, 1):
                total_source += source_bytes
                variants += variant_count
                unused_spec_aliases += unused_count
                for record, packed in batch:
                    key = (record['kind'], record['key'], record['output'])
                    if key in keys:
                        previous = keys[key]
                        if previous['sha256'] != record['sha256'] or previous['stage'] != record['stage']:
                            raise ValueError('source hash collision with different code')
                        duplicates += 1
                        continue
                    record['spool_offset'] = stream.tell()
                    record['packed'] = len(packed)
                    stream.write(packed)
                    keys[key] = record
                    records.append(record)
                if count % 1000 == 0:
                    print(f'{count} shaders packed, {len(records)} records', flush=True)
        records.sort(key=lambda r: (r['kind'], r['key'], r['output']))
        data_start = (64 + len(records) * 48 + 63) & ~63
        index = b''.join(ENTRY.pack(r['kind'], r['stage'], r['key'], r['output'], 0,
            data_start + r['spool_offset'], r['packed'], r['raw'], r['crc'], 0) for r in records)
        size = data_start + spool.stat().st_size
        header = HEADER.pack(b'EOTDKA1\0', 1, 64, len(records), 48, 64, data_start, size, zlib.crc32(index), 0, 0)
        with temp.open('xb') as stream, spool.open('rb') as source:
            own_temp = True
            stream.write(header); stream.write(index)
            stream.write(bytes(data_start - stream.tell()))
            shutil.copyfileobj(source, stream, 1024 * 1024)
        # Verify every compressed record in Python independently of the C++ reader.
        digest = hashlib.sha256()
        with temp.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
            for r in records:
                stream.seek(data_start + r['spool_offset'])
                decompressor = zlib.decompressobj()
                raw = decompressor.decompress(stream.read(r['packed'])) + decompressor.flush()
                if (not decompressor.eof or decompressor.unused_data or len(raw) != r['raw'] or
                        zlib.crc32(raw) != r['crc'] or sha(raw) != r['sha256']):
                    raise ValueError('archive round-trip failed')
        os.rename(temp, output)
        own_temp = False
        return dict(records=len(records), default_shader_blobs=sum(r['kind'] == 0 for r in records),
            compiled_variant_cache=sum(r['kind'] == 1 for r in records),
            compiled_variants_covered=variants, identical_cache_records_deduplicated=duplicates,
            unused_specialization_byte_identical_aliases=unused_spec_aliases,
            index_bytes=len(index), decoded_glsl_bytes=total_source, archive_bytes=size,
            sha256=digest.hexdigest(), python_round_trip='PASS')
    finally:
        # Only our two exact temporary files, under the explicitly chosen output.
        if own_spool:
            spool.unlink(missing_ok=True)
        if own_temp:
            temp.unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--library', type=Path, default=ROOT / 'out/deko-library')
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--limit', type=int, default=0, help='Smoke build only; incomplete corpus')
    ap.add_argument('--extra-library', nargs=2, action='append', default=[], metavar=('KIND','FOLDER'))
    args = ap.parse_args()
    report_path = args.library / 'library-report.json'
    report_bytes = report_path.read_bytes()
    report = json.loads(report_bytes)
    if report['failed'] or report['warnings'] or report['passed'] != report['expected_corpus']:
        raise ValueError('library proof is incomplete/failed')
    libraries=[(args.library,report,0)]
    extra_reports={}
    for kind_text,folder in args.extra_library:
        kind=int(kind_text);path=Path(folder);data=(path/'library-report.json').read_bytes();extra=json.loads(data)
        if kind not in (1,2,3) or str(kind) in extra_reports:raise ValueError('duplicate/invalid output kind')
        if extra['output_kind']!=kind or extra['failed'] or extra['warnings'] or extra['passed']!=extra['expected_corpus']:
            raise ValueError('extra output library is not complete')
        wanted={h for h,r in report['results'].items() if kind==3 or r['stage']=='vert'}
        if set(extra['results'])!=wanted:raise ValueError('extra output shader set differs')
        libraries.append((path,extra,kind));extra_reports[str(kind)]=sha(data)
    items=[]
    for library,proof,kind in libraries:
        items.extend((str(library),name,proof['toolchain'],kind) for name in sorted(proof['results'])[:args.limit or None])
    started = time.monotonic()
    with concurrent.futures.ProcessPoolExecutor(args.jobs) as pool:
        # Bounded batches keep completed, compressed payloads from accumulating
        # behind a large shader while the whole corpus is scheduled.
        def batches():
            for offset in range(0, len(items), max(1, args.jobs * 4)):
                yield from pool.map(prepare,items[offset:offset+max(1,args.jobs*4)])
        result = write_archive(args.output, batches())
    result.update(format='EOTDKA1', source_library_report_sha256=sha(report_bytes),
        toolchain=report['toolchain'], elapsed_seconds=round(time.monotonic()-started, 2),
        complete_base_output_corpus=not args.limit, additional_output_variants_included=set(extra_reports)=={'1','2','3'},
        included_output_kinds=[0]+sorted(map(int,extra_reports)),extra_library_report_sha256=extra_reports,
        txq_enabled=False, game_integrated=False, switch_runtime_tested=False)
    args.output.with_suffix(args.output.suffix+'.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
