# Hephaistos — İlerleme Listesi (döngü bunu takip eder)

Kurallar:
- Her turda **ilk açık `[ ]` madde** alınır. `[TASARIM]` etiketli maddede önce alternatifli taslak
  yayınlanır, madde `[~] onay bekliyor` yapılır ve bir sonraki tasarım dışı maddeye geçilir.
- Bir madde bitince: testler geçer → `[x]` + tarih → `DEVLOG.md`'ye kayıt → yerel git commit.
- Tıkanan madde `[!]` + nedeni ile işaretlenir, sonraki maddeye geçilir.
- Plan bitince: iyileştirme araştırması → yeni maddeler "Faz 11 — İyileştirmeler" altına eklenir.

## Faz 0 — Temel
- [x] 0.1 (2026-11-27) Python 3.12 `.venv`, `pyproject.toml`, paket iskeleti (`hephaistos/core`, `hephaistos/app`, `tests/`), bağımlılıklar
- [x] 0.2 (2026-11-27) `core/formats/goo.py` okuyucu: başlık, önizlemeler, katman tanımları, RLE katman çözme → numpy bitmap
- [x] 0.3 (2026-11-27) GOO yazıcı + 18 referans dosyada round-trip testi (bayt bayt eşit)
- [x] 0.4 (2026-11-27) `core/formats/vxp.py`: Document.xml ayarları + `.bms` mesh/destek çözme → trimesh
- [x] 0.5 (2026-11-27) Profiller: `profiles/saturn3ultra.json` + `resins/normal.json` (referans .goo'dan)
- [x] 0.6 (2026-11-27) `core/mesh_io.py` (STL/OBJ/3MF yükle-kaydet, birim uyarısı) + `core/scene.py` (model + matris + plaka)
- [x] 0.7 (2026-11-27) Uygulama iskeleti: PySide6 ana pencere (onaylı A düzeni, docs/03-tasarim.md) + PyVista görünüm + plaka/yapı hacmi

## Faz 1 — Dönüşüm (çekirdek)
- [x] 1.1 (2026-11-27) `core/transform.py`: taşı/döndür/ölçek, plakaya indir, ortala, yüzeye yatır, ayna + testler
- [x] 1.2 (2026-11-27) Komut deseni + geri al/yinele (`core/commands.py`)
- [x] 1.3 [TASARIM] (2026-11-27, kullanıcı kararı devretti: "tasarımı Tango düzenine göre sen karar ver" → Tango düzeni A) — A yayında; B/C yerelde, yayın izni bekleniyor) Taşı/Döndür/Ölçekle yüzen panelleri + gizmo
- [→] 1.4 (Faz 12 → 12.6) Panellerin uygulanması (onaydan sonra)

## Faz 2 — Dilimleme → .goo
- [x] 2.1 (2026-11-27) `slicing/slicer.py`: mesh → katman poligonları (section_multiplane)
- [x] 2.2 (2026-11-27) `slicing/rasterizer.py`: 11520×5120, 19×24 µm, Y ayna, even-odd dolgu, (ops.) AA
- [x] 2.3 (2026-11-27) GOO dışa aktarma: başlık + iki aşamalı hareket + geçiş katmanları + önizleme resimleri
- [x] 2.4 (2026-11-27) Doğrulama: D.va.vxp → kendi .goo'muz ↔ Meka-D.va_*.goo katman karşılaştırması (piksel farkı raporu)
- [x] 2.5 (2026-11-27) Süre / hacim / ağırlık tahmini (Tango değerleriyle karşılaştır)
- [x] 2.6 (2026-11-27) CLI: `hephaistos slice model.stl -o out.goo`
- [x] 2.7 [TASARIM] (2026-11-27, kullanıcı kararı devretti: "tasarımı Tango düzenine göre sen karar ver" → Tango düzeni A) — DİLİMLEME sekmesi (katman önizleme + parametreler)
- [→] 2.8 (Faz 12 → 12.10) DİLİMLEME sekmesinin uygulanması

## Faz 3 — Analiz & Onarım
- [x] 3.1 (2026-11-27) Sağlık raporu (manifold, delik, ters normal, dejenere, kabuklar)
- [x] 3.2 (2026-11-27) Otomatik onarım hattı + bozuk fixture testleri
- [x] 3.3 (2026-11-27) Overhang haritası, ada tespiti (katman bazlı)
- [x] 3.4 (2026-11-27) Mesh azaltma, küçük kabuk filtresi
- [x] 3.5 [TASARIM] (2026-11-27, kullanıcı kararı devretti: "tasarımı Tango düzenine göre sen karar ver" → Tango düzeni A) — Otomatik Onar paneli / sağlık raporu
- [→] 3.6 (Faz 12 → 12.7) Onar panelinin uygulanması

## Faz 4 — Destek v1
- [x] 4.1 (2026-11-27) Ankraj noktası üretimi (overhang + yerel min + ada), Poisson-disk
- [x] 4.2 (2026-11-27) Çubuk destek geometrisi (uç, gövde, top bağlantı), çarpışma ray-cast
- [x] 4.3 (2026-11-27) Taban plakası (standart + izdüşüm alanı), tabanda delik, Z kaldırma
- [x] 4.4 (2026-11-27) `.vxp` desteklerinden referans istatistikleri (yoğunluk/çap/açı) → varsayılan profiller
- [x] 4.5 [TASARIM] (2026-11-27, kullanıcı kararı devretti: "tasarımı Tango düzenine göre sen karar ver" → Tango düzeni A) — Destek Modülü paneli + düzenleme modu
- [→] 4.6 (Faz 12 → 12.8) Destek Modülünün uygulanması → **MVP: model → desteklenmiş .goo**

## Faz 5 — Otomatik yönlendirme & yerleşim
- [x] 5.1 (2026-11-27) Aday üretimi + puanlama (overhang, destek hacmi, kesit/peel, yükseklik)
- [x] 5.2 (2026-11-27) Diz (destekleri hesaba katarak), çoğalt, çoklu plaka

## Faz 6 — Destek v2
- [x] 6.1 (2026-11-27) Akıllı destek (küme, kısa destek filtresi, dik uç, top temas, alçak nokta güçlendirme)
- [x] 6.2 (2026-11-27) Ağaç destek
- [x] 6.3 (2026-11-27, çekirdek) Desteksiz bölge işaretleme, ankraj düzenleme

## Faz 7 — Boşaltma
- [x] 7.1 (2026-11-27) SDF boşaltma, kendini destekleyen boşaltma
- [x] 7.2 (2026-11-27; petek delik 7.3 ile) Delik (yuvarlak/yarık/petek), suction cup + reçine tuzağı tespiti
- [x] 7.3 (2026-11-27) Dolgu (bal peteği, FCC)
- [x] 7.4 [TASARIM] (2026-11-27, kullanıcı kararı devretti: "tasarımı Tango düzenine göre sen karar ver" → Tango düzeni A) — Boşalt / Delik / Petek panelleri
- [→] 7.5 (Faz 12 → 12.9) Panellerin uygulanması

## Faz 8 — Model düzenleme
- [x] 8.1 (2026-11-27) Boolean (manifold3d), shrink wrap
- [x] 8.2 (2026-11-27) Etiket (yüzeye yazı)

## Faz 9 — Akış & ek formatlar
- [x] 9.1 (2026-11-27) Proje dosyası (.hep), otomatik kurtarma
- [x] 9.2 (2026-11-27) STL/3MF/ZIP-PNG dışa aktarma, UVtools ile diğer formatlar
- [x] 9.3 [TASARIM] (2026-11-27, kullanıcı kararı devretti: "tasarımı Tango düzenine göre sen karar ver" → Tango düzeni A) — Plaka Tanımları (yazıcı + reçine profili) penceresi
- [→] 9.4 (Faz 12 → 12.5) Plaka Tanımlarının uygulanması

## Faz 10 — Paketleme
- [x] 10.1 (2026-11-27) Windows .exe (PyInstaller), başlatma kısayolu

## Faz 11 — İyileştirmeler (plan bitince araştırmayla doldurulur)
- [x] 11.1 (2026-11-27, 6.1 içinde) Destek doğrulama turu: destekli modelde kalan adaları (dva-head: 34→11) yeniden ankrajla ve kurulamayan ankrajları (7) yandan/ağaç destekle çöz — döngü ada=0 olana dek
- [x] 11.2 (2026-11-27) Yönlendirmede "görünür yüz" koruması: kullanıcı işaretlediği yüzeye destek düşürmeyen yönleri tercih et
- [x] 11.3 (2026-11-27) Destek yoğunluğu: doğrulama sonrası çubuk sayısı Tango'nun 1.25–1.6×'i → küçük adalar için kümelenmiş/paylaşılan destek, ankraj aralığını uyarlamalı yap
- [x] 11.4 (2026-11-27, kısmi) Ağaç destek görünümü: 12 kesit, konik dallar, pürüzsüz eklemler
- [x] 11.8 (2026-11-27) Ağaçta eğik gövdeli (diz noktalı) çubukları da dallara kat; destek hacmini dilimden (piksel) raporla
- [x] 11.5 (2026-11-27) Dolgu drenajı: her boşluk ağına otomatik delik
- [x] 11.9 (2026-11-27) Bal peteğinde 45° elmas pencereler (hücreler birbirine açılsın, tek delik yetsin — Tango "petek delik")
- [x] 11.6 (2026-11-27, kısmi) Paket boyutu 875 → 815 MB (güvenli budama)
- [!] 11.10 (ertelendi: kişisel kullanımda 815 MB sorun değil; numba→Cython yeniden yazımı riski kazançtan büyük) Paket < 400 MB: VTK yalnız kullanılan modüller (viskores filtreleri, hacim render vb. hariç) + llvmlite yerine numba AOT ya da kritik çekirdekleri Cython; her adımda selftest
- [x] 11.0 (2026-11-27, kısmi) Onarım hızı: dva-head 13.5→3.4 s, leg 6.8→3.0 s
- [x] 11.7 (2026-11-27) dva-body tipi parçalarda yerel onarım tutmuyor → MeshFix (9.6 s); karmaşık sıkışma bölgeleri için halka büyütme / yerel MeshFix (alt mesh)
- [x] 11.11 (2026-11-27) Katman alanı / ayrılma (peel) kuvveti analizi: dilimden katman alanları, ani alan sıçramaları ve en büyük kesit uyarısı; büyük katmanlarda GOO katman başına parametrelerle yavaş kaldırma (uyarlamalı kaldırma)
- [x] 11.12 (2026-11-27) Fil ayağı telafisi: ilk N katmanı k piksel aşındır (alt pozlama taşmasını dengeler)
- [x] 11.13 (2026-11-27; canlı test kullanıcı isteğiyle yapılmadı) Wi-Fi ile yazıcıya gönder: SDCP (Cassini, Saturn 3 Ultra'da test edilmiş) — keşif, yükleme, baskı başlatma; yazıcı ağda olmadan doğrulanamaz → kullanıcı onayıyla canlı test

## Faz 12 — Profil kataloğu ve arayüz panelleri (kullanıcı: "ben durdurana kadar devam et")
- [x] 12.1 (2026-11-27) Yazıcı kataloğu: ELEGOO .goo ailesi (Mars 5, Mars 5 Ultra, Saturn 4, Saturn 4 Ultra, Saturn 4 Ultra 16K) + `profiles.printers()` + CLI `--printer`, `hephaistos printers`
- [x] 12.2 (2026-11-27) Reçine kataloğu: Standart, ABS-like, Su ile yıkanabilir, 8K, Bitki bazlı, Tough/Dayanıklı; yazıcıya göre pozlama geçersiz kılma (`per_printer`) + `profiles.resins()` + CLI `hephaistos resins`
- [x] 12.3 (2026-11-27) Kullanıcı profilleri: %LOCALAPPDATA%\Hephaistos\profiles (yazıcı/reçine) yükle-kaydet-doğrula, yerleşiklerle aynı ad önceliği
- [x] 12.4 (2026-11-27) Reçine maliyeti: yoğunluk + litre fiyatı → baskı gramı ve maliyeti (CLI raporu + GooFile özetine)
- [x] 12.5 (2026-11-27) Plaka Tanımları penceresi (9.4): yazıcı + reçine seçimi, parametre tablosu, kullanıcı profili olarak kaydet
- [x] 12.6 (2026-11-27) Dönüşüm panelleri (1.4)
- [x] 12.7 (2026-11-27) Onar paneli (3.6)
- [x] 12.8 (2026-11-27) Destek Modülü paneli (4.6)
- [x] 12.9 (2026-11-27) Boşalt / Delik panelleri (7.5)
- [x] 12.10 (2026-11-27) DİLİMLEME sekmesi (2.8): katman önizleme kaydırıcısı + dışa aktarma
- [x] 12.11 (2026-11-27) Destek elle düzenleme modu: 3B'de tıklayarak temas noktası ekle/sil (picking), Ctrl ile kutu seçimi

## Faz 13 — Kullanılabilirlik ve paketleme (Faz 12 sonrası iyileştirme taraması)
- [x] 13.1 (2026-11-27) Nesne listesi bağlam menüsü: sil (Del), yeniden adlandır, gizle/göster, çoğalt; geri alınabilir
- [x] 13.2 (2026-11-27) Araç kısayolları: M/R/S (taşı/döndür/ölçekle), H (onar), U (destek), Ctrl+E (dilimle), Esc (paneli kapat)
- [x] 13.3 (2026-11-27) DİLİMLEME önizlemesinde ada (desteksiz başlangıç) vurgusu: o katmanda yeni başlayan bölgeler kırmızı
- [x] 13.4 (2026-11-27) Kalibrasyon modeli üretici: pozlama testi için ince detaylı test parçası (pim, delik, duvar, köprü) STL
- [x] 13.5 (2026-11-27) Ayarlar penceresi (başlık çubuğu dişlisi): varsayılan yazıcı/reçine, otomatik kayıt aralığı, son projeler
- [x] 13.6 (2026-11-27) .exe paketini yeni panellerle yeniden üret + selftest + 3B açılış denetimi
- [x] 13.7 (2026-11-27) DİLİMLEME açılışını hızlandır: büyük plakada (D.va 1831 katman) ~13 s — dilimleme arka plan iş parçacığında + ilerleme çubuğu, önizleme alanları önbellek

## Faz 14 — İş akışı ve hız (Faz 13 sonrası tarama)
- [x] 14.1 (2026-11-27) "Geçmiş" düğmesi işlevsiz: geri-al yığınını listeleyen panel, bir adıma tıklayınca oraya dön
- [x] 14.2 (2026-11-27) Dışa aktarmayı arka plana al + ilerleme çubuğu (büyük plakada .goo yazımı arayüzü donduruyor)
- [x] 14.3 (2026-11-27) Tüm plakaları dışa aktar: her plaka için ayrı .goo (ad_plakaN.goo)
- [x] 14.4 (2026-11-27) Dilimlemeyi paralelleştir (katman aralıklarını iş parçacıklarına böl) — D.va 6 s hedef ≤ 2 s
- [x] 14.5 (2026-11-27) Kenar yumuşatma (AA) seçeneği Plaka Tanımları'nda + GOO gri seviye doğrulaması
- [x] 14.6 (2026-11-27) Faz sonunda paketi yeniden üret + selftest

## Faz 15 — Kalan araç çubuğu araçları ve Tango içe aktarma (Faz 14 sonrası tarama)
- [x] 15.1 (2026-11-27) "Parçayı Dışa Aktar": seçili nesneleri (destekleriyle/desteksiz) STL/3MF/OBJ olarak kaydet
- [x] 15.2 (2026-11-27) "Etiket" paneli: metin, boyut, derinlik, kabartma/oyma, konum (core/modeling.label arayüzü)
- [x] 15.3 (2026-11-27) "Boolean" paneli: iki seçili nesne arasında birleşim/fark/kesişim (core/modeling.boolean)
- [x] 15.4 (2026-11-27) "Petek" aracı: Boşalt panelini bal peteği dolgu ön ayarıyla aç
- [x] 15.5 (2026-11-27) Tango .vxp projesini içe aktar: plakalar, modeller ve destekler sahneye (Dosya aracı / sürükle-bırak)
- [x] 15.6 (2026-11-27) Önizleme rasterleştirmesini paralelleştir (D.va DİLİMLEME 8.8 s → hedef ≤ 4 s)
- [x] 15.7 (2026-11-27) Faz sonunda paketi yeniden üret + selftest

## Faz 16 — Kullanım kılavuzu, görsel analiz, ölçüm (Faz 15 sonrası tarama)
- [x] 16.1 (2026-11-27) Türkçe kullanım kılavuzu docs/KULLANIM.md: kurulum/başlatma, tipik akış (aç → yönlendir → destek → dilimle → .goo), araçlar ve kısayollar, kalibrasyon, sık sorunlar
- [x] 16.2 (2026-11-27) 3B'de çıkıntı (overhang) görselleştirmesi: kritik açının altındaki yüzler vurgu renginde (aç/kapa, Destek panelinde)
- [x] 16.3 (2026-11-27) Ölçüm aracı: 3B'de iki nokta seç → mesafe ve ΔX/ΔY/ΔZ
- [x] 16.4 (2026-11-27) CLI: `hephaistos slice proje.hep|proje.vxp --plate N|--all` (projeden doğrudan dilimleme)
- [x] 16.5 (2026-11-27) Faz sonunda paketi yeniden üret + selftest

## Faz 17 — 3B etkileşim ve çıktı kalitesi (Faz 16 sonrası tarama)
- [x] 17.1 (2026-11-27) 3B'de tıklayarak nesne seçimi (Ctrl ile çoklu), seçili nesneler vurgu renginde; listeyle eşzamanlı
- [x] 17.2 (2026-11-27) Destek sonrası doğrulama raporu: Destek panelinde kalan ada sayısı/alanı (dilimlemeden önce görünür)
- [x] 17.3 (2026-11-27) .goo önizleme resimleri: ayak izi yerine 3B işlenmiş görünüm (yazıcı ekranında model görünsün)
- [x] 17.4 (2026-11-27) Faz sonunda paketi yeniden üret + selftest

## Faz 18 — Gerçek veriyle sağlamlık (Faz 17 sonrası tarama)
- [!] 18.1 (2026-11-27: betik hazır, çalıştırma sistem belleği azaldığı için Claude Code tarafından durduruldu — kullanıcı izniyle yeniden çalıştırılacak) Uçtan uca duman testi: kullanıcının tüm .vxp projeleri → içe aktar → her plakayı dilimle → .goo yaz (geçici klasöre) → Tango .goo ile katman sayısı/IoU; süre ve hata raporu (tools/smoke_all.py)
- [x] 18.2 (2026-11-29) Geri-al yığınına bellek bütçesi: her komutun tuttuğu mesh/dizi belleği tahmin edilir (`commands.command_bytes`), toplam 1.5 GB'ı ya da 200 adımı aşınca en eski adımlar unutulur (son adım hep kalır)
- [x] 18.3 (2026-11-29, Faz 19 ile) Paket yeniden üretildi (815 MB, dist/Hephaistos); selftest Faz 19'u da kapsıyor (katalog, kes + pim, uygunluk, pozlama merdiveni, tek tık hazırla) → paketlenmiş exe 'selftest faz19 OK / selftest OK'
- [x] 18.4 (2026-11-28) HATA: "Otomatik Destek sırasında uygulama çöküyor". Kök neden: üretim arayüz iş parçacığında çalışıyordu ve büyük parçalarda dakikalar sürüyordu (D.va meka-right-leg, 350k üçgen: 313 s) → Windows pencereyi "yanıt vermiyor" sayıp kapatıyordu. Düzeltme: (a) Otomatik Destek düğmesi arka planda hesaplar (ilerleme metni, meşgulken düğmeler kapalı, hesaplama sırasında taşınan/silinen nesne atlanır, hata panelde gösterilir); (b) yeni core/supports/raycast.py — kısa parça/dikey sütun ışınları için cKDTree + Möller–Trumbore vektörel kesişim (trimesh rtree yerine), eğik gövde araması toplu ve kısa uzunluktan başlayıp erken çıkışlı. Ölçüm: meka-body-back 30 s → 7.6 s (çubuk/eğik/model-üstü/atlanan sayıları aynı), meka-left-leg ≈ 45 s (önce ≈ 313 s); arayüzde en uzun duraksama 114 ms. (c) Yakalanmamış hatalar %LOCALAPPDATA%\Hephaistos\crash.log'a yazılır + ileti (pythonw/.exe'de konsol yok). 218 test geçiyor.
- [x] 18.5 (2026-11-28) Otomatik destek hız + kalite: numba ızgara ışın kesişimi (core/supports/raycast.py), numba ada tespiti (eski cv2 ile bit düzeyinde aynı), model dilimi paylaşımı + uç vekilli doğrulama turları, toplu geometri; kalite: havada kalan model-üstü ayaklar, modelin içine giren uçlar, halka adalarda merkez ankrajı düzeltildi. Bacak 313 s → 1.7 s, kalan ada 89 → 0; tüm D.va 13.8 s; elle düzenleme arka planda/kuyruklu; bilgi paneli kopyasız hacim (arayüz duraksaması 1.4 s → 185 ms). Ayrıntı: DEVLOG 2026-11-28. 233 test geçiyor.
- [x] 18.6 (2026-11-28) [TASARIM B onaylı] 3B görünüm döner tabla: Z hep yukarı (yan yatma yok), eğim ±89°, Shift 15° adım, çift tık dönüş merkezi, sağ üstte görünüm küpü + ⌂, 1–9 görünümleri yumuşak geçişli (app/camera_rig.py, app/view_cube.py, viewport.py). Spec: docs/superpowers/specs/2026-11-28-dondurme-b-design.md. 250 test.
- [x] 18.7 (2026-11-29) [TASARIM Y2 onaylı] Çoklu plaka: plakalar 3B'de yan yana (etkin odakta, diğerleri soluk, hacim çizgileri her plakada), plakaya/nesneye/sekmeye tık → etkin + kamera kayar, 0 tümü; içe aktarmada core/arrange.place_new (mevcutlar yerinde, sığmayan diğer/yeni plakaya, tek geri-al); dışa aktarmada çok dolu plakada ad_plakaN.goo; görünüm eşitlemesi imzalı (değişmeyen nesne yeniden yüklenmez: 5 ms). Spec: docs/superpowers/specs/2026-11-28-coklu-plaka-y2-design.md. 265 test.

## Faz 19 — Katalog ve rakiplerden öğrenilenler (kullanıcı: "/loop uygulamamı geliştir … yeni yazıcı ve reçine ayarları")
- [x] 19.1 (2026-11-29) Araştırma: Reddit/YouTube reçine ve yazıcı tavsiyeleri, CHITUBOX/Tango özellikleri → docs/05-recine-yazici-arastirmasi.md
- [x] 19.2 (2026-11-29) Yazıcı kataloğu 6 → 15: Saturn 3, Mars 4/4 Ultra/4 Max, Jupiter 2 (.goo); Anycubic M7 Pro/M7 Max/Mono 4 Ultra, Phrozen Mighty Revo (`format` → UVtools ile dönüştürme); Saturn 4 Z 220 mm düzeltmesi; Saturn 4 / Mars 5 için ELEGOO kaldırma değerleri (`motion_defaults`)
- [x] 19.3 (2026-11-29) Reçine kataloğu 6 → 21: ELEGOO (8), Siraya Tech (5, üreticinin S3U Chitubox profilinden), Liqcreate (1), sizin Tango betiğiniz Anycubic Standart Gri (1); önerilen aralık + kaynak bağlantısı Plaka Tanımları'nda; 16K/Mars 5 için `per_printer`
- [x] 19.4 (2026-11-29) Dışa aktarma yazıcı biçimine göre: .goo dışı biçimde pencere yazıcının uzantısını önerir, .goo → UVtools → hedef, ara .goo silinir
- [x] 19.5 (2026-11-29) [TASARIM A onaylı] Tek tık hazırla (ChituAction benzeri): araç çubuğunda Hazırla (P), yüzen panel; Onar → Yönlendir → (Boşalt) → Diz → Destek (Betik) → Dilimle, arka planda, adım durumları, Durdur (sahne değişmez), tek geri-al adımı, son ayarlar hatırlanır. Yan düzeltme: Diz destekli nesnede destekleri yerinde bırakıyordu (SetPlacements). Spec: docs/superpowers/specs/2026-11-29-tek-tik-hazirla-a-design.md
- [x] 19.6 (2026-11-29) Destek betikleri (onaylı tasarım §2 "minyatür/figür profilleri → Destek panelindeki Betik listesi"): core/supports/presets.py: 5 yerleşik (Figür · Tango kalibre, Minyatür · hafif iz, Büyük parça · ağır, Ağaç · organik, Ağaç · minyatür) + kullanıcı betikleri (%LOCALAPPDATA%\Hephaistos\profiles\supports); panelde Betik + Kaydet
- [ ] 19.7 Saturn 5 Ultra profili (resmî ölçüler yayımlanınca)
- [x] 19.8 (2026-11-29) 3B kesit görünümü (04 #1; onaylı düzendeki sağ kaydırıcı artık bağlı): kaydırıcı sahnenin en yüksek noktasına oranlı; z'nin üstü VTK kırpma düzlemiyle gizlenir (model + destek, mesh değişmez), kesit yüksekliğinde her plakada vurgu çerçevesi, ipucu satırında z; model değişince oran korunur
- [x] 19.9 (2026-11-29) Pozlama merdiveni (04 #10, UVtools exposure finder benzeri ama donanım açısından güvenli): Z'de 3 mm'lik bantlar, bant başına GOO katman pozlaması (`export_goo(exposure_bands=)`), alttan üste azalan, reçinenin önerilen aralığından otomatik; blok 10 mm (kumpas), yatay delikler, ince kanatlar, bant numarası çıkıntıları; Plaka Tanımları → Pozlama merdiveni… ve CLI `calibration --ladder`
- [x] 19.10 (2026-11-29) Ada gezgini (04 #2; Lychee Island Detector benzeri, Destek panelinde): kalan desteksiz adalar z sırasıyla listelenir (z, alan, nesne), tıkla → kamera adaya yumuşak geçiş + turuncu işaretçi (başka plakadaysa önce o plaka), 'Buraya destek ekle' adanın güvenli noktasına temas noktası ekler (geri alınabilir); liste otomatik destek ve elle düzenlemeden sonra güncellenir
- [x] 19.11 (2026-11-29) Baskı simülasyonu (04 #16, Lychee benzeri): DİLİMLEME'de ▶ Oynat + hız (1/5/20/50 katman/kare, 25 kare/s); sondaysa baştan başlar, sonda ve sekmeden çıkınca durur
- [x] 19.12 (2026-11-29) Nesne kilitleme (04 #12, PreForm): nesne listesi bağlam menüsü Kilitle/Kilidi aç (geri alınabilir, .hep'e kaydedilir); kilitli nesne taşı/döndür/ölçekle/yönlendir/plakaya/diz'e girmez, Diz ve Tek tık hazırla'da yerinde kalıp engel sayılır; listede '(kilitli)'
- [x] 19.13 (2026-11-29) Kayıt sonrası doğrulama (04 #15, Lychee 7.6.6): .hep geçici dosyada ZIP CRC + project.json + her mesh okunarak doğrulanır, ancak sonra eski dosyanın yerine geçer; hata olursa eski dosya korunur ve kullanıcıya söylenir
- [x] 19.14 (2026-11-29) Otomatik ayar önerileri (04 #14, UVtools benzeri; core/suggest.py): DİLİMLEME uyarılarında pozlama üreticinin aralığı dışında, doğrulanmamış reçine → pozlama merdiveni, geçiş katmanı yokken büyük alt/normal farkı, küçük temas alanı + az alt katman, büyük dolu hacim → Boşalt
- [x] 19.15 (2026-11-29) İnce duvar analizi (04 #9, PreForm/Netfabb benzeri): `analysis.thin_faces` her üçgen merkezinden içe ışın (numba raycast; 82k üçgen 0.06 s); Onar panelinde 'İnce yerleri göster < 0.4 mm' → 3B'de vurgu rengi + 'ince alan / en ince' raporu; çıkıntı görünümüyle birlikte açılabilir
- [x] 19.16 (2026-11-29) Çapraz bağlantılar (04 #8, Lychee bracing / Tango V-support yaklaşımı): tabana inen, dikey gövdesi ≥ 10 mm çubuklar seyreltilip (≥ 5 mm aralık, en uzunlar önce) en yakın komşularına (≤ 10 mm, çubuk başına ≤ 2) 45° zikzakla bağlanır; modelden geçen parça ışın testiyle atılır; Destek panelinde kutu, 'Büyük parça · ağır' betiğinde açık
- [x] 19.17 (2026-11-29) Dik izdüşüm görünümü (04 #11): ⌂'un solunda ◫ düğmesi ve V kısayolu; paralel izdüşüm ölçeği döner tabla uzaklığından (yakınlaştırma/geçişler aynı davranır)
- [x] 19.18 (2026-11-29) [TASARIM K-A onaylı] Düzlemsel kes + pimler (04 #3): araç çubuğunda Kes (K); eksen Z/X/Y + konum kaydırıcısı + X/Y eğim, 3B'de yarı saydam düzlem önizlemesi; bağlantı Pim (dowel: iki parçaya Ø+2·tol yuva, pimler ayrı nesne, yatık), kesik yüzleri plakaya yatır; parçalar mevcutları oynatmadan yerleşir, tek geri-al (core/cut.py)
- [x] 19.19 (2026-11-29) [TASARIM U-A onaylı] Baskı uygunluk rozeti (04 #6): bilgi kaplamasının üstünde '● Baskıya uygun ✓ / N uyarı ▾', tıklayınca liste (desteksiz nesne, kalan ada, tuzak/vantuz, hacim, ince yer, ani alan artışı — güncel dilim varsa); satır → ilgili araç; denetim her değişiklikten 0.7 s sonra arka planda (core/printability.py)
- [x] 19.20 (2026-11-29) Fırçayla destek boyama (04 #4, Lychee/Anycubic): Elle düzenle kipinde Ctrl+sürükle → yüzeyde ankraj aralığıyla seyrek noktalar, bırakınca tek geri-al adımı; Ctrl+Shift+sürükle → fırçayla sil
- [x] 19.21 (2026-11-29) Toplu destek arayüzde (04 #17, CHITUBOX Batch Support): Destek panelinde 'Tüm plakalardaki nesneler' kutusu

## Faz 20 — Aşama 1 ekran denemesi düzeltmeleri (Hata Düzeltme Listesi, 2026-11-29)
- [x] 20.1 (2026-11-29) Hata 1: Tek tık hazırla'nın kalan adaları ada gezginine ve uygunluk rozetine gidiyor (`PrepareResult.islands`); rozet adaları hiç hesaplanmamış destekler (ör. Tango'dan gelen) için "ada yok" demiyor, "N nesnede doğrulanmadı" diyor
- [x] 20.2 (2026-11-29) Hata 2: Kes'te Pim seçiliyken kesit pim için fazla inceyse (boşaltılmış parça) kesme yapılmıyor, açık hata + öneri (Pim Ø küçült / Bağlantı: Yok)
- [x] 20.3 (2026-11-29) Hata 3: Tek tık hazırla kilitli nesnenin desteğini silip yeniden üretmiyor, Z'de kaldırmıyor, desteği varken boşaltmıyor; notlar yalnız değişenleri sayıyor ("· N kilitli atlandı")
- [x] 20.4 (2026-11-29) Hata 4: sağ tık seçim dışındaki satırı seçiyor; menüde nesne sayısı ("Kilitle (3 nesne)"); kilit adın başında 🔒, tam ad ipucunda; her şey kilitliyken Diz nedenini söylüyor
- [x] 20.5 (2026-11-29) Hata 5: Diz gerçek pencerede arka planda (sonuç nesneler değişmediyse tek geri-al adımı); elle düzenlemede hesaplama sürerken biriken tıklamalar tek hesaplama + tek çizim + tek geri-al adımı
- [x] 20.6 (2026-11-29) Hata 6: geri-al bütçesi trimesh önbelleklerini (normaller, komşuluk…) ve yinele yığınını da sayıyor; son 2 adımdan eski adımların önbellekleri boşaltılıyor; Geçmiş panelinde geri-al belleği gösteriliyor
- [x] 20.7 (2026-11-29) Küçük arayüz kusurları: rozet boş açılışta da denetleniyor; araç paneli kaydırmalı metinle büyüyor (Hazırla özeti/Betik satırı kesilmiyor); Hazırla yeniden başlayınca/Durdur'da eski durumlar temizleniyor; Durdur yönlendirme sırasında hemen etki ediyor; Destek sayı kutuları 104 px; ada listesi en az ~5 satır; ada işareti her zaman önde + kamera alttan; elle düzenlemede temas noktaları görünür; Destek paneli Hazırla sonucunu gösteriyor; "Ada:" ipucu sonraki işlemde kalkıyor; pozlama merdiveni Plaka Tanımları'nı kapatmıyor, bant tablosu pencerede ve .txt'de; seçili nesne ışık payıyla belirgin; araç değişince/panel kapanınca elle düzenleme kipi kapanıyor (3B'de tıklayınca seçim olmamasının olası nedeni)
- [x] 20.8 (2026-12-27) Pozlama merdiveninde pozlamaları arayüzden seçme: en düşük, en yüksek, bant sayısı (`plate_settings.LadderDialog`); reçinenin önerilen aralığı hazır gelir
- [x] 20.9 (2026-11-29) [TASARIM A onaylı — https://claude.ai/artifact/41T77FTTAA8Dya8iwQbyb1] Destek seçip silme: Elle düzenle → *Seç* / *Nokta ekle*. Seç: desteğe tık seçer (sarı vurgu), Ctrl+tık ekle/çıkar, Shift+sürükle kutu, Ctrl+A tümü, Delete / *Seçileni sil* tek geri-al adımıyla siler, Esc bırakır; seçim kartında sayı + z aralığı. Tıklanan destek, üretimdeki çubuk yollarından (uç → dirsek → gövde) bulunur; yolu bilinmeyen destekte (ağaç, Tango, Hazırla) temas noktasından dikey çizgi
- [x] 20.10 (2026-11-30) Yeniden test (f8984a3) bulguları 7–13: 3B tıklama pyvista seçme gözlemcileri yerine kendi ışın kesişimiyle (özel etkileşim stili pyvista'nın `_parent` aramasını bozuyor, tıklar sessizce düşüyordu); tıklanan destekli nesne düzenleme hedefi + "Düzenlenen:" etiketi; tık toleransı ~10 piksel; seçim kartı/ipucu eşitlemesi; Hazırla destek yolları saklanır; ada odağında plaka yarı saydam; bant penceresi etkin modal pencerenin önünde; yüzen paneller kaydırılabilir ve bilgi kaplamasının üstünde biter; kurtarma penceresi Evet / Hayır
- [x] 20.11 (2026-11-30) [TASARIM onaylı — https://claude.ai/artifact/4bogKv1Pic8yJsF8mMmJUi] İkon A (örs ve katmanlar; `app/brand.py`, pakette çok boyutlu .ico), açılış ekranı B (katmanlı figür + adımlar; işlenen adım yüzdeyle dolan halka, dolunca ✓; ağır içe aktarmalar arka planda; `app/splash.py`), yükleniyor C (üst şerit + hap: iş, n/N, süre, Durdur; `app/job_strip.py`) — Otomatik destek (artık durdurulabilir), Tek tık hazırla, Diz, elle düzenleme, pozlama merdiveni
