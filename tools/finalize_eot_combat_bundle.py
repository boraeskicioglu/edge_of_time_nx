"""Write the delivery index after both embedded combat FBXs pass validation."""
import hashlib,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1];DEST=ROOT/'out/SpiderMan_Combat_FBX'
selection=json.loads((DEST/'selection.json').read_text());files=[]
for character in ('SpiderMan','SpiderMan2099'):
    proof=json.loads((DEST/(character+'_validation.json')).read_text())
    path=DEST/proof['file']
    assert proof['status']=='PASS' and proof['takes']==selection['characters'][character]
    assert hashlib.sha256(path.read_bytes()).hexdigest()==proof['sha256']
    files.append(proof)
manifest={'status':'PASS','files':files,'shared_combat_clips':selection['shared_clips'],'unique_selected_clips':selection['unique_clips'],'groups':selection['groups'],'content':'Each FBX embeds one character mesh, its 102-bone skin, combat animation takes and two PNG textures.','additive_layers':'Takes prefixed ADD_ are additive pose layers relative to the character bind pose.'}
(DEST/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
readme='''SPIDER-MAN: EDGE OF TIME — MODELE GÖMÜLÜ DÖVÜŞ ANİMASYONLARI

SpiderMan_Combat.fbx: Spider-Man modeli + 313 dövüş klibi.
SpiderMan2099_Combat.fbx: Spider-Man 2099 modeli + 292 dövüş klibi.

İki FBX'in her biri kendi 102 kemikli modelini, skin ağırlıklarını,
materyallerini, kaplamalarını ve ayrı animasyon kliplerini içerir.
Kaplamalar dosyaya gömülüdür; iki FBX'i tek başına taşıyabilirsin.

KAPSAM
Yerde ve havada kombolar, güçlü/özel saldırılar, ağ saldırıları,
nesne/düşman tutma ve fırlatma, tutulma tepkileri, hasar alma,
sersemleme, savunma/kaçınma ve boss dövüşü tepkileri seçilmiştir.
Dövüş duruşları ve hareket geçişleri de ilgili setlere eklenmiştir.
104 ortak dövüş klibi iki karakterin dosyasında da bulunur.

KULLANIM
FBX'i animasyonlar açık olarak içe aktar. Her hareket dosya içinde ayrı
bir animasyon klibidir (take/action); tüm hareketler tek sırada birleşmez.
Blender'da rig'i seçip Action Editor'dan klipler arasında geçebilirsin.
Tam oyun içi adlar ve klip listesi Combat_Animation_List.csv dosyasındadır.
Kısa klip adlarının sonundaki kimlikler benzer hareketleri ayırt eder.

ADD_ ÖNEKİ
Spider-Man dosyasında 7, 2099 dosyasında 6 ek animasyon katmanı vardır.
ADD_ kliplerini uygun ana hareketin üzerine additive/layer olarak uygula;
referans poz olarak modelin bind pose'unu kullan. Bunlar yön/hasar gibi
ek katmanlardır ve tek başına tam bir saldırı hareketi gibi davranmaz.

KONTROL
İki dosya tekrar içe aktarılmıştır. Bütün kliplerin kemik bağlantıları,
zaman damgaları, süreleri ve gömülü kaplamaları doğrulanmıştır.
Farklı kaynak örnekleme hızları korunur; klipler hızlandırılmamıştır.
Örnek yer/hava/ağ saldırıları, tutma, hasar ve ek katman pozları kaynak
kemik hareketleriyle karşılaştırılmıştır. Sonuçlar *_validation.json'dadır.

Önceki çıkarımda olduğu gibi, ayrı morph kanalları ve oyunun özel shader
efektleri standart FBX materyal/animasyon verisine dönüştürülmemiştir.
'''
(DEST/'README_TR.txt').write_text(readme,encoding='utf-8-sig')
print(json.dumps({'status':'PASS','files':[(f['file'],f['takes'],f['bytes']) for f in files]},indent=2))
