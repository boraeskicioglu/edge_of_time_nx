"""Private first deko3d game bring-up package, kept beside the Vulkan reference."""
from pathlib import Path
import hashlib
import json
import shutil
import zipfile

ROOT=Path(__file__).resolve().parents[1]
VERSION='0.5.0-dev1'


def sha(path):
    value=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):value.update(block)
    return value.hexdigest()


def main():
    proof=ROOT/f'out/reports/deko-game-{VERSION}'
    validation=json.loads((proof/'validation.json').read_text(encoding='utf-8'))
    if validation['result']!='PASS':raise ValueError('deko game validation did not pass')
    for name,entry in validation['artifacts'].items():
        if sha(ROOT/'out/boot-switch'/name)!=entry['sha256']:raise ValueError('game artifact changed: '+name)
    archive=ROOT/'out/deko-game-shaders.eotd'
    if sha(archive)!=validation['archive']['sha256']:raise ValueError('shader archive changed')
    stage=ROOT/f'out/deko-game-{VERSION}-sdcard';stage.mkdir(parents=True,exist_ok=True)
    app=stage/'switch/edge-of-time-nx';app.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(ROOT/'out/boot-switch/eot_native_deko.nro',app/'eot_native_deko.nro')
    shutil.copyfile(archive,app/'eot_deko_shaders.eotd')
    text=(ROOT/'native/eot_native_boot_720p_stock.toml').read_text(encoding='utf-8')
    text=text.replace('0.4.20: 720p baseline','0.5.0-dev1: deko3d 720p bring-up')
    text=text.replace('eot_switch_postprocess_specialization = true','eot_switch_postprocess_specialization = false')
    text=text.replace('eot_switch_pipeline_libraries = true','eot_switch_pipeline_libraries = false')
    text+='\n# deko3d backend flags; conservative profile disables all four for diagnosis.\neot_deko_conservative = false\neot_motion_vectors = false\n'
    (app/'eot_native_deko.toml').write_text(text,encoding='utf-8',newline='\n')
    profiles=app/'deko-profiles';profiles.mkdir(exist_ok=True)
    (profiles/'conservative.toml').write_text(text.replace('eot_deko_conservative = false','eot_deko_conservative = true'),encoding='utf-8',newline='\n')
    (profiles/'540p.toml').write_text(text.replace('eot_resolution = "720p"','eot_resolution = "540p"'),encoding='utf-8',newline='\n')
    readme='''Edge of Time NX — deko3d 0.5.0-dev1, ilk oyun bağlantısı

Bu NRO gerçek recompile edilmiş oyunu deko3d renderer üzerinden başlatmayı
dener. Bağımsız renk/shader testi değildir. Cihazda oyun görüntüsü ve FPS
henüz doğrulanmadı; hız artışı veya 20 FPS garantisi yoktur.

Kurulum
1. switch klasörünü SD köküne birleştir. Yeni dosyalar mevcut
   switch/edge-of-time-nx klasörüne gelir. eot_native_deko.nro ile
   eot_deko_shaders.eotd aynı klasörde bulunmalıdır.
2. Mevcut game_root ve user kayıtlarını koru. Oyun verileri pakette yoktur;
   uygulama eski oyunla aynı klasörde aynı game_root ve user dizinlerini kullanır.
   Vulkan uygulamasının eot_native_boot.nro/TOML dosyaları pakette yoktur.
3. R ile title override açıp "Edge of Time NX - deko3d" uygulamasını seç.
   İlk koşu 720p, stock saatler ve verilen eot_native_deko.toml ile olsun.
4. Açılırsa önce menüde bekle, sonra mevcut kayıtla kısa oyun dene. FPS sayacı
   sol üsttedir. İlk yeni bölgedeki davranışı ve görüntü hatalarını da kaydet.
5. Açılış veya görüntü sorunu varsa deko-profiles/conservative.toml dosyasını
   aynı NRO'nun yanındaki eot_native_deko.toml olarak kopyalayarak dene.
   Bu profil depth compression, Zcull ve birleşik/dar bariyerleri kapatır.
   540p profili isteğe bağlı ikinci çözünürlük karşılaştırmasıdır.

Loglar: yeni eot_native_deko_*.log, rex_stderr.log ve rex_profile.log.
Çökme olursa rex_crash.log ve Atmosphere raporu da yararlıdır.
Önceki koşunun loglarını yeni açılıştan önce sakla. Deko cache klasörü
cache-deko'dur. Shader arşivinin açılış kontrolü yalnız indeksi belleğe alır.

Bu paket yerel cihaz testi içindir. Bilgisayardaki birebir ELF/map ve kaynak
kanıtı out/reports/deko-game-0.5.0-dev1 altında saklanır.
'''
    (stage/'README_TR.txt').write_text(readme,encoding='utf-8',newline='\n')
    for name in ('LICENSE','THIRD_PARTY_NOTICES.md'):shutil.copyfile(ROOT/name,stage/name)
    licenses=stage/'licenses';licenses.mkdir(exist_ok=True)
    for source in (ROOT/'licenses').glob('*'):
        if source.is_file():shutil.copyfile(source,licenses/source.name)
    manifest={str(p.relative_to(stage)).replace('\\','/'):{'bytes':p.stat().st_size,'sha256':sha(p)}
        for p in sorted(stage.rglob('*')) if p.is_file() and p.name!='manifest.json'}
    (stage/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    destination=ROOT/f'out/deko-game-{VERSION}-sdcard.zip'
    if destination.exists():raise FileExistsError('private delivery already exists: '+str(destination))
    with zipfile.ZipFile(destination,'x') as z:
        for path in sorted(stage.rglob('*')):
            if path.is_file():z.write(path,str(path.relative_to(stage)),compress_type=zipfile.ZIP_STORED if path.suffix=='.eotd' else zipfile.ZIP_DEFLATED,compresslevel=6)
    with zipfile.ZipFile(destination) as z:
        if z.testzip():raise ValueError('ZIP CRC failed')
        for name,entry in manifest.items():
            digest=hashlib.sha256()
            with z.open(name) as stream:
                for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
            if digest.hexdigest()!=entry['sha256']:raise ValueError('ZIP entry differs '+name)
    snapshot=proof/'source_snapshot'
    paths=[*(ROOT/'native/deko3d').rglob('*.cpp'),*(ROOT/'native/deko3d').rglob('*.h'),
        *(ROOT/'native/deko3d').rglob('CMakeLists.txt'),ROOT/'cmake/native_deko_boot.cmake',ROOT/'game/CMakeLists.txt',
        ROOT/'native-tools/CMakeLists.txt',ROOT/'config/deko3d-sources.json',ROOT/'source-lock.json',
        ROOT/'docs/deko3d-game-0.5.0-dev1.md',ROOT/'THIRD_PARTY_NOTICES.md']
    paths.extend(p for p in (ROOT/'tools').glob('*deko*') if p.is_file())
    paths.extend(p for p in (ROOT/'out/boot-switch/native-deko').rglob('*') if p.is_file())
    paths.extend(p for p in (ROOT/'out/boot-switch/deko-game-plume/generated').rglob('*') if p.is_file())
    for source in paths:
        target=snapshot/source.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists() and target.read_bytes()!=source.read_bytes():raise ValueError('snapshot would change '+str(target))
        if not target.exists():shutil.copyfile(source,target)
    for source,name in [(ROOT/'out/boot-switch/eot_native_deko','eot_native_deko.elf'),
        (ROOT/'out/boot-switch/eot_native_deko.map','eot_native_deko.map'),
        (ROOT/'out/deko-game-build.log','build.log'),(ROOT/'out/deko-game-check.log','check.log')]:shutil.copyfile(source,proof/name)
    result=dict(result='PASS',file=str(destination),bytes=destination.stat().st_size,sha256=sha(destination),
        entries=len(manifest)+1,console_gameplay_validated=False)
    (proof/'package.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
