"""Private standalone shader/backend A/B package. Never replaces the game."""
from pathlib import Path
import json,shutil,zipfile
from eot_deko_shader_bridge import ROOT,sha
VERSION='0.1.1'

README='''EOT GPU karşılaştırması 0.1.1 — PRIVATE TEST

Bu paket OYUNU AÇMAZ. deko3d geçişinde gerçek EOT shader'larını ve
derleyiciyi doğrular. Mevcut oyun NRO/TOML/save/cache dosyalarını değiştirmez.

1) ZIP içindeki switch klasörünü SD kartın köküne birleştir.
2) Title override (R ile bir oyunu açarak hbmenu) kullan; stock saatlerde dene.
3) EOT deko3d Validation: SHADER 1 / QUERY'de 20-30 saniye bekle.
   X -> TABLE: 20-30 saniye bekle. X -> VERIFY: birkaç saniye bekle.
   A ile SHADER 2'ye geç. X ile QUERY'ye dönüp aynı üç modu dene.
   QUERY gerçek texture sorgusu, TABLE UBO'dan boyutlar, VERIFY GPU karşılaştırması.
   Başarılı VERIFY loguna mismatch=0 yazılır. Fark varsa test durur.
4) NVK NRO kontrol içindir; iki shader'da 20-30 saniye yeterlidir.
   Önceki NVK 60 FPS tavanına yol açan swapchain sırası düzeltildi.
   B: yalnız clear. A: sonraki shader. +: çıkış.
5) Her NRO'nun yanındaki eot-gpu-*.log ve *-stderr.log dosyalarını gönder.
   Görüntü değişikliği veya açılış hatası varsa onu da belirt.

Sol üst FPS gönderilen işlerin hızıdır; görünür kare veya oyun FPS'i değildir.
Görüntü kontrollü renkli texture/sabitlerden gelir; oyun sahnesi bekleme.
Logdaki gpu_ms aynı 720p draw aralığını ölçer; saatler salt okunur kaydedilir.
deko3d ilk deneme için debug kitaplığını kullanır; CPU FPS karşılaştırması
yapılmaz. GPU sonucu da tek başına oyun içi 20 FPS garantisi vermez.
deko3d açılışta 7 shader/varyantın konsol DKSH'sini host ile karşılaştırır.
Bu sürümün GPU hızlanması ve temiz kapanışı henüz cihazda doğrulanmadı.

Her başlatma kendi test logunun üzerine yazar. Oyunun normal logları ayrıdır.
Bu yerel paket oyun shader türevleri içerir; genel dağıtım paketi değildir.
'''

def main():
    folder=ROOT/f'out/reports/deko3d-{VERSION}'
    proof=json.loads((folder/'validation.json').read_text(encoding='utf-8'))
    if proof['result']!='PASS' or proof['game_renderer_integrated'] or proof.get('base_shader_corpus',{}).get('shaders')!=14398:raise ValueError('wrong or incomplete proof')
    if sha(ROOT/'out/deko-library/library-report.json')!=proof['base_shader_corpus']['report_sha256']:raise ValueError('corpus report changed after validation')
    stage=ROOT/f'out/deko3d-validation-{VERSION}-sdcard';stage.mkdir(parents=True,exist_ok=True)
    for backend,entry in proof['artifacts'].items():
        target=stage/f'switch/eot-gpu-{backend}/eot-gpu-{backend}.nro';target.parent.mkdir(parents=True,exist_ok=True)
        source=ROOT/entry['nro']['file']
        if sha(source)!=entry['nro']['sha256']:raise ValueError('unverified NRO '+backend)
        shutil.copyfile(source,target)
        for suffix in ['elf','map']:
            artifact=(ROOT/entry['elf']['file']).with_suffix('.'+suffix)
            shutil.copyfile(artifact,folder/f'{backend}.{suffix}')
    (stage/'README_TR.txt').write_text(README,encoding='utf-8',newline='\n')
    for name in ['LICENSE','THIRD_PARTY_NOTICES.md']:
        shutil.copyfile(ROOT/name,stage/name)
    for name in ['uam.txt','uam-patches.md','MPL-2.0.txt','plume-deko3d.txt','deko3d.txt','spirv-cross.txt','libnx.txt','mesa-MIT.txt','mesa.rst']:
        dest=stage/'licenses'/name;dest.parent.mkdir(exist_ok=True);shutil.copyfile(ROOT/'licenses'/name,dest)
    sources=[ROOT/'config/deko3d-sources.json',ROOT/'docs/native-deko3d-port.md',ROOT/'docs/deko3d-device-001.md',ROOT/'tools/analyze_deko_device_logs.py']
    sources+=list((ROOT/'native/deko3d').rglob('*'))
    sources+=[ROOT/'tools'/name for name in ['eot_deko_shader_bridge.py','check_deko_shader_library.py',
        'prepare_deko_host_shaders.py','prepare_deko_backend.py','prepare_deko_validation.py',
        'build_deko_validation.ps1','deko_shared_abi_test.cpp','deko_validation_host_test.cpp',
        'check_deko_validation.py','package_deko_validation.py']]
    for p in sources:
        if p.is_file():
            target=folder/'source_snapshot'/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
    for name in ['deko-0.1.1-build.log','deko-0.1.1-check.log','deko-0.1.1-backend-build.log','deko-library.log']:
        shutil.copyfile(ROOT/'out'/name,folder/name)
    for source,name in [(ROOT/'out/deko-library/library-report.json','base-shader-library.json'),
        (ROOT/'out/deko-smoke/library-report.json','smoke-shaders.json'),
        (ROOT/'out/deko-host-shaders/report.json','host-shaders.json'),
        (ROOT/'out/deko-tools/tools-receipt.json','host-tools.json')]:
        shutil.copyfile(source,folder/name)
    hardware=ROOT/'out/reports/deko-device-001'
    for source in hardware.rglob('*'):
        if source.is_file():
            target=folder/'hardware-baseline'/source.relative_to(hardware);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
    manifest={'version':VERSION,'private':True,'purpose':'standalone real EOT shader/backend validation; does not boot game',
        'console_validated':False,'game_renderer_integrated':False,
        'files':{str(p.relative_to(stage)).replace('\\','/'):{'bytes':p.stat().st_size,'sha256':sha(p)} for p in stage.rglob('*') if p.is_file() and p.name!='manifest.json'},
        'proof_sha256':sha(folder/'validation.json')}
    (stage/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    target=ROOT/f'out/deko3d-validation-{VERSION}-sdcard.zip'
    with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(stage.rglob('*')):
            if p.is_file():z.write(p,p.relative_to(stage))
    with zipfile.ZipFile(target) as z:
        if z.testzip():raise ValueError('ZIP CRC mismatch')
        for name,entry in manifest['files'].items():
            import hashlib
            if hashlib.sha256(z.read(name)).hexdigest()!=entry['sha256']:raise ValueError('ZIP entry mismatch '+name)
    result={'file':str(target),'bytes':target.stat().st_size,'sha256':sha(target),'entries':len(manifest['files'])+1,'result':'PASS'}
    (folder/'package.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
