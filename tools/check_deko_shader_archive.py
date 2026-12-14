"""Audit the complete archive with the shipped C++ reader and real shader keys."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from build_deko_shader_archive import ROOT, fnv


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            digest.update(block)
    return digest.hexdigest()


def run(args):
    env = dict(os.environ)
    env['PATH'] = 'F:/msys2/mingw64/bin;' + env.get('PATH', '')
    result = subprocess.run([str(a) for a in args], cwd=ROOT, env=env, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    return (result.stdout + result.stderr).strip()


def main():
    archive = ROOT / 'out/deko-archive/base-output-v1.eotd'
    receipt = json.loads(archive.with_suffix('.eotd.json').read_text(encoding='utf-8'))
    library = ROOT / 'out/deko-library/library-report.json'
    assert sha(library) == receipt['source_library_report_sha256'] == '5c0033335da140bee0cb36e1209cbdb5150e7aa5401f0ae03d5b8c194adff999'
    assert sha(archive) == receipt['sha256']
    assert receipt['default_shader_blobs'] == 14398 and receipt['compiled_variants_covered'] == 33369
    assert receipt['complete_base_output_corpus'] and not receipt['additional_output_variants_included']
    checker = ROOT / 'out/deko-archive-tools/check.exe'
    full = json.loads(run([checker, archive]))
    assert full['result'] == 'PASS' and full['records'] == receipt['records']
    samples = {}
    with tempfile.TemporaryDirectory(dir=ROOT / 'out/deko-archive') as folder:
        for name in ('d1584ed0c3f38693', '940c3fcb63aa3569'):
            source = (ROOT / f'out/deko-library/{name}/{name}.glsl').read_text(encoding='utf-8').encode()
            blob_file = Path(folder) / (name+'.blob')
            run([checker, archive, 'blob', name, '0', blob_file])
            blob = blob_file.read_bytes()
            assert blob[16:16+len(source)] == source
            expected_default = ROOT / f'out/deko-library/{name}/{name}-spec0.dksh'
            assert blob[16+len(source):] == expected_default.read_bytes()
            text = source.replace(b'\n', b'\n#define SPIRV_CROSS_CONSTANT_ID_0 2u\n', 1)
            source_hash = fnv(text)
            code_file = Path(folder) / (name+'.dksh')
            run([checker, archive, 'cache', f'{source_hash:x}', '0', code_file])
            expected = ROOT / f'out/deko-library/{name}/{name}-spec2.dksh'
            assert code_file.read_bytes() == expected.read_bytes()
            samples[name] = dict(source_hash_spec2=f'{source_hash:016x}',
                                 default_blob_exact=True, variant_dksh_exact=True)
    tests = run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_deko*.py', '-v'])
    cross = ROOT / 'out/deko-archive-switch/libeot_deko_shader_archive.a'
    cross_format = run(['F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-objdump.exe', '-f', cross])
    assert 'file format elf64-littleaarch64' in cross_format
    linked = ROOT / 'out/deko-archive-switch/eot_deko_archive_link_check.elf'
    link_format = run(['F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-objdump.exe', '-f', linked])
    # libnx links a position-independent ET_DYN executable, not ET_EXEC.
    assert 'file format elf64-littleaarch64' in link_format and 'DYNAMIC' in link_format and 'HAS_RELOC' not in link_format
    preserved = {}
    for path, expected in [
        ('out/boot-switch/eot_native_boot.nro', '0c78bf85e70571b70d54af33358f9ff4366b14fd99b317dbccc4782bd05c1dd0'),
        ('out/deko-switch/eot-deko-validation.nro', '04ebd60d171a37d039317f7050b1fa8bfb5009496f81e9b2db2fba7d9e34b001'),
        ('out/deko-nvk/eot-nvk-validation.nro', '296ffbb8efe8f398e99f1b654f58e7c1e754b165ab5ebf6531373c1821091e7b'),
        ('out/deko3d-validation-0.1.1-sdcard.zip', '1d7c6a7392118432f549893cbeb93fb8019708ac5dfc85ed1636b089eb897371')]:
        assert sha(ROOT / path) == expected, 'delivered artifact changed: ' + path
        preserved[path] = expected
    sources = [
        'native/deko3d/shader_archive.h', 'native/deko3d/shader_archive.cpp',
        'native/deko3d/archive/CMakeLists.txt', 'tools/build_deko_shader_archive.py',
        'tools/check_deko_shader_archive.py', 'tools/deko_shader_archive_check.cpp',
        'tools/analyze_deko_device_logs.py', 'tests/test_deko_shader_archive.py',
        'tests/test_deko_log_analysis.py']
    report = dict(result='PASS', archive=receipt, cpp_all_records=full, real_shader_samples=samples,
        tests=tests, aarch64_library_sha256=sha(cross), aarch64_object_format=cross_format,
        aarch64_link_check_sha256=sha(linked), aarch64_link_check_format=link_format,
        sources={p: sha(ROOT / p) for p in sources}, preserved_artifacts=preserved,
        hardware_report_sha256=sha(ROOT / 'out/reports/deko-device-002/analysis.json'),
        game_integrated=False, archive_switch_runtime_tested=False,
        game_fps_gain_measured=False, missing_outputs=['Full', 'PositionOnly', 'Velocity'])
    output = ROOT / 'out/reports/deko-archive-v1'
    output.mkdir(parents=True, exist_ok=True)
    (output/'validation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:report[k] for k in ('result','cpp_all_records','real_shader_samples',
        'game_integrated','archive_switch_runtime_tested','missing_outputs')},indent=2))


if __name__ == '__main__':
    main()
