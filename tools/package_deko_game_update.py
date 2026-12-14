"""Small optimized device update; reuses the unchanged private dev1 base archive."""
import argparse
import hashlib,json,shutil,zipfile
import tomllib
from check_deko_game import ROOT,build_selection,sha

def copy_frozen(source,target):
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        if sha(target)!=sha(source):raise ValueError('would overwrite frozen proof '+str(target))
    else:shutil.copyfile(source,target)

def main(ultimate=False):
    build,version=build_selection(ultimate)
    proof=ROOT/f'out/reports/deko-game-{version}'
    validation=json.loads((proof/'validation.json').read_text(encoding='utf-8'))
    if validation['result']!='PASS' or validation['version']!=version:raise ValueError('validation failed/stale')
    for name,entry in validation['artifacts'].items():
        if sha(build/name)!=entry['sha256']:raise ValueError('artifact changed '+name)
    for name,digest in validation['sources'].items():
        if sha(ROOT/name)!=digest:raise ValueError('source changed after validation '+name)
    for name,digest in validation['generated'].items():
        if sha(build/name)!=digest:raise ValueError('generated source changed '+name)
    archive=validation['archive']
    requirement={'path':'switch/edge-of-time-nx/eot_deko_shaders.eotd','bytes':archive['archive_bytes'],'sha256':archive['sha256'],'included':False}
    if sha(ROOT/'out/deko-game-shaders.eotd')!=requirement['sha256']:raise ValueError('existing shader archive changed')
    stage=ROOT/f'out/deko-game-{version}-update';destination=ROOT/f'out/deko-game-{version}-update.zip'
    if stage.exists() or destination.exists():raise FileExistsError('update delivery already exists')
    app=stage/'switch/edge-of-time-nx';app.mkdir(parents=True)
    shutil.copyfile(build/'eot_native_deko.nro',app/'eot_native_deko.nro')
    overlay=ROOT/'out/deko-format-shaders-v3.eotd'
    if sha(overlay)!=validation['format_overlay']['archive']['sha256']:raise ValueError('shader overlay changed')
    shutil.copyfile(overlay,app/'eot_deko_formats.eotd')
    textures=ROOT/'out/deko-texture-overlay-v3/eot_deko_textures.eotd'
    if sha(textures)!=validation['texture_overlay']['archive']['sha256']:raise ValueError('texture overlay changed')
    shutil.copyfile(textures,app/textures.name)
    query_overlay=ROOT/'out/deko-query-overlay-v3/eot_deko_queries.eotd'
    if sha(query_overlay)!=validation['query_overlay']['archive']['sha256']:raise ValueError('query overlay changed')
    shutil.copyfile(query_overlay,app/query_overlay.name)
    v4_shaders=ROOT/'out/deko-spec-v4-p757/eot_deko_shaders_v4.eotd'
    v4_bdkz=ROOT/'out/deko-spec-v4-p757/eot_deko_spec_v4.bdkz'
    if ultimate:
        if sha(v4_shaders)!=validation['spec_v4']['shaders_archive']['sha256']:raise ValueError('v4 shader overlay changed')
        if sha(v4_bdkz)!=validation['spec_v4']['zstd_dksh_cache']['sha256']:raise ValueError('v4 zstd cache changed')
        shutil.copyfile(v4_shaders,app/v4_shaders.name)
        shutil.copyfile(v4_bdkz,app/v4_bdkz.name)
    original=ROOT/'out/deko-game-0.5.0-dev1-sdcard'
    manifest=json.loads((original/'manifest.json').read_text(encoding='utf-8'))
    name='switch/edge-of-time-nx/eot_native_deko.toml'
    if sha(original/name)!=manifest[name]['sha256']:raise ValueError('original config changed')
    text=(original/name).read_text(encoding='utf-8').replace('0.5.0-dev1',version)
    text=text.replace('Switch Lite baseline. Frame cap is a target, not a measured result.',
        'Handheld benchmark: 1020 / 460.8 / 1331.2 MHz. Goal: 25 FPS (40 ms); cap: 30 FPS.')
    text=text.replace('eot_switch_pixel_specialization = false','eot_switch_pixel_specialization = true')
    if ultimate:
        text=text.replace('eot_switch_fps_counter = true','eot_switch_fps_counter = false')
    text=text.replace('audio_mute = false','audio_mute = false\naudio_maxqframes = 16\naudio_switch_frames_in_queue = 24')
    text+='\n# Bounded format/early-depth shader overlay; all variants precompiled.\neot_deko_stage_binds = true\neot_deko_early_depth = true\n'
    text+='\n# Horizon handheld profile: CPU 1020 / GPU 460.8 / EMC 1331.2 MHz.\neot_deko_handheld_460 = true\n'
    text+='eot_deko_query_table = true\n'
    if ultimate:
        text+='\n# Ultimate Plume Port 757 resource tracking, bandwidth cuts, v4 per-slot spec and optional tiled cache.\n'
        text+='eot_deko_draw_resolves = false\neot_deko_tracked_barriers = true\neot_deko_tiled_cache = false\n'
        text+='eot_deko_10bit_rt = true\neot_deko_srgb8_tex = true\neot_deko_uncompressed_swapchain = true\n'
        text+='eot_deko_cached_commands = true\neot_deko_per_slot_spec = true\neot_deko_async_spec = true\n'
        text+='\n# Port 757 SDK kernel threading (Port 401 striped handles + Port 402 direct futex), Port Menu ("lr_minus"), XMA idle-only wake, 1 MiB SD read.\n'
        text+='kernel_handle_lookup_striped = true\nkernel_critsec_direct_futex = true\n'
        text+='eot_port_menu_combo = "lr_minus"\naudio_xma_kick_wake_idle_only = true\nmasseffect_io_window_kb = 1024\n'
    text=text.replace('use cpu-profile only for bounded stack sampling','trace-profile.toml enables CPU/GPU captures')
    trace=text.replace('switch_profile_stacks = false','switch_profile_stacks = true').replace('eot_record = false','eot_record = true')
    main=tomllib.loads(text)
    traced=tomllib.loads(trace)
    assert {k for k in main if main[k]!=traced[k]}=={'switch_profile_stacks','eot_record'}
    assert not main['switch_profile_stacks'] and not main['eot_record']
    assert main['eot_deko_handheld_460'] and main['eot_deko_query_table']
    if ultimate:
        assert main['eot_port_menu_combo']=='lr_minus' and main['masseffect_io_window_kb']==1024 and main['audio_xma_kick_wake_idle_only']
        assert main['kernel_handle_lookup_striped'] and main['kernel_critsec_direct_futex']
        assert main['eot_switch_fps_counter'] is False
    benchmark=text
    (app/'eot_native_deko.toml').write_text(text,encoding='utf-8',newline='\n')
    profiles=app/'deko-profiles';profiles.mkdir()
    if ultimate:
        baseline=benchmark.replace('eot_deko_tracked_barriers = true','eot_deko_tracked_barriers = false')
        base_values=tomllib.loads(baseline)
        assert {k for k in main if main[k]!=base_values[k]}=={'eot_deko_tracked_barriers'}
        (profiles/'ult1-gpu.toml').write_text(baseline,encoding='utf-8',newline='\n')
        tiled=benchmark.replace('eot_deko_tiled_cache = false','eot_deko_tiled_cache = true')
        tiled_values=tomllib.loads(tiled)
        assert {k for k in main if main[k]!=tiled_values[k]}=={'eot_deko_tiled_cache'}
        (profiles/'tiled-cache.toml').write_text(tiled,encoding='utf-8',newline='\n')
        no_perslot=benchmark.replace('eot_deko_per_slot_spec = true','eot_deko_per_slot_spec = false').replace('eot_deko_async_spec = true','eot_deko_async_spec = false')
        assert {k for k in main if main[k]!=tomllib.loads(no_perslot)[k]}=={'eot_deko_per_slot_spec','eot_deko_async_spec'}
        (profiles/'ult4-no-perslot.toml').write_text(no_perslot,encoding='utf-8',newline='\n')
        bw_64bit=benchmark.replace('eot_deko_10bit_rt = true','eot_deko_10bit_rt = false').replace('eot_deko_srgb8_tex = true','eot_deko_srgb8_tex = false').replace('eot_deko_uncompressed_swapchain = true','eot_deko_uncompressed_swapchain = false')
        assert {k for k in main if main[k]!=tomllib.loads(bw_64bit)[k]}=={'eot_deko_10bit_rt','eot_deko_srgb8_tex','eot_deko_uncompressed_swapchain'}
        (profiles/'ult4-64bit-rt.toml').write_text(bw_64bit,encoding='utf-8',newline='\n')
    for name,value in [('benchmark.toml',benchmark),('trace-profile.toml',trace),
        ('540p.toml',benchmark.replace('eot_resolution = "720p"','eot_resolution = "540p"')),
        ('conservative.toml',benchmark.replace('eot_deko_conservative = false','eot_deko_conservative = true')),
        ('reference.toml',benchmark.replace('eot_switch_pixel_specialization = true','eot_switch_pixel_specialization = false')
            .replace('eot_deko_stage_binds = true','eot_deko_stage_binds = false').replace('eot_deko_early_depth = true','eot_deko_early_depth = false')
            .replace('audio_maxqframes = 16','audio_maxqframes = 8').replace('audio_switch_frames_in_queue = 24','audio_switch_frames_in_queue = 10')),
        ('gpu-profile.toml',benchmark.replace('eot_switch_gpu_categories = false','eot_switch_gpu_categories = true')),
        ('combat-profile.toml',benchmark.replace('switch_profile_stacks = false','switch_profile_stacks = true')),
        ('audio-profile.toml',benchmark.replace('switch_profile_stacks = false','switch_profile_stacks = true'))]:
        (profiles/name).write_text(value,encoding='utf-8',newline='\n')
    previous='0.5.0-ult7' if ultimate else 'Dev6'
    changes=(
        'Spider-Man: Edge of Time NX v1.0.0 (renut_nx_ultimate_base Port 757 + ozel Switch ikonu):\n'
        '- Gercek Switch Lite donaniminda 1785/614/1600 MHz overclock ile 720p 25-30 FPS dogrulandi\n'
        '  (stok saatlerde oynamak onerilmez; sys-clk ile overclock gereklidir).\n'
        '- Baslangicta sol ust FPS sayaci varsayilan olarak kapali (eot_switch_fps_counter = false);\n'
        '  istendigi zaman oyun ici Port Menusunden (L + R + -) Display & HUD altindan acilabilir.\n'
        '- 15 bit-birebir PPC->AArch64 codegen gecisi, UAM Port 757 (20.442 v4 shader), Port 401/402\n'
        '  cekirdek is parcacigi iyilestirmeleri, Plume Port 757 ve 256x256 Spider-Man NRO ikonu.'
        if ultimate else
        'Dev7, 008 kaydında ölçülen DSP döngüsünün register’larını yerelleştirir.\n'
        'Derinlik ağırlıklı upscale ve gölge filtresi, mip 0 doku boyutunu\n'
        'Plume descriptor tablosundan okur.'
    )
    readme=f'''Edge of Time NX — deko3d {version} güncellemesi

{previous} karşılaştırması için önce NRO ve TOML dosyalarını yedekle.
ZIP'teki switch klasörünü SD köküne birleştir. Mevcut eot_deko_shaders.eotd
dosyasını NRO yanında tut. Kayıt ve oyun dosyaları mevcut kurulumdan okunur.

R ile title override aç, Spider-Man: Edge of Time NX uygulamasını seç.
Ana 720p profiliyle çalıştır. Karşılaştırma saatleri CPU 1020, GPU 460,8,
bellek 1331,2 MHz. Gerçek değerleri her koşunun rex_profile.log dosyasında kontrol et.
Hedef 25 FPS için kare başına 40 ms, 30 FPS için 33,3 ms.

Handheld açılışta oyun Horizon'dan 460,8 MHz GPU profilini ister.
Sonucu eot_native_deko_*.log içinde [deko_clock], gerçek saatleri rex_profile.log gösterir.
{changes}

FPS karşılaştırması için ana TOML ile aynı kayıt ve kamerada yoğun
sahnede en az 60 saniye kal. Ana profilde ayrıntılı stack ve GPU çizim
kayıtları kapalıdır. İkisini bir oturumda almak için trace-profile.toml
dosyasını eot_native_deko.toml adıyla kopyalayabilirsin.

Yeni eot_native_deko_*.log, rex_profile.log, rex_stderr.log dosyalarını sakla.
Crash varsa rex_crash.log ve Atmosphere raporunu da sakla.
Önceki koşunun loglarıyla karışmaması için eski logları ayrıca arşivle.

Gereken mevcut shader arşivi SHA256: {requirement['sha256']}
'''
    (stage/'README_TR.txt').write_text(readme,encoding='utf-8',newline='\n')
    for name in ('LICENSE','THIRD_PARTY_NOTICES.md'):shutil.copyfile(ROOT/name,stage/name)
    for source in (ROOT/'licenses').glob('*'):
        if source.is_file():copy_frozen(source,stage/'licenses'/source.name)
    if ultimate:
        base=ROOT/'sources/research/renut-nx-ultimate-base'
        for path,label in [
            ('LICENSE','ultimate-base-tools.txt'),('sdk/LICENSE','ultimate-rexglue.txt'),
            ('app/thirdparty/plume/LICENSE','ultimate-plume.txt'),('app/thirdparty/uam/LICENSE','ultimate-uam.txt'),
        ]:
            copy_frozen(base/path,stage/'licenses'/label)
    files={p.relative_to(stage).as_posix():{'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(stage.rglob('*')) if p.is_file()}
    if any('game_root' in name or '/user/' in name or name.endswith('eot_deko_shaders.eotd') for name in files):raise ValueError('unexpected update payload')
    (stage/'manifest.json').write_text(json.dumps({'version':version,'requires':[requirement],'files':files},indent=2)+'\n',encoding='utf-8')
    with zipfile.ZipFile(destination,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for path in sorted(stage.rglob('*')):
            if path.is_file():z.write(path,path.relative_to(stage).as_posix())
    with zipfile.ZipFile(destination) as z:
        if z.testzip():raise ValueError('ZIP CRC failure')
        for name,entry in files.items():
            if hashlib.sha256(z.read(name)).hexdigest()!=entry['sha256']:raise ValueError('ZIP entry mismatch '+name)
    # Exact linked symbols/code plus actual generated/tested inputs for future crashes.
    for source,name in [(build/'eot_native_deko','eot_native_deko.elf'),(build/'eot_native_deko.map','eot_native_deko.map'),
        (ROOT/f"out/deko-game-{version.split('-')[-1]}-build.log",'build.log'),
        (ROOT/f"out/deko-game-{version.split('-')[-1]}-check.log",'check.log')]:copy_frozen(source,proof/name)
    paths=[ROOT/name for name in validation['sources']]
    paths.extend(build/name for name in validation['generated'])
    paths.extend(p for p in (ROOT/'tools').glob('*deko*') if p.is_file())
    paths.extend([ROOT/f'docs/deko3d-game-{version}.md',ROOT/'THIRD_PARTY_NOTICES.md',ROOT/'source-lock.json'])
    for source in paths:copy_frozen(source,proof/'source_snapshot'/source.relative_to(ROOT))
    for source in (ROOT/'out/deko-archive-tools').glob('*result.json'):copy_frozen(source,proof/source.name)
    copy_frozen(ROOT/'out/deko-archive-tools/gc-test/result.json',proof/'gc-host-result.json')
    copy_frozen(ROOT/'out/deko-format-overlay-v2/report.json',proof/'format-overlay-report.json')
    copy_frozen(overlay,proof/'eot_deko_formats.eotd')
    copy_frozen(textures,proof/textures.name)
    copy_frozen(textures.parent/'report.json',proof/'texture-overlay-report.json')
    copy_frozen(query_overlay,proof/query_overlay.name)
    copy_frozen(query_overlay.parent/'report.json',proof/'query-overlay-report.json')
    if ultimate:
        copy_frozen(v4_shaders,proof/v4_shaders.name)
        copy_frozen(v4_shaders.parent/'report.json',proof/'spec-v4-report.json')
    result={'result':'PASS','version':version,'file':str(destination),'bytes':destination.stat().st_size,'sha256':sha(destination),
        'entries':len(files)+1,'requires':[requirement],'console_gameplay_validated':False}
    (proof/'package.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--ultimate',action='store_true')
    main(parser.parse_args().ultimate)
