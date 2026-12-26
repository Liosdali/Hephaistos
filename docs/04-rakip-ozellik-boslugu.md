# Hephaistos — Rakiplerde Olup Bizde Olmayan Özellikler

> Tarih: 2026-11-28 · Önceki araştırma: `01-pazar-arastirmasi-ve-ozellikler.md` (2026-11-27)
> Yöntem: rakiplerin 2025–2026 sürüm notları/belgeleri tarandı, her aday Hephaistos kodunda arandı
> (`docs/PROGRESS.md` Faz 0–18). Yalnızca **gerçekten eksik** olanlar listelendi. Bağlam: kişisel kullanım,
> ELEGOO Saturn 3 Ultra, büyük figür/minyatür baskısı (D.va, Jinx, Karlach, 2B … — çok parçalı projeler).

Efor: **K** = küçük (≤ 1 gün), **O** = orta (birkaç gün), **B** = büyük.

## 1. Öncelikli öneriler

| # | Özellik | Nerede var | Neden işe yarar (sizin için) | Efor | Not |
|---|---|---|---|---|---|
| 1 | ✅ (19.8) **3B kesit görünümü** (yükseklik kaydırıcısıyla modeli kes, içini gör) | Lychee (cutout bar), PreForm (slicer tool) | Boşaltılmış parçada iç destek/dolgu/drenajı görmek; adayı yerinde incelemek | **K** | Kaydırıcı arayüzde **zaten var ama bağlı değil** (`main_window.py` `layer_slider`) |
| 2 | ✅ (19.10) **Ada gezgini**: kalan desteksiz adaların listesi → tıkla → kamera adaya gitsin, vurgula, "buraya destek ekle" | Lychee Island Detector, CHITUBOX (adaların yerini gösterir) | Destek raporu şu an yalnızca sayı veriyor; nerede olduğunu bulmak elle | **K–O** | Veri hazır: `SupportResult.islands` (konum + temsil noktası) |
| 3 | ✅ (19.18) **Düzlemsel kesme + bağlantı pimleri** (pim/yuva, toleranslı) | PrusaSlicer 2.6+ (plug/dowel/snap), Bambu (dovetail), Lychee (planar cut), Formware | Büyük figürleri plakaya/hacme sığacak parçalara bölmek, parçaları hizalı birleştirmek | **O** | Boolean altyapısı var (manifold3d). 2026-12-13: geçme/kırlangıç/altıgen-konik pim/yüz boşluğu → `docs/superpowers/plans/2026-12-13-kesme-baglantilari.md` |
| 4 | ✅ (19.20) **Fırçayla destek boyama** (sürükleyerek aralıklı temas noktası ekle; Ctrl ile sil; "desteksiz bölge" fırçasının arayüzü yok, çekirdeği hazır) | Lychee Support Painting, Anycubic Custom Support Painting | Şu an noktalar tek tek tıklanıyor; geniş bölgeyi yoğunlaştırmak zahmetli | **O** | Çekirdek hazır: `AnchorSettings.exclude_spheres` (fırça bölgesi), elle düzenleme kuyruğu |
| 5 | ✅ (19.6) **Destek ön ayarları** (Hafif / Orta / Ağır, Minyatür / Figür; kendi ön ayarını kaydet) | Tango (minyatür/figür profilleri), Lychee presets, PreForm "Reduced Density" | Her baskıda 7 parametreyi elle girmemek | **K** | Profil kaydetme altyapısı var (`%LOCALAPPDATA%\Hephaistos\profiles`) |
| 6 | ✅ (19.19) **Canlı baskı uygunluk paneli** (yeşil/turuncu/kırmızı tek özet: ada, vantuz/reçine tuzağı, hacim dışı, ayrılma kuvveti sıçraması, ince duvar) | PreForm Live Printability Check | Kontroller dağınık (Onar, Destek, Delik, DİLİMLEME); dilimlemeden önce tek bakışta | **O** | Çoğu denetim mevcut, toplanıp tek panele konacak |
| 7 | ✅ (19.5) **Tek tık hazırla** (Onar → Yönlendir → (Boşalt) → Destek → Diz → Dilimle) | CHITUBOX ChituAction, Lychee Magic, PreForm | 01 belgesinde P1 olarak duruyor, hâlâ yok | **K–O** | Adımların hepsi var; sıralı çalıştırma + ilerleme |
| 8 | ✅ (19.16) **Çapraz bağlantılar (braces)** — uzun çubukları birbirine bağlayan çapraz çubuklar | Lychee (bracing), PrusaSlicer, Formware | 20 mm+ uzun çubuklar soyulmada eğilir/kopar; figürlerde Z kaldırma yüksek | **O** | 01 belgesinde P1, yapılmadı |
| 9 | ✅ (19.15) **İnce duvar / en küçük detay analizi** (renk haritası: < 0.4 mm kırılgan) | PreForm (min feature), Netfabb (wall thickness) | Ölçeklenen figürlerde ince parçalar (parmak, kılıç ucu, saç teli) | **O** | Yeni hızlı ışın motoruyla (`raycast.py`) içe doğru ışınla ucuz |
| 10 | ✅ (19.9, Z bantlı) **Pozlama bulucu ve kalibrasyon seti** (tek plakada farklı pozlamalar; XY doğruluk, tolerans, fil ayağı testleri) | UVtools (exposure finder, XYZ accuracy, tolerance, elephant foot, grayscale) | Yeni reçinede doğru pozlamayı tek baskıda bulmak | **O** | Şu an tek bir kalibrasyon parçası var (13.4) |

## 2. Faydalı ama ikincil

| # | Özellik | Nerede var | Efor | Not |
|---|---|---|---|---|
| 11 | ✅ (19.17, aynalı görünüm hariç) Ortografik görünüm + "yazıcının gördüğü" aynalı görünüm | Lychee (orthographic, flip camera) | K | Kamera işiyle birlikte yapılabilir |
| 12 | ✅ (19.12) Nesne kilitleme (konum/yön sabitlensin, yanlışlıkla taşınmasın) | PreForm | K | Bağlam menüsüne |
| 13 | Seçili yüzeye destek yansıtma (bölge seç → çevresine ve içine destek) | Lychee Support Projection | O | 4. maddeyle birleşebilir |
| 14 | ✅ (19.14) Otomatik ayar önerileri (alt katman sayısı, bekleme süreleri, geçiş katmanları, modelin LCD'de konumu) | UVtools auto-suggestions | K–O | Katman alanı analizi (11.11) var |
| 15 | ✅ (19.13) Kayıttan sonra dosya doğrulama + bozuk projeyi son sağlam otomatik kayıttan kurtarma | Lychee 7.6.6 | K | Otomatik kurtarma var; doğrulama yok |
| 16 | ✅ (19.11) Baskı simülasyonu (katmanları animasyonla oynat) | Lychee | K | DİLİMLEME kaydırıcısına "oynat" |
| 17 | ✅ (19.21) Birden çok dosyaya toplu destek (arayüzden) | CHITUBOX Batch Support | K | CLI'de var |

## 3. Bilerek önerilmeyenler
- Bulut, hesap, abonelik, uzaktan izleme / yapay zekâ kamera denetimi (yazıcı donanımı gerektirir) — kişisel kullanım.
- Diğer markaların dosya biçimleri (.ctb, .pwmx …) — yalnızca ELEGOO .goo; gerekirse UVtools köprüsü var.
- "Yapay zekâ asistanı" (CHITUBOX 2025) — somut baskı faydası belirsiz.

## 4. Görünüm sorunu (kullanıcı geri bildirimi, 2026-11-28)
"Plaka döndürülürken x/y/z hepsi dönüyor, bir anda istemediğim bir açıya geliyorum." Neden: 3B görünüm
PyVista'nın varsayılan **serbest (trackball)** etkileşimini kullanıyor; sürükleme kamerayı her eksende döndürüyor,
"yukarı" yönü kayıyor ve plaka yan yatıyor. CHITUBOX, Lychee, PrusaSlicer ve Photon Workshop **döner tabla**
mantığı kullanır: Z hep yukarıda, yatay sürükleme plakayı kendi ekseninde çevirir, dikey sürükleme yalnızca eğer.
Seçenekler (A/B/C) etkileşimli prototip olarak sunuldu; onay bekleniyor.

## Kaynaklar
- [Lychee Slicer 7.6.0 değişiklik notları (Ocak 2026)](https://lychee.co/changelogs/lychee-slicer-7-6-0)
- [Lychee Slicer 7.6.6 (Haziran 2026)](https://lychee.co/changelogs/lychee-slicer-7-6-6)
- [Lychee Slicer özellikleri](https://account.mango3d.io/lychee-slicer-features)
- [Lychee — Support Projection](https://sites.google.com/mango3d.io/lycheesliceredu/support-projection)
- [Lychee — Support painting belgesi](https://docs.mango3d.io/?p=1424)
- [Lychee — görünüm seçenekleri (ortografik, flip camera)](https://doc.mango3d.io/doc/resin-documentation/resin-3d-view/view-options)
- [All3DP — CHITUBOX katman/AI değişikliği (2025)](https://all3dp.com/4/new-chitubox-beta-merges-basic-pro-tiers-adds-advanced-paid-tier-ai/)
- [3DNatives — CHITUBOX Pro V2.0](https://www.3dnatives.com/en/chitubox-pro-v2-0-311020244/)
- [3DNatives — CHITUBOX yeniden yapılanma (2025)](https://www.3dnatives.com/en/chitubox-reinvents-itself-a-faster-smarter-and-more-connected-slicer-290920254/)
- [ELEGOO SatelLite](https://www.elegoo.com/en-gb/pages/satellite-3d-slicer) · [ELEGOO wiki — SatelLite](https://wiki.elegoo.com/faq/elegoo-satellite)
- [Formlabs PreForm](https://formlabs.com/products/preform) · [PreForm 3.51 destek araçları](https://formlabs.com/uk/blog/preform-support-menu-updates/)
- [PrusaSlicer — Cut tool](https://help.prusa3d.com/article/cut-tool_1779) · [PrusaSlicer 2.6 duyurusu](https://blog.prusa3d.com/prusaslicer-2-6-is-here-organic-supports-text-embossing-new-cut-tool-and-more_79322/)
- [Bambu Studio — Cut tool](https://wiki.bambulab.com/en/software/bambu-studio/cut-tool)
- [UVtools (GitHub)](https://github.com/sn4k3/UVtools) · [UVtools v5.1.5 notları](https://newreleases.io/project/github/sn4k3/UVtools/release/v5.1.5)
- [Anycubic Photon P1 (Photon Workshop 4.0, destek boyama)](https://store.anycubic.com/products/photon-p1-resin-3d-printer)
- [Anycubic — Photon Workshop araçları (görünüm küpü)](https://store.anycubic.com/blogs/3d-printing-guides/introduction-to-7-tools-in-anycubic-photon-workshop)
- [3DNatives — Formware 3D](https://www.3dnatives.com/en/formware-3d-slicer-support-generation-software-for-3d-printing-211020244/)
- [Autodesk Netfabb — 3D görünüm (kısıtlı yörünge)](https://help.autodesk.com/cloudhelp/2026/ENU/NETF/files/GUID-85AD3F9B-7CEA-4885-9E2A-27EB5D987EEB.htm)
