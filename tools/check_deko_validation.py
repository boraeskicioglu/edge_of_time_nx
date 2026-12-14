"""Audit actual linked backends and retain reproducible proof, without claiming GPU execution."""
from pathlib import Path
import json,subprocess,hashlib,struct,re
from eot_deko_shader_bridge import ROOT,sha,run

def main():
    out=ROOT/'out/reports/deko3d-0.1.1';out.mkdir(parents=True,exist_ok=True)
    lock=json.loads((ROOT/'config/deko3d-sources.json').read_text(encoding='utf-8'))
    sources={}
    for key in ['sa2','nfsmw','spirv_cross','renut']:
        entry=lock[key];actual=run(['git','-C',ROOT/entry['path'],'rev-parse','HEAD']).strip()
        if actual!=entry['commit']:raise ValueError('source revision changed '+key)
        run(['git','-C',ROOT/entry['path'],'diff','--quiet','HEAD'])
        sources[key]=actual
    nm=Path('F:/msys2/opt/devkitpro/devkitA64/bin/aarch64-none-elf-nm.exe')
    artifacts={}
    for backend,folder,name in [('deko3d','deko-switch','eot-deko-validation'),('nvk','deko-nvk','eot-nvk-validation')]:
        elf=ROOT/f'out/{folder}/{name}.elf';nro=elf.with_suffix('.nro');symbols=run([nm,'-C',elf])
        deko=bool(re.search(r' [Tt] plume::CreateDeko3DInterface\(\)',symbols)) and ' T dkQueueSubmitCommands' in symbols
        nvk=bool(re.search(r' [Tt] plume::CreateVulkanInterface\(\)',symbols))
        if (backend=='deko3d' and (not deko or nvk)) or (backend=='nvk' and (deko or not nvk)):
            raise ValueError('wrong linked backend '+backend)
        if backend=='deko3d' and ' T plume::Deko3DDevice::compileWorker()' not in symbols:raise ValueError('missing UAM worker')
        (out/f'{backend}-symbols.txt').write_text(symbols,encoding='utf-8')
        if nro.read_bytes()[16:20]!=b'NRO0':raise ValueError('invalid NRO '+backend)
        artifacts[backend]={p.suffix[1:]:{'file':str(p.relative_to(ROOT)),'bytes':p.stat().st_size,'sha256':sha(p)} for p in [elf,nro]}
    smoke=json.loads((ROOT/'out/deko-smoke/library-report.json').read_text(encoding='utf-8'))
    helpers=json.loads((ROOT/'out/deko-host-shaders/report.json').read_text(encoding='utf-8'))
    if smoke['passed']!=38 or smoke['failed'] or smoke['warnings'] or helpers['compiled']!=15 or helpers['failed']:
        raise ValueError('shader feasibility failed')
    tests={name:run([ROOT/f'out/deko-tools/{name}.exe']).strip() for name in ['deko_shared_abi_test','deko_validation_host_test']}
    commands=(ROOT/'out/deko-switch/generated/plume_deko3d_commands.cpp').read_text(encoding='utf-8')
    if 'memory[memoryUsed].second - 256' not in commands or 'dkCmdBufBindVtxBuffers(cmd, startSlot + i, extents + i, 1)' not in commands:
        raise ValueError('missing command reservation workaround')
    device=(ROOT/'out/deko-switch/generated/plume_deko3d.cpp').read_text(encoding='utf-8')
    header=(ROOT/'out/deko-switch/generated/plume_deko3d.h').read_text(encoding='utf-8')
    if 'destroyBlock(texSizeBlock)' not in device or 'pthread_join(compileThread, nullptr)' not in device or 'pthread_detach(thread)' in device:
        raise ValueError('missing lifecycle repairs')
    if 'pthread_t compileThread{}' not in header or 'dkMultisampleStateSetLocations' not in device or 'alphaToCoverageDither = false' not in device:
        raise ValueError('missing backend fixes')
    if 'if (Deko3DGetOptions().zcull && (dst->desc.flags & RenderTextureFlag::DEPTH_TARGET)) {' not in commands or 'dkCmdBufSetPrimitiveRestart(cmd, strip, restart)' not in commands:
        raise ValueError('missing conditional Zcull / restart fixes')
    shader_inputs=json.loads((ROOT/'out/deko-validation-input/inputs.json').read_text(encoding='utf-8'))
    if len(shader_inputs)!=7 or any(s['maxwell']['txq'] for s in shader_inputs if s['name'].endswith('_table')):
        raise ValueError('TXQ replacement not compiled away')
    old=json.loads((ROOT/'out/reports/deko3d-0.1.0/validation.json').read_text(encoding='utf-8'))
    for s in old['inputs']:
        now=next(v for v in shader_inputs if v['name']==s['name'])
        if any(now[k]!=s[k] for k in ['source_sha256','dksh_sha256']):raise ValueError('changed baseline shader '+s['name'])
    reference=ROOT/'out/boot-switch/eot_native_boot.nro'
    if sha(reference)!='0c78bf85e70571b70d54af33358f9ff4366b14fd99b317dbccc4782bd05c1dd0':
        raise ValueError('Vulkan 0.4.20 reference changed')
    original=ROOT/'out/reports/native-boot-0.4.20/source_snapshot'
    unchanged=0
    for folder in ['native','cmake','game']:
        for archived in (original/folder).rglob('*'):
            if archived.is_file():
                live=ROOT/archived.relative_to(original)
                if not live.exists() or sha(live)!=sha(archived):raise ValueError('changed Vulkan reference source '+str(live))
                unchanged+=1
    report={'result':'PASS','sources':sources,'artifacts':artifacts,'tests':tests,
        'smoke_shader_count':38,'smoke_variants':smoke['variants'],'helper_shaders':15,
        'helper_warnings':{k:v['log'] for k,v in helpers['shaders'].items() if v['log']},
        'inputs':shader_inputs,
        'conditions':{'render_size':[1280,720],'source_size':[1280,720],'constants':'same logical values; backend-specific sampler ABI',
            'clock_requests':False,'gpu_timer_factor':1.627,'dummy_inputs':True,'deko_library':'debug'},
        'console_execution':False,'image_parity':False,'performance_comparison':None,'game_renderer_integrated':False}
    report['vulkan_reference']={'version':'0.4.20','nro_sha256':sha(reference),'unchanged_source_files':unchanged}
    report['hardware_baseline_analysis_sha256']=sha(ROOT/'out/reports/deko-device-001/analysis.json')
    report['hardware_scope']={'v0.1.0_compiler_3_matches':True,'v0.1.0_deko_shutdown_failed':True,
        'v0.1.1_runtime_tested':False,'candidate_txq_enabled_in_game':False}
    corpus_file=ROOT/'out/deko-library/library-report.json'
    if corpus_file.exists():
        corpus=json.loads(corpus_file.read_text(encoding='utf-8'))
        if corpus['inputs']!=14398 or corpus['passed']!=14398 or corpus['failed'] or corpus['warnings']:
            raise ValueError('full base shader corpus has unresolved results')
        report['base_shader_corpus']={'shaders':14398,'specialization_variants':corpus['variants'],
            'report_sha256':sha(corpus_file),'warnings':0,
            'scope':'default interpolant output; all legacy spec bit combinations in each shader mask; additional full/position/velocity output variants pending'}
    (out/'validation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
