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
- [ ] 18.2 Bellek denetimi: büyük projede (D.va) içe aktarma + birkaç işlem sonrası bellek; geri-al yığınına bellek sınırı
- [ ] 18.3 Faz sonunda paketi yeniden üret + selftest
