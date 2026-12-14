# Spider-Man: Edge of Time NX — v1.0.0

## Özet

`v1.0.0`, `renut_nx_ultimate_base` **Port 757 (`c6a1beaabd4ed47d0b2a048129809ecbed9d296b`)** tabanı, 15 bit-birebir PPC → AArch64 codegen geçişi, UAM Port 757 (`20.442` v4 shader + `64.969` temel arşiv kaydı), Port 401/402 çekirdek iş parçacığı iyileştirmeleri, İngilizce `L + R + -` Port Menüsü ve özel 256×256 Spider-Man NRO ikonuyla hazırlanan ilk genel yayın sürümüdür.

## Gerçek Switch Lite Doğrulaması (`020` Logları)

- `0.5.0-ult7` (aynı Port 757 tabanı) gerçek Switch Lite donanımında **`1785 / 614,4 / 1600 MHz` overclock** ile `720p` çözünürlükte **25–30 FPS** aralığında, **12.360+ kare** boyunca **0 hata / 0 çökme** ile doğrulandı.
- **Stok saatler (`1020 / 460,8 / 1331,2 MHz`) önerilmez:** ağır sahneler CPU darboğazına girip ~15–17 FPS'e düşebilir; bu nedenle yayın belgesinde overclock (`sys-clk` ile `1785 / 614 / 1600 MHz`) açıkça önerilen gereksinim olarak belirtilmiştir.

## `0.5.0-ult7` → `v1.0.0` Değişiklikleri

- **Sol üst FPS sayacı varsayılan olarak kapalı (`eot_switch_fps_counter = false`):** temiz oyun ekranıyla açılır; istendiği zaman oyun içinde **`L + R + -`** Port Menüsü → `Display & HUD` → `Top-Left FPS Counter` kutucuğundan açılabilir.
- NACP sürüm numarası `1.0.0`, uygulama başlığı **`Spider-Man: Edge of Time NX`**, Port Menüsü başlığı `Spider-Man: Edge of Time NX - Port Menu (v1.0.0)` yapıldı.
- Kapsamlı İngilizce GitHub [README.md](file:///e:/edge_of_time_nx/README.md) ve hazır GitHub yükleme klasörü (`out/github-upload/`) oluşturuldu.
