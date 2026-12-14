import collections,csv,hashlib,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1];DEST=ROOT/'out/SpiderMan_FBX';SRC=ROOT/'out/character-export/decoded'
source=json.loads((SRC/'manifest.json').read_text());audit=json.loads((DEST/'validation-full.json').read_text());poses=json.loads((DEST/'validation.json').read_text())
assert audit['status']=='PASS' and len(audit['files'])==868
rows=[]
for c in source['clips']:
 if c['status']!='decoded_skeletal':continue
 rows.append({'category':c['category'],'file':'Animations/'+c['category']+'/'+pathlib.Path(c['file']).stem+'.fbx','original_name':c['name'],'duration_seconds':c['duration'],'sample_fps':round(c['sample_hz'],5),'frames':c['frames'],'additive_delta':c['additive'],'source_package':c['package'],'crc':c['crc'],'unconverted_morph_channels':c['morphs']})
for entry in json.loads((DEST/'Animations/Extras/manifest.json').read_text()):
 rows.append({'category':'Extras','file':entry['fbx'].replace('\\','/'),'original_name':entry['name'],'duration_seconds':entry['duration'],'sample_fps':30,'frames':entry['frames'],'additive_delta':False,'source_package':entry['source'],'crc':'','unconverted_morph_channels':0})
assert len(rows)==866
with (DEST/'Animation_List.csv').open('w',newline='',encoding='utf-8-sig') as f:
 writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
manifest={'game':'Spider-Man: Edge of Time, Xbox 360','source_directory':'assets/game_root/Data','packages_scanned':len(source['packages']),'models':source['models'],'body_animation_count':864,'auxiliary_animation_count':2,'categories':dict(collections.Counter(c['category'] for c in rows)),'textures':json.loads((DEST/'Textures/manifest.json').read_text()),'limitations':['Only skeletal channels are converted. Morph weights and game shader animation/effects are not converted.','Separate cutscene actor displacement and camera FOV are not baked.','Additive_Deltas contains local pose deltas, not standalone complete motions.'],'tools':{'PKZLib':'https://github.com/goliathret/PKZLib/tree/d5bfecd4ba2bb7c86e99b8704bc8289c13f54b91','GLB_exporter_adapted_from':'https://github.com/goliathret/pkzgui/blob/5dfcf2814cb7307967e2b6e610f638fb4ced33d8/src/model/gltf_export.cpp','Blender':'3.4.1'},'animations':rows,'all_fbx_binary_validated':True,'sampled_pose_max_error_metres':max(c['max_bone_position_error_m'] for c in poses['clips'])}
(DEST/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
readme='''SPIDER-MAN: EDGE OF TIME — FBX ÇIKARIMI

İki standart karakter modeli, 102 kemikli ortak iskeletleri ve kaplamaları:
  SpiderMan/SpiderMan.fbx
  SpiderMan2099/SpiderMan2099.fbx

ANİMASYONLAR — 866 FBX
  Animations/SpiderMan: 343 klip
  Animations/SpiderMan2099: 281 klip
  Animations/Shared: iki karakterle de kullanılabilen 217 ortak klip
  Animations/Additive_Deltas: 23 ek animasyon katmanı
  Animations/Extras: eldeki maskenin hareketi ve bir ara sahne kamera iskeleti

Animation_List.csv: klip adları, süreler, kaynak paketler ve dosya yolları.
Dosya sonundaki kimlikler, aynı kısa ada sahip hareketleri ayırt eder.
Oyundaki tekrar kopyalar bir kez çıkarılmıştır. 230 paket taranmıştır.

KULLANIM
Önce karakterin FBX modelini aç veya içe aktar. Sonra bir animasyon FBX'ini
aynı 102 kemikli iskeletle eşleştir. Shared klipleri her iki model kullanır.
Blender için SpiderMan_Models.blend dosyasında iki model ve materyalleri hazır.
2099 modeli başlangıçta gizlidir; Outliner'dan görünürlüğünü açabilirsin.
Textures klasörünü FBX'lerle aynı klasör düzeninde tut.

Additive_Deltas dosyaları eğilme, yön ve hasar gibi ek katmanlardır.
Bunları uygun ana hareketin üzerine additive/layer olarak uygula.
Tek başlarına koşma/yürüme gibi tamamlanmış hareketler değildir.
Extras kamera dosyası kamera düğümü yerine kaynak kamera iskeletini içerir.

AKTARIMIN KAPSAMI
FBX'lerde kemik hareketleri ve skin ağırlıkları korunmuştur. Ayrı morph
kanalları, oyunun shader efektleri, ara sahne aktörünün ayrıca uygulanan
dünya hareketi ve kamera FOV değerleri FBX'e dönüştürülmemiştir.
Bu yüzden bunlar bütün görsel efektleri içeren birebir ara sahne sahneleri
değil, karakterlerin iskelet animasyonlarıdır.
2099'un kanat ve efekt yüzeyleri Blender dosyasında gizli yardımcı parçalar
olarak korunur; ana FBX normal görünümdeki gövdeyi içerir.

KAPLAMALAR
23 orijinal kaplama PNG'ye çıkarılmıştır. Xbox'ın DXT5nm normal haritaları
için ayrıca 5 standart OpenGL normal PNG'si hazırlanmıştır; materyaller
bunları kullanır. Orijinal kanallar da korunur. Oyun shader'larının özel
parlama/maske davranışları standart materyalde birebir yeniden kurulmaz.

DOĞRULAMA
868 FBX'in tamamı tekrar okunup kemik sayıları, animasyon yapıları ve
sayısal anahtarları kontrol edilmiştir. İki model yeniden içe aktarılmış;
kaplama yolları, üçgen/vertex sayıları ve skin ağırlıkları doğrulanmıştır.
Altı örnek klibin kaynak ve FBX kemik konumları karşılaştırılmıştır.
validation.json ve validation-full.json ayrıntılı sonuçları içerir.
'''
(DEST/'README_TR.txt').write_text(readme,encoding='utf-8-sig')
# Drop only our own redundant progress receipts and Blender backup.
for name in ['SpiderMan_Models.blend1','fbx-export-progress.json','fbx-export-progress-0.json','fbx-export-progress-1.json','fbx-export-progress-2.json']:
 p=DEST/name
 assert p.resolve().parent==DEST.resolve()
 if p.exists():p.unlink()
print(json.dumps({'folder':str(DEST),'fbx':len(audit['files']),'body_clips':864,'auxiliary_clips':2,'bytes':sum(p.stat().st_size for p in DEST.rglob('*') if p.is_file())},indent=2))
