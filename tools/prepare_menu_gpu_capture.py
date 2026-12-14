"""Prepare a single-variable menu capture for the verified 0.4.19 NRO.

This packages configuration only; it does not rebuild or replace an NRO.
"""
from pathlib import Path
import hashlib
import json
import tomllib
import zipfile
from analyze_native_gpu import ROOT, put, sha


def main():
    version = "0.4.19"
    delivery = ROOT / f"out/reports/native-boot-{version}"
    receipt = json.loads((delivery / "native-delivery.json").read_text(encoding="utf-8"))
    assert receipt["version"] == version
    nro = delivery / "eot_native_boot.nro"
    assert sha(nro) == receipt["nro_sha256"]
    base_path = delivery / "eot_native_boot.toml"
    base = base_path.read_text(encoding="utf-8")
    assert base.count("eot_record = false") == 1
    capture = base.replace("eot_record = false", "eot_record = true")
    before, after = tomllib.loads(base), tomllib.loads(capture)
    assert {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)} == {"eot_record"}
    # Match Native036's logged settings; do not change shadows while profiling.
    assert before["eot_resolution"] == "720p" and before["eot_render_scale"] == 1.0
    assert before["eot_shadow_map_size"] == 0 and before["eot_msaa"] == 0
    assert before["eot_switch_camera_scale"] == 1.0
    assert before["eot_switch_shader_ubo"] and before["eot_switch_zcull"]
    assert not before["eot_switch_gpu_categories"]
    assert not before["eot_switch_pixel_specialization"] and not before["switch_profile_stacks"]
    assert not before["audio_mute"] and before["eot_switch_fps_counter"]
    # Confirm the shipped binary's actual source snapshot has the consumer.
    snapshots = delivery / "source_snapshot/out/boot-switch/native-switch"
    present = snapshots / "present.cpp"
    draw = snapshots / "draw.cpp"
    timing = snapshots / "gpu_timing.cpp"
    performance = json.loads((delivery / "native-performance-regression.json").read_text(encoding="utf-8"))
    assert performance["nro_sha256"] == receipt["nro_sha256"]
    for path in (present, draw, timing):
        assert path.is_file()
    assert "next_record = s.guest_frames + 120;" in present.read_text(encoding="utf-8")
    assert 'ps={:016x} vs={:016x}' in draw.read_text(encoding="utf-8")
    assert 'st.used >= kQueryCount' in timing.read_text(encoding="utf-8")
    out = ROOT / f"out/menu-gpu-capture-{version}"
    (out / "capture").mkdir(parents=True, exist_ok=True)
    (out / "restore").mkdir(parents=True, exist_ok=True)
    put(out / "capture/eot_native_boot.toml", "# Temporary GPU sampling; restore after the menu test.\n" + capture)
    put(out / "restore/eot_native_boot.toml", base)
    put(out / "README.txt", """0.4.19 ana menu GPU maliyeti testi -- yalniz TOML, yeni NRO yok.

1. Switch'teki mevcut eot_native_boot.toml dosyani bilgisayara yedekle.
2. capture/eot_native_boot.toml dosyasini switch/edge-of-time-nx/ icine kopyala.
3. Ayni 0.4.19 NRO ile, overclock kapali ac. Ana menudeki 3D goruntuye
   gelince 60-90 saniye bekle; yeni oyuna/Continue'a basma.
4. Oyunu kapatip yeni eot_native_boot_XXX.log, rex_profile.log ve
   rex_stderr.log dosyalarini al. Beklenen: [record] frame ve altinda
   GPU sureleri, ps=..., vs=... etiketleri.
5. Kendi yedegini geri koy. Yedegin yoksa restore/eot_native_boot.toml
   dosyasini ayni hedefe kopyala. Oyun/cache/user/save klasorlerine dokunma.

Tek ayar farki eot_record=true. Cozunurluk 720p, render_scale=1,
golge auto (036 ile ayni), ses/FPS sayaci acik. GPU kayit kareleri olcum
yuku ekler: bu profili FPS kazanci karsilastirmasi icin kullanma.
Yaklasik her 120 guest karede bir kare olculur; her kare olculmez.
Zaman damgalari draw komut araliklarini olcer; bariyer/state maliyetini
de kapsayabilir. Tek basina shader ALU suresi veya FPS artisi degildir.
""")
    files = {p.relative_to(out).as_posix(): sha(p) for p in out.rglob("*") if p.is_file() and p.name != "verification.json"}
    archive = out.parent / (out.name + ".zip")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            z.write(out / name, name)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert set(z.namelist()) == set(files)
        for name, digest in files.items():
            assert hashlib.sha256(z.read(name)).hexdigest() == digest
    assert sha(nro) == receipt["nro_sha256"]
    put(out / "verification.json", json.dumps(dict(version=version, config_only=True,
        changed_keys=["eot_record"], nro_sha256_unchanged=sha(nro),
        files_sha256=files, zip_sha256=sha(archive), CRC_and_SHA256="PASS"), indent=2) + "\n")
    print(str(archive))


if __name__ == "__main__":
    main()
