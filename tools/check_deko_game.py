"""Check real linked deko game artifacts and the complete shader archive."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import struct
from check_native_interface import read_elf_range
from build_deko_format_overlay import stats, transform as format_transform

ROOT=Path(__file__).resolve().parents[1]
VERSION='0.5.0-dev7'
ULTIMATE_VERSION='1.0.0'
ULTIMATE_COMMIT='c6a1beaabd4ed47d0b2a048129809ecbed9d296b'


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def run(args):
    env=dict(os.environ);env['PATH']='F:/msys2/mingw64/bin;'+env.get('PATH','')
    result=subprocess.run([str(a) for a in args],cwd=ROOT,env=env,capture_output=True,text=True)
    if result.returncode:raise RuntimeError(result.stdout+result.stderr)
    return (result.stdout+result.stderr).strip()


def check_present_shader(build, output, ultimate=False):
    folder=output/'present-check'
    folder.mkdir(parents=True,exist_ok=True)
    original=ROOT/'out/deko-host-shaders/blit_ps.glsl'
    fast=build/'native-deko/shaders/present_default.frag'
    code=fast.with_suffix('.dksh').read_bytes()
    assert code in (build/'eot_native_deko.nro').read_bytes()
    env=dict(os.environ,UAM_BANJO_FLAGS='1471')
    env['PATH']='F:/msys2/mingw64/bin;'+env['PATH']
    if ultimate:
        fast_src=fast.read_text(encoding='utf-8')
        assert 'textureSize(' not in fast_src and 'dFdx(' not in fast_src and 'dFdy(' not in fast_src
        st=stats(code)
        assert st['code_bytes']<=512 and st['gprs']<=10 and st['scratch']==0
        uam=ROOT/'out/deko-tools-p757/uam/uam.exe'
        # Independent reference from original blit_ps.glsl with only CPU-selected 1:1 point sampler +
        # dead TXQ removed, verifying all 4 (no-lut/lut) x (bilinear/point) states compile byte-identically.
        orig_src=original.read_text(encoding='utf-8')
        orig_ref=re.sub(r'uvec2 _106 = uvec2\(textureSize\([^;]+;','uvec2 _106 = uvec2(1u);',orig_src)
        orig_ref=re.sub(
            r'texture\(sampler2D\(dkh\(\(eotHostPush\.v\[1\]\.z\), uint\(all\(lessThan\(abs\(vec2\(dFdx\(_105\.x\) \* float\(_107\), dFdy\(_105\.y\) \* float\(_108\)\) - vec2\(1\.0\)\), vec2\([^)]+\)\)\)\)\)\), _105\)',
            'textureLod(sampler2D(dkh((eotHostPush.v[1].z), (eotHostPush.v[4].w))), _105, 0.0)',
            orig_ref)
        assert orig_ref != orig_src
        for gamma,param1 in [('no-lut','1065353216u'),('lut','1073741824u')]:
            for samp_name,samp_val in [('bilinear','0u'),('point','1u')]:
                progs=[]
                for tag,base_src in [('orig',orig_ref),('fast',fast_src)]:
                    src=base_src
                    for field,value in [('v[2].z','0u'),('v[2].w','0u'),('v[3].x','1065353216u'),('v[3].y','1065353216u'),
                                        ('v[3].z','0u'),('v[3].w','1065353216u'),('v[4].x','1065353216u'),('v[4].y','0u'),
                                        ('v[4].z','0u'),('v[4].w',samp_val),('v[5].x','0u'),('v[5].y','0u'),
                                        ('v[2].x','1065353216u'),('v[2].y',param1)]:
                        src=src.replace('eotHostPush.'+field,value)
                    glsl=folder/f'{tag}-{gamma}-{samp_name}.frag'
                    glsl.write_text(src,encoding='utf-8',newline='\n')
                    subprocess.run([uam,'-s','frag','-o',glsl.with_suffix('.dksh'),glsl],env=env,check=True)
                    progs.append(glsl.with_suffix('.dksh').read_bytes())
                assert progs[0]==progs[1],f'present mismatch {gamma}/{samp_name}'
        return dict(original=stats(original.with_suffix('.dksh').read_bytes()),specialized=st,
                    embedded_sha256=sha(fast.with_suffix('.dksh')),
                    lut_and_point_reference='byte-identical to blit_ps.glsl across 4 states (zero TXQ/dFdx/dFdy)')
    # Fix the actual push-buffer words, independently of the source-expression
    # substitutions made during the build. Leave texture and LUT indices dynamic.
    for gamma,param1 in [('no-lut','1065353216u'),('lut','1073741824u')]:
        programs=[]
        for path in [original,fast]:
            source=path.read_text(encoding='utf-8')
            for field,value in [('v[3].z','0u'),('v[3].w','1065353216u'),
                                ('v[4].x','1065353216u'),('v[4].y','0u'),
                                ('v[4].z','0u'),('v[4].w','0u'),('v[5].x','0u'),('v[5].y','0u'),
                                ('v[2].x','1065353216u'),('v[2].y',param1)]:
                source=source.replace('eotHostPush.'+field,value)
            glsl=folder/f'{path.stem}-{gamma}.frag'
            glsl.write_text(source,encoding='utf-8',newline='\n')
            binary=glsl.with_suffix('.dksh')
            subprocess.run([ROOT/'out/deko-tools/uam/uam.exe','-s','frag','-o',binary,glsl],env=env,check=True)
            programs.append(binary.read_bytes())
        assert programs[0]==programs[1],f'present DKSH mismatch with {gamma}'
    return dict(original=stats(original.with_suffix('.dksh').read_bytes()),specialized=stats(code),
                embedded_sha256=sha(fast.with_suffix('.dksh')),lut_and_no_lut_reference='byte-identical')


def check_capture_upload(build,output):
    previous=ROOT/'out/reports/deko-game-0.5.0-dev3/source_snapshot/out/boot-switch/native-deko/draw.cpp'
    for label,path in [('previous',previous),('candidate',build/'native-deko/draw.cpp')]:
        text=path.read_text(encoding='utf-8')
        start=text.index('struct ConstFileCache {')
        end=text.index('\n}',text.index('  s.perf.constant_bytes +=',start))+2
        (output/f'{label}-upload.inc').write_text(text[start:end],encoding='utf-8')
    exe=output/'capture-upload-test.exe'
    run(['F:/msys2/mingw64/bin/g++.exe','-std=c++20','-O2','-Wall','-Werror',
         '-Inative/deko3d','-I'+str(output),'tools/deko_capture_upload_test.cpp','-o',exe])
    return run([exe])


def build_selection(ultimate):
    return (ROOT/'out/boot-switch-ultimate',ULTIMATE_VERSION) if ultimate else (ROOT/'out/boot-switch',VERSION)


def main(ultimate=False):
    build,version=build_selection(ultimate)
    output=ROOT/f'out/reports/deko-game-{version}';output.mkdir(parents=True,exist_ok=True)
    archive=ROOT/'out/deko-game-shaders.eotd'
    receipt=json.loads(archive.with_suffix('.eotd.json').read_text(encoding='utf-8'))
    host_receipt=json.loads((ROOT/'out/deko-archive-tools/game-host-checks.json').read_text(encoding='utf-8-sig'))
    for group in ('sources','artifacts'):
        for path,digest in host_receipt[group].items():assert sha(ROOT/path)==digest,'stale host check '+path
    assert receipt['included_output_kinds']==[0,1,2,3] and receipt['additional_output_variants_included']
    assert receipt['complete_base_output_corpus'] and sha(archive)==receipt['sha256']
    assert receipt['default_shader_blobs']==35006 and receipt['compiled_variants_covered']==88304
    corpus={}
    for kind in ('full','pos','vel'):
        path=ROOT/f'out/deko-extra-library/{kind}/library-report.json'
        r=json.loads(path.read_text(encoding='utf-8'))
        assert r['passed']==r['expected_corpus'] and not r['failed'] and not r['warnings']
        assert receipt['extra_library_report_sha256'][str(r['output_kind'])]==sha(path)
        corpus[kind]={k:r[k] for k in ('passed','variants','output_kind')}
    reader=json.loads(run([ROOT/'out/deko-archive-tools/check.exe',archive]));assert reader['records']==receipt['records']
    nm='F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm.exe'
    symbols=run([nm,'-C','--defined-only',build/'eot_native_deko'])
    required=['plume::CreateDeko3DInterface()', 'dkQueueSubmitCommands', 'eot::gpu::Video::CreateHostDevice(',
        'eot::nx::ShaderUniformBind(', 'plume::Deko3DShaderSetGlslLoader(', 'eot::nx::deko::ShaderArchive::LoadShader(',
        'eot::nx::deko::ShaderArchive::LookupCompiled(', 'eot::nx::deko::PsoRecordWriter::Run()',
        'eot::gpu::PresentCapturedLocked(', 'eot::nx::DrawFpsOverlay(', 'plume::Deko3DShaderSetGuestSpecMask(', 'EotGuestGcNullSlot',
        'eot::nx::deko::ShaderArchive::ContainsShader(', 'eot::nx::deko::EarlyDepthEnabled()']
    for name in required:assert name in symbols,'missing game symbol '+name
    assert 'plume::CreateVulkanInterface()' not in symbols and 'plume::VulkanDevice::' not in symbols
    helpers={}
    for filename in ('lazy_test','record_writer_test','constant_file_test','shared_abi_test','gpu_policy_test'):
        text=run([ROOT/f'out/deko-archive-tools/{filename}.exe']);assert text.startswith('PASS:');helpers[filename]=text
    overlay=json.loads((ROOT/'out/deko-format-overlay-v2/report.json').read_text(encoding='utf-8'))
    overlay_path=ROOT/'out/deko-format-shaders-v3.eotd'
    assert overlay['result']=='PASS' and sha(overlay_path)==overlay['archive']['sha256']
    assert overlay['source_script_sha256']==sha(ROOT/'tools/build_deko_format_overlay.py')
    n_fmt=len(overlay['shader_outputs'])
    assert n_fmt==654
    assert all(v['generic_byte_identical'] and v['linear_reference_byte_identical'] for s in overlay['shader_outputs'] for v in s['variants'])
    assert all(s['early_instruction_body_byte_identical'] for s in overlay['shader_outputs'] if s['early_depth'])
    for shader in overlay['shader_outputs']:
        h=shader['hash'];kind=shader['output'];library=ROOT/('out/deko-library' if kind==0 else 'out/deko-extra-library/vel')/h
        old=json.loads((library/'report.json').read_text(encoding='utf-8'))
        transformed,_=format_transform((library/(h+'.glsl')).read_text(encoding='utf-8'))
        assert hashlib.sha256(transformed.encode()).hexdigest()==shader['source_sha256']
        for variant in old['variants']:
            assert sha(ROOT/variant['file'])==variant['sha256'],'old shader code changed'
            assert sha(ROOT/f'out/deko-format-overlay-v2/{h}-{kind}/spec{variant["spec"]}-generic.dksh')==variant['sha256']
    overlay_test=run([ROOT/'out/deko-archive-tools/overlay_test.exe',overlay_path,ROOT/'out/deko-archive-tools/spec-masks.txt',str(n_fmt)])
    assert f'{n_fmt*32} actual runtime specialization requests' in overlay_test
    tex_folder=ROOT/'out/deko-texture-overlay-v3'
    textures=json.loads((tex_folder/'report.json').read_text(encoding='utf-8'))
    tex_archive=tex_folder/'eot_deko_textures.eotd'
    assert sha(tex_archive)==textures['archive']['sha256']
    n_tex=len(textures['shaders'])
    tex_test=run([ROOT/'out/deko-archive-tools/overlay_test.exe',tex_archive,ROOT/'out/deko-archive-tools/spec-masks.txt',str(n_tex)])
    assert f'{n_tex*32} actual runtime specialization requests' in tex_test
    query_folder=ROOT/'out/deko-query-overlay-v3'
    queries=json.loads((query_folder/'report.json').read_text(encoding='utf-8'))
    query_archive=query_folder/'eot_deko_queries.eotd'
    assert sha(query_archive)==queries['archive']['sha256']
    n_q=len(queries['shaders'])
    query_test=run([ROOT/'out/deko-archive-tools/overlay_test.exe',query_archive,ROOT/'out/deko-archive-tools/spec-masks.txt',str(n_q)])
    assert f'{n_q*32} actual runtime specialization requests' in query_test
    linkmap=(build/'eot_native_deko.map').read_text(encoding='utf-8',errors='replace')
    assert 'libdeko3d.a(' in linkmap and 'libdeko3dd.a(' not in linkmap
    for unit in ('xma_decoder','xma_context','xboxkrnl_audio_xma'):
        if ultimate:
            assert 'librexruntime.a('+unit+'.cpp.obj)' in linkmap
            assert 'deko-xma/'+unit+'.cpp.obj' not in linkmap
        else:
            assert 'deko-xma/'+unit+'.cpp.obj' in linkmap
            assert 'librexruntime.a('+unit+'.cpp.obj)' not in linkmap
            assert 'deko-runtime-core.a('+unit+'.cpp.obj)' not in linkmap
    ultimate_sources={}
    draw_resolve_shader=None
    spec_v4=None
    if ultimate:
        base=ROOT/'sources/research/renut-nx-ultimate-base'
        sdk=base/'sdk'
        assert run(['git','-C',base,'rev-parse','HEAD'])==ULTIMATE_COMMIT
        run(['git','-C',base,'diff','--quiet','HEAD'])
        normalized_map=linkmap.replace('\\','/')
        assert 'rexglue-sdk/out/librexruntime.a(kernel_state.cpp.obj)' in normalized_map
        assert 'rexglue-sdk/out/librexruntime.a(switch_input_driver.cpp.obj)' in normalized_map
        assert 'ultimate-sdk/switch_perf.cpp.obj' in normalized_map
        nro_bytes=(build/'eot_native_deko.nro').read_bytes()
        assert b'Renut Ultimate Base (Port 757) SDK and Plume' in nro_bytes
        assert (ROOT/'native/deko3d/icon.jpg').read_bytes() in nro_bytes, 'custom Switch icon.jpg missing from NRO'
        assert b'Spider-Man: Edge of Time NX' in (build/'eot_native_deko.nacp').read_bytes()
        assert 'ultimate-codegen/default/eot_disc_audit_recomp.0.cpp.obj' in normalized_map
        assert 'RegisterStaticModule(' in symbols and 'ReXModule_Register_eot_disc_audit_GameLogic' in symbols
        assert 'FunctionDispatcher::RewriteFunctionTable()' in symbols
        assert 'eot::gpu::GetResolveCopyPipeline(' in symbols
        assert 'eot::nx::deko::NoteDrawResolve()' in symbols
        for sym in ('eot::nx::deko::ZstdDkshCache::OpenPacked(', 'eot::nx::deko::ZstdDkshCache::Lookup(',
                    'plume::Deko3DRefreshPipelineSlow(', 'eot_dsp_reverb_fast(', 'eot_dsp_reverb_stereo_fast(',
                    'EotDspNoteCall', 'EotPortMenuFilterButtons',
                    'eot::nx::deko::InitPortMenu(', 'eot::nx::deko::PortMenuWantsDraw(',
                    'eot::nx::deko::NoteLivePerf(', 'eot::nx::LiveFpsTenths()',
                    'eot_port_menu_combo',
                    'eot_deko_10bit_rt', 'eot_deko_srgb8_tex', 'eot_deko_per_slot_spec',
                    'eot_deko_async_spec', 'eot_deko_cached_commands', 'eot_deko_uncompressed_swapchain'):
            assert sym in symbols, 'missing ult5 symbol ' + sym
        shader=build/'native-deko/shaders/resolve_copy.dksh'
        shader_bytes=shader.read_bytes()
        assert shader_bytes in (build/'eot_native_deko.nro').read_bytes()
        assert shader.with_suffix('.frag').read_text(encoding='utf-8') == (
            ROOT/'native/deko3d/shaders/resolve_copy.frag').read_text(encoding='utf-8')
        draw_resolve_shader=dict(stats(shader_bytes),embedded_sha256=sha(shader))
        # Verify unified v4 per-slot/boolean shader archive + 20,442-variant zstd-dictionary DKSH cache (Port 757 UAM).
        v4_dir=ROOT/'out/deko-spec-v4-p757'
        v4_rep=json.loads((v4_dir/'report.json').read_text(encoding='utf-8'))
        assert v4_rep['result']=='PASS' and v4_rep['shader_outputs']==654
        v4_shaders=v4_dir/'eot_deko_shaders_v4.eotd'
        v4_bdkz=v4_dir/'eot_deko_spec_v4.bdkz'
        assert sha(v4_shaders)==v4_rep['shaders_archive']['sha256']
        assert sha(v4_bdkz)==v4_rep['zstd_dksh_cache']['sha256']
        v4_cache_test=run([ROOT/'out/deko-tools-p757/zstd_dksh_cache_test.exe',
                           v4_bdkz, v4_dir/'manifest.tsv', output/'live_cache_test.bdkc'])
        assert f"PASS: verified {v4_rep['zstd_dksh_cache']['records']} zstd-dictionary DKSH records" in v4_cache_test
        assert 'dict=131072 bytes' in v4_cache_test
        spec_v4=dict(shaders_archive=v4_rep['shaders_archive'],
                     zstd_dksh_cache=v4_rep['zstd_dksh_cache'],
                     cpp_verify=v4_cache_test,
                     report_sha256=sha(v4_dir/'report.json'))
        codegen=build/'ultimate-codegen/codegen.json'
        info=json.loads(codegen.read_text(encoding='utf-8'))
        for name, value in info['outputs'].items():
            assert sha(codegen.parent/name)==value
        sdk_tests={}
        for tdir, tname, expect in [(sdk/'tests','vec_byteswap_test','RESULT: ok (0 differences)'),
                                    (sdk/'tests','fp_sign_ops_test','0 differences'),
                                    (sdk/'tests','single_floats_test','0 differences'),
                                    (sdk/'tests','vec_unaligned_test','0 differences'),
                                    (sdk/'tests','float_loads_test','RESULT: ok (0 differences)'),
                                    (sdk/'tests','vec_lane_test','0 differences'),
                                    (base/'tools/tests','vec_unaligned_loads_test','0 differences'),
                                    (base/'tools/tests','vec_matrix_test','0 differences')]:
            texe=output/f'{tname}.exe'
            run(['F:/msys2/mingw64/bin/g++.exe','-O2','-std=c++23','-march=x86-64-v2',
                 '-I'+str(sdk/'include'),'-I'+str(sdk/'thirdparty/simde'),'-I'+str(sdk/'thirdparty/simde/simde'),
                 '-I'+str(build/'rexglue-sdk/include'),tdir/f'{tname}.cpp','-o',texe])
            tout=run([texe])
            assert expect in tout, f'{tname} failed: {tout}'
            sdk_tests[tname]=tout
        ultimate_sources={'commit':ULTIMATE_COMMIT,'codegen':info['log'],'sdk_tests':sdk_tests}
    assert 'apmSetPerformanceConfiguration' in symbols and 'eot::nx::deko::RequestHandheldClock()' in symbols
    format_test=run([ROOT/'out/deko-archive-tools/pixel_format_test.exe',ROOT/'out/reports/native-uniforms-0.4.15/bdf5858ac248e242-3.spv'])
    assert format_test.startswith('PASS:')
    specialization=json.loads((ROOT/'out/deko-archive-tools/specialization-result.json').read_text(encoding='utf-8'))
    assert specialization['result']=='PASS' and specialization['archive_sha256']==receipt['sha256']
    gc=json.loads((ROOT/'out/deko-archive-tools/gc-test/result.json').read_text(encoding='utf-8'))
    assert gc['result']=='PASS' and gc['cases']>=2500
    assert gc['source_sha256']==sha(ROOT/'tools/deko_guest_gc_test.cpp')
    assert gc['executable_sha256']==sha(ROOT/'out/deko-archive-tools/gc-test/gc-test.exe')
    for name in ('eot_disc_audit_recomp.25.cpp','gc_original.inc','gc_patched.inc'):
        assert sha(build/'deko-guest-gc'/name)==sha(ROOT/'out/deko-archive-tools/gc-test'/name),'tested GC source differs from build'
    # Registration must select the patched generated body, including its guard.
    raw_symbols=run([nm,'-S','--defined-only',build/'eot_native_deko']);table={}
    for line in raw_symbols.splitlines():
        fields=line.split()
        if len(fields)==4 and fields[2].isupper():table[fields[3]]=(int(fields[0],16),int(fields[1],16),fields[2])
    entry=table['sub_82177D80'];assert entry[:2]==table['__imp__sub_82177D80'][:2]
    data=(build/'eot_native_deko').read_bytes();nro_data=(build/'eot_native_deko.nro').read_bytes()
    mapping=table['PPCFuncMappings'];pairs=dict(struct.iter_unpack('<QQ',read_elf_range(data,mapping[0],mapping[1])))
    assert pairs[0x82177D80]==entry[0]
    assert read_elf_range(data,entry[0],entry[1])==nro_data[entry[0]:entry[0]+entry[1]]
    asm=run([nm.replace('nm.exe','objdump.exe'),'-d',f'--start-address={entry[0]}',f'--stop-address={entry[0]+entry[1]}',build/'eot_native_deko'])
    assert '<EotGuestGcNullSlot>' in asm,'GC guard not linked into registered body'
    # Exactly one version of the generated .25 object is allowed in the link.
    ninja=(build/'build.ninja').read_text(encoding='utf-8')
    if ultimate:
        runtime=next(line for line in ninja.splitlines() if line.startswith('build rexglue-sdk/out/librexruntime.a:'))
        assert 'ultimate-sdk/kernel_state.cpp.obj' in runtime
        assert 'ultimate-sdk/switch_input_driver.cpp.obj' in runtime
    link=next(line for line in ninja.splitlines() if line.startswith('build eot_native_deko:'))
    assert 'eot_deko_gc_patch.dir/deko-guest-gc/eot_disc_audit_recomp.25.cpp.obj' in link
    assert link.count('eot_disc_audit_recomp.25.cpp.obj')==1
    assert 'deko-guest-dsp/eot_disc_audit_recomp.42.cpp.obj' in link
    assert link.count('eot_disc_audit_recomp.42.cpp.obj')==1
    assert 'deko-guest-dsp/eot_disc_audit_recomp.52.cpp.obj' in link
    assert link.count('eot_disc_audit_recomp.52.cpp.obj')==1
    dsp=table['__imp__sub_822DE7A0']
    assert pairs[0x822DE7A0]==dsp[0] and table['sub_822DE7A0'][:2]==dsp[:2]
    assert read_elf_range(data,dsp[0],dsp[1])==nro_data[dsp[0]:dsp[0]+dsp[1]]
    dsp_stereo=table['__imp__sub_822E0598']
    assert pairs[0x822E0598]==dsp_stereo[0] and table['sub_822E0598'][:2]==dsp_stereo[:2]
    assert read_elf_range(data,dsp_stereo[0],dsp_stereo[1])==nro_data[dsp_stereo[0]:dsp_stereo[0]+dsp_stereo[1]]
    prev_symbols=run([nm,'-S','--defined-only',ROOT/'out/reports/deko-game-0.5.0-dev6/eot_native_deko.elf'])
    prev_dsp_size=int(re.search(r'^[a-f0-9]+ ([a-f0-9]+) T __imp__sub_822DE7A0$',prev_symbols,re.M)[1],16)
    assert dsp[1] < prev_dsp_size
    ult4_symbols=run([nm,'-S','--defined-only',ROOT/'out/reports/deko-game-0.5.0-ult4/eot_native_deko.elf'])
    prev_stereo_size=int(re.search(r'^[a-f0-9]+ ([a-f0-9]+) T __imp__sub_822E0598$',ult4_symbols,re.M)[1],16)
    assert dsp_stereo[1] < prev_stereo_size
    for hook_addr, hook_name in ((0x8212E870,'sub_8212E870'), (0x820B6450,'sub_820B6450')):
        hsym=table[hook_name]; himp=table['__imp__'+hook_name]
        assert pairs[hook_addr]==hsym[0] and hsym[0]!=himp[0], f'{hook_name} hook not active'
        assert read_elf_range(data,hsym[0],hsym[1])==nro_data[hsym[0]:hsym[0]+hsym[1]]
    tests=run([sys.executable,'-m','unittest','discover','-s','tests','-p','test_deko*.py','-v'])
    assert 'Ran 16 tests' in tests
    artifacts={}
    for name in ('eot_native_deko','eot_native_deko.nro','eot_native_deko.map'):
        p=build/name;assert p.stat().st_size>100000
        artifacts[name]={'bytes':p.stat().st_size,'sha256':sha(p)}
    assert (build/'eot_native_deko.nro').read_bytes()[16:20]==b'NRO0'
    assert (build/'eot_native_deko.nacp').read_bytes()[0x3060:0x3070].split(b'\0')[0].decode()==version
    preserved={}
    for name,value in [
        ('out/boot-switch/eot_native_boot.nro','0c78bf85e70571b70d54af33358f9ff4366b14fd99b317dbccc4782bd05c1dd0'),
        ('out/boot-switch/eot_boot.nro','968f42088a5b7e7ff5d2ed3276fee7553cc4e744ff7ca28729d2ef7ab03b890a'),
        ('out/deko-switch/eot-deko-validation.nro','04ebd60d171a37d039317f7050b1fa8bfb5009496f81e9b2db2fba7d9e34b001'),
        ('out/deko-game-0.5.0-dev2-update.zip','43478ebb341b7f621e432835b893c6356ae262b01d0ac3d9cd44d671d759504f'),
        ('out/deko-game-0.5.0-dev4-update.zip','8b58f800929cfee93f45103fe2838d4c881415023a906f9a69b550f3a76cabe2'),
        ('out/deko-game-0.5.0-dev5-update.zip','03205d59b75d1ec0130d6d6b4ea302a7a70023c09511ca39629ccfde61c84ee3'),
        ('out/deko-game-0.5.0-dev6-update.zip','0617e67893b3d8652cc32d5deb1377276ab16643cb7c846c2f216190e463eca2'),
        ('out/deko-game-0.5.0-dev7-update.zip','d6d7d2426499a797d9c70c7874b07415b2b62899c8d40035ca735d80f324fd23'),
        ('out/deko-game-0.5.0-ult1-update.zip','23ee8aa1f15e9e3a268b9afd0a5de00e0ab1ead00c75180821bee201f74ed16c'),
        ('out/deko-game-0.5.0-ult2-update.zip','e6b9428330497bb28e18036c7a05e58868d9e11afa055b79bf1770445e0baebb'),
        ('out/deko-game-0.5.0-ult3-update.zip','32b45677110790b6710b51d54c541614661dff3b512dc5ba9d336a4bb2bf2e4b'),
        ('out/deko-game-0.5.0-ult4-update.zip','2081937edb16c9b1c4d3c753d7116bb4bb2613e356efb222b234cb5c3146ad77'),
        ('out/deko-game-0.5.0-ult5-update.zip','e7790160ade564787ed5c47a3845a16ba46100b828353c85be02c185cab3e994'),
        ('out/deko-game-0.5.0-ult6-update.zip','a6f13d9cfb76bcee6a2836d2e3d6ea1128862ea7f7561a9f727513e212fe1619'),
        ('out/deko-game-0.5.0-ult7-update.zip','c8aefa511c9b9d43fb4e9edc40867238aaa2272d51ff1a05c57c7c72f474b3ff'),
        ('out/deko-game-0.5.0-dev3-update.zip','f06802c90f39550d507e4cc5d8a8a9ef4c6160b180493ce2733f85833f8876a8')]:
        assert sha(ROOT/name)==value,'reference changed '+name;preserved[name]=value
    source_hashes={}
    sources=[* (ROOT/'native/deko3d').glob('*.cpp'),*(ROOT/'native/deko3d').glob('*.h'),
        ROOT/'tools/prepare_deko_game_backend.py',ROOT/'tools/prepare_deko_game_renderer.py',
        ROOT/'tools/build_deko_shader_archive.py',ROOT/'tools/check_deko_game.py',ROOT/'cmake/native_deko_boot.cmake',
        ROOT/'native/deko3d/game_backend/CMakeLists.txt',ROOT/'native-tools/CMakeLists.txt',ROOT/'game/CMakeLists.txt',
        ROOT/'config/deko3d-sources.json',ROOT/'tools/build_deko_game_host_checks.ps1',ROOT/'tools/prepare_deko_guest_gc.py',
        ROOT/'tools/check_deko_guest_gc.py',ROOT/'tools/deko_guest_gc_test.cpp',ROOT/'tools/check_deko_specialization.py',
        ROOT/'tools/build_deko_format_overlay.py',ROOT/'tools/deko_overlay_test.cpp',ROOT/'tools/deko_gpu_policy_test.cpp',
        ROOT/'tools/deko_capture_upload_test.cpp',ROOT/'tools/deko_xma_field_test.cpp',ROOT/'tools/build_deko_texture_overlay.py',
        ROOT/'tools/prepare_deko_xma.py', ROOT/'native/gpu_workload.cpp', ROOT/'tools/deko_command_test.cpp',
        ROOT/'cmake/switch_diagnostics.cmake', ROOT/'native/profile_window.h',
        ROOT/'tools/prepare_deko_guest_dsp.py', ROOT/'tools/deko_guest_dsp_test.cpp', ROOT/'tools/build_deko_query_overlay.py',
        ROOT/'tools/native_pixel_test.cpp',ROOT/'native/pixel_specialization.cpp',ROOT/'native/pixel_specialization.h']
    if ultimate:
        sources.extend([ROOT/'tools/prepare_deko_ultimate_backend.py',ROOT/'tools/prepare_ultimate_codegen.py',
            ROOT/'tools/prepare_ultimate_sdk.py',ROOT/'cmake/ultimate_sdk.cmake',ROOT/'tools/build_deko_game.ps1',
            ROOT/'tools/prepare_native_performance.py',ROOT/'cmake/native_switch_performance.cmake',
            ROOT/'native/deko3d/shaders/resolve_copy.frag',ROOT/'config/deko_observed_ps.json',
            ROOT/'tools/build_deko_spec_v4.py',ROOT/'tools/pack_zstd_dksh.cpp',ROOT/'tools/zstd_dksh_cache_test.cpp',
            ROOT/'tools/deko_port_menu_test.cpp',ROOT/'native/fps_overlay.h',ROOT/'native/fps_overlay.cpp',
            ROOT/'native/deko3d/icon.jpg'])
    for path in sources:source_hashes[str(path.relative_to(ROOT))]=sha(path)
    generated={str(p.relative_to(build)):sha(p) for folder in (build/'native-deko',build/'deko-game-plume/generated',build/'deko-guest-gc',build/'deko-xma',build/'deko-guest-dsp')
        for p in folder.rglob('*') if p.is_file()}
    if ultimate:
        generated.update({str(p.relative_to(build)):sha(p) for p in (build/'ultimate-sdk').rglob('*') if p.is_file()})
        generated['ultimate-codegen/codegen.json']=sha(codegen)
        for name in ('function_dispatcher.cpp','performance-adapter.json'):
            path=build/'native-switch'/name
            generated[str(path.relative_to(build))]=sha(path)
    lock=json.loads((ROOT/'config/deko3d-sources.json').read_text(encoding='utf-8'))
    for part in ('sa2','nfsmw','renut','spirv_cross'):
        ref=lock[part];assert run(['git','-C',ROOT/ref['path'],'rev-parse','HEAD'])==ref['commit']
        run(['git','-C',ROOT/ref['path'],'diff','--quiet','HEAD'])
    if ultimate:
        audio_test='Ultimate SDK XMA decoder, context and Xbox kernel XMA objects verified in link map'
    else:
        context=(ROOT/'sources/sa2-nx/sdk/include/rex/audio/xma/context.h').read_text(encoding='utf-8')
        layout=context[context.index('struct XMA_CONTEXT_DATA {'):context.index('static_assert_size(XMA_CONTEXT_DATA')]
        (output/'xma_layout.inc').write_text(layout,encoding='utf-8')
        field_exe=output/'xma_field_test.exe'
        run(['F:/msys2/mingw64/bin/g++.exe','-std=c++23','-O2','-fno-strict-aliasing','-Inative/deko3d','-I'+str(output),
             ROOT/'tools/deko_xma_field_test.cpp','-o',field_exe])
        audio_test=run([field_exe])
    commands=(build/'deko-game-plume/generated/plume_deko3d_commands.cpp').read_text(encoding='utf-8')
    if ultimate:
        plume_all='\n'.join(p.read_text(encoding='utf-8') for p in (build/'deko-game-plume/generated').glob('*.cpp'))
        command_test='Ultimate Plume Port 757; release backend, cachedCommands, compileRecheck and archive ABI checked in linked executable'
        for option in ('sameTargetsKept','leanBarrierSkip','trackedImageInvalidate','trackedTargetWait','trackedReadWait',
                       'cachedCommands','blendWordsNeeded','srgbRegisterKept','preciseStencilWrite','vtxStateChecked','vtxSlotBound',
                       'asyncVariants','swapchainCompression','compileLendDrawOnly','compileRecheck'):
            assert option in plume_all, 'missing Plume option ' + option
    else:
        methods=[]
        for name in ('setPrimitiveRestart','flushDescriptorInvalidate'):
            start=commands.index('    void Deko3DCommandList::'+name+'(')
            end=commands.index('\n    }',start)+len('\n    }')
            methods.append(commands[start:end])
        (output/'command_adapters.inc').write_text('\n'.join(methods),encoding='utf-8')
        command_exe=output/'deko_command_test.exe'
        run(['F:/msys2/mingw64/bin/g++.exe','-std=c++23','-O2','-Wall','-Werror','-I'+str(output),
             ROOT/'tools/deko_command_test.cpp','-o',command_exe])
        command_test=run([command_exe])
        assert 'restartKnown = false;' in commands and 'setPrimitiveRestart(strip, restart);' in commands
    dsp_dir=build/'deko-guest-dsp'
    pch=(ROOT/'out/disc-audit/generated/default/eot_disc_audit_pch.h').read_text(encoding='utf-8')
    begin=pch.index('#if REX_PLATFORM_WIN32')
    (output/'guest-memory-macros.inc').write_text(pch[begin:pch.index('#define REX_MEMORY_SIZE',begin)],encoding='utf-8')
    dsp_exe=output/'dsp_test.exe'
    run(['C:/Program Files/LLVM/bin/clang++.exe','-std=c++23','-O2','-ffp-contract=off','-fno-strict-aliasing',
         '-Isources/sa2-nx/sdk/include','-Isources/sa2-nx/sdk/thirdparty/simde','-I'+str(output),'-I'+str(dsp_dir),
         ROOT/'tools/deko_guest_dsp_test.cpp','-o',dsp_exe])
    dsp_test=run([dsp_exe])
    assert 'PASS: 600 bit-identical DSP cases' in dsp_test
    port_menu_test=None
    if ultimate:
        pm_exe=output/'port_menu_test.exe'
        pm_toml=output/'test_port_menu.toml'
        run(['F:/msys2/mingw64/bin/g++.exe','-std=c++20','-O2','-Wall','-Werror',
             '-Inative/deko3d',ROOT/'tools/deko_port_menu_test.cpp','-o',pm_exe])
        port_menu_test=run([pm_exe,pm_toml])
        assert port_menu_test.startswith('PASS:')
        import tomllib
        parsed_pm=tomllib.loads(pm_toml.read_text(encoding='utf-8'))
        assert parsed_pm['eot_resolution']=='540p' and parsed_pm['eot_fps_limit']==60
        assert parsed_pm['eot_port_menu_combo']=='lr_minus' and parsed_pm['masseffect_io_window_kb']==1024
        assert parsed_pm['audio_xma_kick_wake_idle_only'] is True
        assert parsed_pm['kernel_handle_lookup_striped'] is True
        assert parsed_pm['kernel_critsec_direct_futex'] is True
        assert parsed_pm['input_p1']=={'a':'B'}
        rt_src=(build/'native-deko/render_thread.cpp').read_text(encoding='utf-8')
        assert 'kIdleSpins = 64;' in rt_src and 'kSortFillMs = 0.0;' in rt_src and 'std::stable_sort' not in rt_src
        dr_src=(build/'native-deko/draw.cpp').read_text(encoding='utf-8')
        assert 'kReplayMemoSets = 64;' in dr_src and 'u8 swapped[256 * 16]' in dr_src
        assert b'audio_xma_kick_wake_idle_only = true' in nro_data and b'eot_port_menu_combo = "lr_minus"' in nro_data
        assert b'kernel_handle_lookup_striped = true' in nro_data and b'kernel_critsec_direct_futex = true' in nro_data
        assert b'eot_switch_fps_counter = false' in nro_data
        assert b'eot_deko_live_v4_p757.bdkc' in nro_data
    assert b'switch_profile_stacks = false' in nro_data and b'eot_record = false' in nro_data
    for label in ('Deko3DSetSharedWords(', 'EotSwitchPerfSceneReady'):
        assert label in symbols
    (output/'symbols.txt').write_text(symbols,encoding='utf-8')
    (output/'guest-gc-aarch64.asm').write_text(asm,encoding='utf-8')
    report=dict(result='PASS',version=version,artifacts=artifacts,archive=receipt,extra_outputs=corpus,
        present_shader=check_present_shader(build,output,ultimate=ultimate),capture_upload=check_capture_upload(build,output),
        specialization=specialization,guest_gc=gc,format_overlay=overlay,overlay_test=overlay_test,pixel_format_test=format_test,
        texture_overlay=textures,texture_test=tex_test,xma_fields=audio_test,deko_driver='release',command_test=command_test,
        query_overlay=queries,query_test=query_test,
        dsp=dict(test=dsp_test,mono_old_bytes=prev_dsp_size,mono_new_bytes=dsp[1],
                 stereo_old_bytes=prev_stereo_size,stereo_new_bytes=dsp_stereo[1]),
        port_menu_test=port_menu_test,
        ultimate_sources=ultimate_sources,draw_resolve_shader=draw_resolve_shader,spec_v4=spec_v4,
        cpp_archive=reader,host_tests=helpers,python_tests=tests,preserved=preserved,sources=source_hashes,
        generated=generated,linked_game_renderer='deko3d',console_gameplay_validated=False,image_parity_proven=False,
        stock_720p_fps_measured=False,base_hardware_test='out/reports/deko-device-002/analysis.json')
    (output/'validation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:report[k] for k in ('result','version','artifacts','extra_outputs','cpp_archive','console_gameplay_validated')},indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--ultimate',action='store_true')
    main(parser.parse_args().ultimate)
