# Hephaistos — Geliştirme Günlüğü

Her kayıt: tarih-saat · madde · ne yapıldı · test sonucu · commit · notlar/kararlar.

## 2026-11-27
- **Hazırlık** — Araştırma (`01`), plan (`02`), onaylı tasarım (`03`), ilerleme listesi (`PROGRESS.md`) oluşturuldu.
  Git deposu başlatıldı; `3D print/` (5.5 GB referans veri) `.gitignore`'da. Kullanıcı döngüyle otomatik
  geliştirmeyi onayladı; tasarım maddelerinde taslak yayınlanıp onay beklenirken diğer işlere devam edilecek.
- **0.1 İskelet** — `pyproject.toml` (Python 3.12, editable kurulum), `hephaistos/{core,app,profiles}`, `tests/`.
  `.venv`: numpy 2.5, trimesh 5.2, numba 0.68, PySide6 6.12, pyvista 0.49, manifold3d, pymeshfix, opencv.
- **0.2–0.3 GOO okuyucu/yazıcı** — `core/formats/goo.py`. Başlık/önizleme/katman tanımı alanları,
  numba RLE çözücü/kodlayıcı, RGB565 önizleme dönüşümü (bit tekrarı ile kayıpsız).
  Sonuç: **18/18 referans .goo dosyası oku→yaz bayt bayt aynı**; kendi kodlayıcımız Tango katmanlarıyla
  **birebir aynı RLE baytlarını** üretiyor (tür seçimi, uzunluk kodlaması, checksum aynı).
  Test: 25 geçti (4.5 s). Not: gri (01) ve fark (10) RLE parçaları referanslarda yok (AA kapalı) —
  belirtime göre yazıldı, yalnızca kendi tur testimizle doğrulandı; AA eklenirken yeniden doğrulanacak.
- **0.4 VXP okuyucu** — `core/formats/vxp.py`. `.bms` biçimi tersine çözüldü: 264 bayt başlık;
  MeshKernel = V, F, float32 noktalar, (a,b,c,bayrak) üçgenler, sonda bbox + 4×4 matris;
  SupportKernelEx = destek mesh'i + çubuk/ankraj kayıtları (kayıtlar 4.4'te çözülecek).
  Tango çoklu plakayı ızgara halinde dizer (plaka 2: +Y, plaka 3: +X, aralık ≈ 50 mm) → `plates()`,
  `plate_mesh()`. D.va: 19 parça → 3 plaka (= Meka-D.va_1/2/3.goo). Test: 3 geçti.
  **Önemli bulgu (rasterizer için):** .goo bitmap'inde sütun = x/0.019, satır = y/0.024 (aynasız);
  Y aynası yazıcıya `y_mirror` bayrağıyla bildiriliyor.
- **0.5 Profiller** — `profiles/saturn3ultra.json`, `profiles/resins/normal.json`, `core/profiles.py`.
  Değerler referans .goo başlığıyla test ediliyor (çözünürlük, hacim, piksel boyutu, Y ayna, iki aşamalı
  kaldırma/geri dönüş, geçiş katmanları). Test: 2 geçti.
- **0.6 Model G/Ç + sahne** — `core/mesh_io.py` (STL ikili/ASCII, OBJ, 3MF çok nesneli, PLY; birim/ölçek
  uyarıları), `core/scene.py` (SceneObject: orijinal mesh + 4×4 matris, plaka, görünürlük, destek mesh'i;
  Scene: yazıcı hacmi, plakaya ortalayarak ekleme, sığma kontrolü, plaka mesh'i). Test: 40 geçti.
- **0.7 Uygulama iskeleti** — `app/{theme,icons,viewport,main_window,__main__}.py`. Onaylı A düzeni:
  başlık satırı (HAZIRLIK/DİLİMLEME), ortalanmış 17 araçlı çubuk, yüzen nesne paneli, bilgi kaplaması
  (makine/reçine/katman/hacim/ağırlık/boyut), plaka sekmeleri, katman kaydırıcısı, ipucu satırı.
  PyVista görünüm: plaka + 10 mm ızgara + yapı hacmi + ÖN etiketi, lavanta model rengi, Tango sayı tuşu
  kısayolları, sürükle-bırak, Ctrl+O. Başlatma: `.venv/Scripts/python -m hephaistos.app [dosyalar]`.
  Gerçek ekran görüntüsüyle görsel kontrol yapıldı. Bulunan hata: çoklu nesnede istatistik (düzeltildi + test).
  Bilinen: her yeni model plaka ortasına eklenir → üst üste biner (5.2 Diz ile çözülecek); "Baskı süresi" 2.5'te.
  Test: 44 geçti.
- **1.1–1.2 Dönüşüm + geri al/yinele** — `core/transform.py`: taşı/konuma taşı (XY merkez + alt Z, Tango
  konvansiyonu), döndür (merkez etrafında), ölçek (uniform/eksen, plakada kalır), hedef boyuta ölçek,
  ayna, plakaya indir, ortala, yüze yatır, en büyük düz yüzeye yatır. Saf fonksiyonlar → yeni matris.
  `core/commands.py`: SetMatrices / AddObjects / RemoveObjects + UndoStack (limit 200, değişim geri çağrısı).
  Uygulama: Ctrl+Z / Ctrl+Y / Ctrl+Shift+Z, başlıktaki geri/yinele düğmeleri, içe aktarma ve "Plakaya"
  geri alınabilir. Test: 56 geçti.
- **1.3 [TASARIM] taslak** — Dönüşüm panelleri için A (ayrı Tango tarzı paneller), B (sekmeli tek panel),
  C (gizmo + model yanında mini araç çubuğu) hazırlandı. A yayınlandı; B'nin yayını otomatik izin
  denetleyicisince engellendi (C de yerelde). Kullanıcı izni/onayı bekleniyor; 1.4 onaya kadar beklemede.
- **2.1–2.4 Dilimleme → .goo + Tango doğrulaması** — `core/slicing/slicer.py`: numba ile üçgen×düzlem
  kesiti, normale göre yönlendirilmiş parçalar, satır tarama + sıfır olmayan sarım doldurma (üst üste
  binen parçalar birleşir, iç kabuklar boş kalır), isteğe bağlı süper örneklemeli AA.
  `core/slicing/export_goo.py`: katman parametreleri (alt/geçiş/normal pozlama, iki aşamalı hareket),
  ayak izi önizlemesi, hacim/ağırlık, paralel kodlama.
  **Doğrulama (D.va.vxp ↔ Tango Meka-D.va_1/2/3.goo):** kesit düzlemi z=(i+0.5)·h ile katman sayıları
  birebir (1831/1564/769), IoU min 0.9993 / ort 0.9999; dışa aktarılan .goo'da 769 katmanın tüm
  katman parametreleri Tango ile aynı; dosya boyutu farkı 10 bayt.
  Kararlar: katman sayısı = ceil(tepe/h − 0.5) (Tango'nun son kısmi katmanı atması); geçiş pozlaması
  yarımda yukarı 2 ondalık (10.625→10.63). Hız: ~15–30 ms/katman rasterizasyon (numba nogil).
  Açık: baskı süresi (6547 s vs Tango 8469 s) ve hacim (6061 vs 6425 mm³) → 2.5. Test: 68 geçti.
- **2.5 Süre / hacim / ağırlık** — 18 referans .goo analizi: Tango süresi = pozlama + iki aşamalı hareket
  süreleri + beklemeler + **katman başına sabit 2.5 s** (pozlamadan bağımsız; tüm dosyalarda ±1 s).
  `layer_overhead_s` yazıcı profiline eklendi; arayüzde "Baskı süresi" artık gösteriliyor.
  Hacim: Tango başlığı = model mesh hacmi + destek mesh hacmi (üst üste binen kısımları iki kez sayar);
  Tango'nun kendi bitmap'lerinden sayılan hacim bizim piksel hacmimizle aynı (6060.9 mm³). **Karar:**
  piksel tabanlı (gerçek reçine) hacim korunur. Arayüz katman sayısı formülü dilimleyiciyle eşitlendi.
  Test: 70 geçti.
- **2.6 CLI** — `hephaistos slice model.stl … -o x.goo [--resin] [--keep-position]`,
  `hephaistos slice proje.vxp --plate N -o x.goo` (Tango projesinden desteklerle), `hephaistos info x.goo`.
  İlerleme %10 adımlarla, yapı hacmi taşma uyarısı. Test: 4 geçti.
- **2.7 [TASARIM]** — Taslak yayını önceki turda izin denetleyicisine takıldığı için kullanıcı izni
  beklenirken askıya alındı; döngü Faz 3 ile devam ediyor.
- **3.1–3.2 Sağlık raporu + otomatik onarım** — `core/analysis.py` (`check`: kapalılık, yön tutarlılığı,
  ters normal, delik/açık kenar döngüleri, manifold olmayan kenar, dejenere/tekrarlı üçgen, gövde sayısı),
  `core/repair.py` (köşe birleştirme → dejenere/tekrar temizliği → delik kapama → gövde bazında MeshFix →
  gövde bazında yönlendirme, iç kabukları içe baktırma → isteğe bağlı manifold3d birleştirme).
  Gerçek veri (D.va parçaları): sorun manifold olmayan kenarlardı (4–31 adet); onarım sonrası hepsi
  temiz, hacim değişimi ≤ %0.5. Performans notu: büyük parçalarda 11–13 s → Faz 11.0'a eklendi.
  Test: 8 geçti (bozuk fixture'lar: delik, ters/tutarsız yönler, çorba+dejenere, boşaltma iç kabuğu, birleştirme).
- **3.3 Overhang + ada tespiti** — `analysis.overhang_severity/overhang_mask` (Tango "kritik açı" anlamında;
  plakaya oturan yüzler hariç), `analysis.find_islands` (kaba ızgarada katman rasterizasyonu + bağlı
  bileşenler; alttaki katmanla örtüşmeyen bölge = ada; konum/z/alan döner). dva-head desteksiz: 34 ada
  0.5 s'de. **Gözlem:** Tango'nun desteklediği D.va plaka 2'de de 20–24 küçük ada (≤0.46 mm², z 5–12 mm)
  kalıyor → Tango küçük adaları tolere ediyor olabilir; 4.1/4.4'te eşik kalibrasyonunda kullanılacak.
  Test: 5 geçti.
- **3.4 Mesh azaltma + küçük kabuk filtresi** — `repair.decimate` (VTK quadric; %10'a indirince hacim
  sapması < %2, kapalılık korunuyor), `repair.filter_small_shells` (hacim < 0.5 mm³ kırıntıları siler,
  ters yönlü iç/boşaltma kabuklarını korur). Hata yakalandı: `Trimesh.split()` varsayılan `repair=True`
  iç kabuk yönünü bozuyor → `repair=False`. Test: tüm paket geçti.
- **4.1 Ankraj noktaları** — `core/supports/points.py`: yerel minimumlar (öncelikli), adalar (yukarı ışınla
  yüzeye oturtulmuş), overhang yüzeylerinde alan ağırlıklı örnekleme + alttan yukarı açgözlü seyreltme
  (ankraj mesafesi 3.5 mm, kritik açı 45° — Tango varsayılanları). Gerçek parçalar: dva-head 62 ankraj
  (1.7 s), meka-cockpit 57 (0.3 s). Test: 6 geçti (alt yüz kapsama ≤ 1.15×mesafe, sivri uç, dik duvar).
- **4.2 Çubuk destek geometrisi** — `core/supports/geometry.py`: uç (modele 0.2 mm gömülü, 0.48→0.8 mm koni,
  Tango "Top part connection" değerleri), gövde (1.0 mm), ayak (2.0 mm koni) ya da alttaki model yüzeyine
  ters uçla oturan model-üstü destek; gövde yolu 5 ışınla (merkez + yarıçap+boşluk ofsetleri) çarpışma
  kontrolünden geçer. Gerçek parça meka-cockpit: 57 çubuk 0.7 s; adalar 6 → 2 (kalanlar 0.02 mm², boşaltılmış
  iç tavanda — Faz 7'de iç destek/boşaltma ile ele alınacak). Görsel kontrol: ekran görüntüsü alındı.
  Test: 5 geçti (desteklenen kutuda ada kalmıyor, model-üstü destek, uç/ayak genişlikleri).
- **4.3 Taban + Z kaldırma + otomatik destek hattı** — `core/supports/base.py`: taban tipleri izdüşüm
  (ayak tamponlarının birleşimi, boşluk kapatma) / dışbükey / yok; 0.5 mm pah; ayaklardan uzak delikler
  (perforasyon); `auto_support()` = Z kaldırma (6 mm, Tango) → ankraj → çubuk → taban. CLI'ye
  `--repair --supports --z-lift --anchor-spacing` eklendi → **komut satırından model → desteklenmiş .goo**.
  Gerçek parça dva-head: 55 çubuk (3 model-üstü), 1.9 s; adalar 34 → 11, 7 ankraj kurulamadı
  (altında model var) → Faz 11.1'e "destek doğrulama turu" eklendi. Görsel kontrol yapıldı.
  Test: 10 geçti.
- **4.4 Tango desteklerinden kalibrasyon** — Kayıt biçimini çözmek yerine D.va'daki 19 parçanın Tango destek
  mesh'leri geometrik ölçüldü (modele 0.8 mm yakın destek köşeleri 0.7 mm'de kümelendi = temas noktası;
  gövde kesiti 0.02 mm ızgarada rasterize). Sonuç (3810 temas): komşu temas mesafesi medyan **1.38 mm**,
  gövde çapı medyan **1.26 mm**, taban ≈ **0.5 mm**, model alt z = **5.0 mm** (tüm parçalar).
  Ankraj mesafesi taraması: 2.0 mm → temas sayısı Tango'nun medyan **0.96×**'i (1.5 → 1.47×, 2.5 → 0.68×).
  **Varsayılanlar güncellendi:** ankraj 3.5→2.0 mm, gövde 1.0→1.25 mm, Z kaldırma 6→5 mm, taban 1.0→0.5 mm.
  Not: ekran görüntüsündeki "Anchor distance 3.5" başka bir profilmiş; kullanıcının başarılı baskıları daha
  sıkı. Yeni varsayılanlarla dva-head: 102 çubuk, 13 küçük ada (≤0.32 mm², Tango plakasındakiyle aynı
  aralık); cockpit: 113 çubuk, 2 ada (0.02 mm²). Test: 106 geçti.
- **4.5 [TASARIM]** — yayın izni beklenirken askıda; 4.6 (MVP arayüzü) 4.5 onayına bağlı. CLI ile MVP hazır.
- **5.1 Otomatik yönlendirme** — `core/orient.py`: 120 Fibonacci yönü + 12 büyük düz yüzey normali; her aday
  azaltılmış mesh'te (≤20k üçgen) overhang alanı, destek hacmi tahmini, en büyük katman kesiti (24 kaba
  dilim, 0.5 mm ızgara) ve yükseklikle puanlanır; adaylar arası normalize ağırlıklı toplam; ≥15° farklı
  en iyi 3 öneri + açıklama. 80k üçgen ~1 s, gerçek parçalar 0.8–3.2 s.
  Kullanıcının Tango yönleriyle karşılaştırma: overhang −27…−74 %, en büyük kesit −7…−57 %, yükseklik +4…+77 %.
  Bilinen sınır: görünür yüzey/estetik puanlanmıyor (kullanıcı yönü bilinçli olabilir) → Faz 11'e not.
  Uygulama: "Yönlendir" aracı plakadaki modelleri en iyi yöne çevirir (geri alınabilir), gerekçe ipucu
  satırında. Test: tüm paket geçti.
- **5.2 Diz / Çoğalt / çoklu plaka** — `core/arrange.py`: raf yerleşimi (büyükten küçüğe, gerekirse 90°
  döndürme, 3 mm aralık + 2.5 mm destek tabanı payı, plaka ortasına hizalama, Z korunur), sığmayanlar
  yeni plakalara taşar; `overlaps()`, `duplicate()`. `commands.SetPlacements` (matris + plaka, geri alınabilir).
  Uygulama: içe aktarmada çakışma varsa otomatik dizme (0.7'deki "üst üste binme" sorunu çözüldü), "Diz" ve
  "Çoğalt" araçları, taşmada plaka sekmeleri otomatik açılır, sekmeye tıklayınca o plaka gösterilir.
  Test: tüm paket geçti.
- **6.1 Akıllı destek** — `supports/geometry.py` yeniden yazıldı: uç yüzey normaline dik (dikeyden ≤45°),
  uç ekseni model içinden geçiyorsa düz aşağı; dikey yol kapalıysa **eğik gövde** (30/45/60°, 12 yön, en kısa
  diz noktası, sonra dikey), olmazsa model-üstü; isteğe bağlı küre temas, plaka sınırı kontrolü.
  `auto_support` → **doğrulama turu** (11.1): destekli modelde ≥0.05 mm² ada kalırsa yukarı ışınla yeni
  ankraj + çubuk, en fazla 3 tur. Gerçek parçalar (ada ≥0.05 mm² / atlanan): dva-head 13→**0** / 10→**0**,
  cockpit 0/0, dva-legs 0/2, dva-body 1/1. Bedel: çubuk sayısı Tango'nun 1.25–1.6×'i, süre 2.6–9 s →
  Faz 11.3 eklendi. Test: 126 geçti.
- **6.2 Ağaç destek** — `supports/tree.py`: plakaya inen çubukların uç-altı noktalarından yukarıdan aşağı
  açgözlü birleştirme (en yakın komşu ≤10 mm, dal açısı ≤35°, ağırlıklı orta nokta, dal ve altındaki dikey
  yolun model çarpışma kontrolü), gövde yarıçapı ağırlıkla büyür, eklem küreleri. `SupportSettings.style =
  "tree"`, CLI `--tree`. dva-head: ayak sayısı 151 → 26, ada (≥0.05 mm²) 0→1. Görsel kontrolde gövdeler
  kalın/köşeli çıktı → büyüme üssü 0.5→0.35, maks yarıçap 1.8→1.2 mm; görünüm iyileştirmesi Faz 11.4'e.
  Not: birleştirilmiş mesh hacmi üst üste binen dalları iki kez sayar (dilimlenmiş hacim doğru).
  Test: tüm paket geçti.
- **6.3 Desteksiz bölge + ankraj düzenleme (çekirdek)** — `AnchorSettings.exclude_faces` (yüz maskesi; kenar/
  köşe noktaları da 0.01 mm yakınlıkla dışlanır) ve `exclude_spheres` (fırça bölgeleri); `add_anchor`
  (yüzeye oturtur, tür "elle"), `remove_near`, `remove_in_box` (Tango CTRL+pencere silme), `move_anchor`.
  `auto_support(anchors=...)`: elle düzenlenmiş ankrajlarla kurulum, doğrulama turu çalıştırılmaz.
  Arayüz tarafı 4.5/4.6 (Destek Modülü) tasarım onayına bağlı. Test: 5 yeni, tüm paket geçti.
- **7.1 İçi boşaltma** — `core/hollow.py`: kendi rasterizer'ımızla voksel doluluk (sıfır olmayan sarım),
  EDT ile duvar kalınlığı, marching cubes + Taubin yumuşatma, iç kabuk ters çevrilip dış kabukla
  birleştirilir (dilimleyici halka olarak doğru doldurur; test). Küçük boşluk parçaları atılır, ince
  parçalar boşaltılmaz. **Kendini destekleyen** seçenek: iki yanlış denemeden sonra doğru koşul
  `erode(boşluk[k-1]) ⊆ boşluk[k]`, yukarıdan aşağı yalnız daraltarak uygulandı → düz tavan yerine 45°
  ters piramit; kutu testinde destek isteyen iç tavan alanı 246 → 40 mm², dikey duvarlı boşluklar korunur
  (dva-legs: 968 → 967 mm³). dva-legs boşaltma 1.0 s, %18 reçine tasarrufu (ince bacak).
  Test: 5 yeni, tüm paket geçti.
- **7.2 Delikler + tuzak/vantuz tespiti** — `core/holes.py`: manifold3d ile yuvarlak ve yarık delik
  (`drill`, `drill_many`), boşaltılmış modelde iç kabuğun en alçak noktalarından plakaya dikey otomatik
  drenaj (`auto_drain_holes`). `find_traps`: katman bazlı — her katmanda modelin çevrelediği 2B delikler →
  3B bileşen; altı katıysa **vantuz** (FEP'e açık cep), üstü de katıysa **reçine tuzağı**; altı açık
  bölgeler zararsız. Test: kapalı küre boşluğu tuzak → drenajla temizleniyor; FEP'e açık kap vantuz,
  ters çevrilince sorunsuz.
  **Dilimleyici düzeltmesi (önemli):** vantuz testi sırasında bir katmanda kontur boşluğu bulundu —
  paylaşılan kenarın düzlemle kesişimi iki üçgende ters uç sırasıyla hesaplandığı için noktalar bit
  düzeyinde farklıydı; tam o y'ye denk gelen tarama satırı kaçıyordu. Kesişim artık uç sırasından bağımsız
  (kanonik sıralama). Tango karşılaştırma testleri dahil 146 test geçti.
- **7.3 Dolgu** — `hollow.infill_mask`: **gyroid** (|sin x cos y + …| < t; kendini taşır, açık hücreli) ve
  **bal peteği** (üçgen kafes Voronoi kenarları → dikey altıgen duvarlar). FCC yerine gyroid seçildi:
  FCC'nin yatay çubukları sarkma yapar. Bulgu: gyroid uzayı iki iç içe labirente böler → boşluk 2 ana
  ağa ayrılır (her birine drenaj gerekir); bal peteği hücreleri kapalıdır (tuzak). Otomatik drenaj ve
  petek pencereleri Faz 11.5'e eklendi. 30×30×24 kutu: gyroid boşluğu ~%20–50 azaltır. Test: tüm paket geçti.
- **8.1–8.2 Boolean, dış yüzey sarma, etiket** — `core/modeling.py`: manifold3d ile birleştir/kesiştir/çıkar
  (manifold olmayan girdi önce otomatik onarılır); `shrink_wrap` (voksel + kapama + iç boşluk doldurma +
  marching cubes, tek dış kabuk); `label` (Windows TrueType → PIL rasterize → OpenCV kontur → shapely
  çokgen → ekstrüzyon, yüzey normaline hizalı kabartma/oyma). Test: 8 yeni, tüm paket geçti.
- **9.1 Proje dosyası + otomatik kurtarma** — `core/project.py`: `.hep` = ZIP (project.json + sıkıştırılmış
  npz mesh'ler; paylaşılan mesh tek kez), atomik kayıt (geçici dosya + os.replace; hata halinde eski dosya
  korunur — test), ileri sürüm reddi. Uygulama: Ctrl+S, `.hep` açma (dosya iletişimi ve sürükle-bırak),
  2 dakikada bir değişiklik varsa `%LOCALAPPDATA%\Hephaistos\autosave.hep`, düzgün kapanış/kaydetmede silinir,
  açılışta "kurtarılsın mı?" sorusu. Test: tüm paket geçti.
- **9.2 Ek dışa aktarma biçimleri** — `formats/zip_png.py` (1..N.png + run.gcode başlığı + preview.png,
  CHITUBOX ZIP benzeri), `formats/uvtools.py` (UVtoolsCmd bulma: UVTOOLS_CMD / PATH / Program Files;
  `convert <girdi> <uzantı> <çıktı>`; yoksa açık kurulum mesajı). CLI çıktı uzantısına göre: .goo, .zip,
  .stl/.3mf/.obj/.ply (desteklerle model), diğerleri .goo + UVtools. Not: bu makinede UVtools kurulu değil →
  gerçek dönüştürme doğrulanmadı (komut yapısı ve hata yolu test edildi). Test: tüm paket geçti.
- **10.1 Windows paketi** — `tools/build_exe.py` (PyInstaller 6.22, onedir, --windowed; VTK/pyvista/trimesh/
  manifold3d/pymeshfix toplu dahil, profiller veri olarak) → `dist/Hephaistos/Hephaistos.exe` (~1 dk 43 s
  derleme, **875 MB**). `--selftest` bayrağı: arayüz + dilimleyici duman testi → paketlenmiş exe "selftest OK".
  Gerçek 3B arayüzle model açılarak 15 s çökmeden çalıştı. `Hephaistos.bat`: paketsiz başlatıcı (pythonw).
  Boyut iyileştirmesi Faz 11.6'ya. `dist/`, `build/` git dışında.
- **11.0 Onarım hızı (kısmi)** — Profil: zamanın ~%50'si MeshFix (tüm gövdeyi baştan işliyor), ~%40'ı
  `check()` içindeki `np.unique(axis=0)`. Yapılanlar: kenar/yüz anahtarları tek int64'e paketlendi;
  **yerel onarım** — manifold olmayan kenarların 2 halka çevresi kesilir, delikler kenar tabanlı döngü
  takibiyle (sıkışma köşeleri dahil) merkezden yelpazeyle kapatılır; MeshFix yalnız bu tutmazsa çalışır;
  ara `check()` çağrıları kaldırıldı. Küçük düzlemsel olmayan deliklerde yelpaze çöküklük yaptığı test
  yakalandı → önce trimesh 3–4 kenarlı tam kapatma, sonra döngü kapatıcı. Sonuç: dva-head 13.5→3.4 s,
  meka-right-leg 6.8→3.0 s, hacim farkı ≤ %0.07; dva-body hâlâ MeshFix'e düşüyor (9.6 s) → 11.7. 166 test geçti.
- **11.2 Görünür yüz koruması** — `orient.candidates(protect_faces=...)`: korunan yüzlerin her aday yönde
  destek isteyecek kadar aşağı bakan alanı "protected" metriği olarak eklenir (ağırlık 5, orijinal
  mesh normalleriyle — azaltılmış mesh indeksleri değiştiği için). Aynı maske `AnchorSettings.exclude_faces`
  ile desteklere de verilebilir (6.3). Test: korunan üst yüz asla aşağı bakmıyor. Arayüz işaretleme aracı
  Destek Modülü tasarım onayına bağlı.
- **11.3 Destek yoğunluğu — hata düzeltmesi** — Fazladan çubukların kaynağı bir hataydı: doğrulama turu
  adaları tabansız destekli modelde arıyordu; 0.5 mm'de başlayan her destek ayağı "ada" sayılıp üstüne yeni
  ankraj ekleniyordu (kokpitte gerçek ada 0 iken +48 çubuk). Model tabanının altındaki adalar artık yok
  sayılıyor. Sonuç (Tango oranı): dva-head 1.25→**0.95**, cockpit 1.45→**1.02**, dva-legs 1.53→**0.97**,
  dva-body 1.61→**1.07**; kalan ada (≥0.05 mm²) 0/0/1/1, süre de düştü (head 5.3→4.8 s). Test: tüm paket geçti.
- **11.4 Ağaç destek görünümü (kısmi)** — dal kesiti 8→12, dal üst ucu %75 inceltilmiş (konik), eklem küreleri
  subdiv 2. dva-head görsel kontrol: dallar daha organik; ağaca katılmayan eğik gövdeli çubuklar hâlâ köşeli
  dikey sütun gibi → 11.8. Test: tüm paket geçti.
- **11.5 Dolgu drenajı** — `holes.drain_every_cavity`: iç kabuğu boşluk ağlarına ayırır, her ağın en alçak
  noktasından plakaya kadar (aradaki duvarları da delerek) dikey delik önerir. Test: 24×24×16 kutu, gyroid ve
  bal peteği dolgu → önce tuzak var, delindikten sonra hiç tuzak yok. Bal peteğinde hücre başına bir delik
  gerekiyor; hücreleri birbirine açan elmas pencereler Faz 11.9'a.
- **11.6 Paket boyutu (kısmi)** — Döküm: vtk.libs 244 MB, cv2 126 MB (40 MB ffmpeg), llvmlite 115 MB (numba),
  PySide6 104 MB. Derleme sonrası güvenli budama (ffmpeg, Qt QML/Quick/PDF, opengl32sw, çeviriler) → 875 →
  **815 MB**. **Ders:** matplotlib'i dışlamak paketi 3B açılışta çökertti (pyvista.plotting.colors ihtiyaç
  duyuyor); 15 s "açık kaldı mı" kontrolü bunu yakalamadı çünkü pencereli exe hata kutusuyla açık kalıyor.
  `--selftest` artık 3B görünüm içe aktarma zincirini de doğruluyor; paket hatasız açılıyor (Traceback 0).
  400 MB hedefi daha derin iş gerektiriyor → 11.10.
- **11.7 Yerel onarım tamamlandı** — dva-body'de kök neden: sıkışma köşesinden iki kez geçen döngü merkezden
  yelpazelenince "köşe–merkez" kenarı 4 üçgende paylaşılıyor → yeni manifold olmayan kenar. Döngü takibi
  tekrar eden köşede alt döngüyü ayırıp ayrı kapatacak şekilde düzeltildi. **D.va'nın 19 parçasının tamamı**
  yerel onarımla temiz: MeshFix'e düşen 0, en uzun 3.2 s (önce 13.5 s), toplam 23.7 s, hacim farkı ≤ %0.32.
  Test: tüm paket geçti.
- **11.8 Ağaçta eğik çubuklar** — Diz noktalı (eğik gövdeli) çubuklar artık ağaca katılıyor: eğik bölüm sabit
  dal, ağaç düğümü diz noktasından başlayıp diğerleriyle birleşebiliyor. Ağaç dışı kalan yalnız model-üstü
  çubuklar. Destek hacmi raporu zaten dilimden (piksel) üretiliyor (.goo başlığı, CLI çıktısı) — ayrı iş yok.
  Test: tüm paket geçti.
- **11.9 Bal peteği elmas pencereleri** — Hücre duvarı orta noktaları (üçgen kafes yarım vektörleri)
  çevresinde |dz| + r_xy < W/2 bölgesi duvardan çıkarılır → 45° kenarlı, kendini taşıyan elmas pencereler
  (W = 0.55·hücre, dikey adım 1.2·hücre). 30×30×20 kutuda kapalı hücre ağı sayısı >4 → ≤2; tek-iki delikle
  tuzak kalmıyor. Varsayılan açık (`honeycomb_windows=True`). Test: tüm paket geçti.
- **Faz 11 araştırması (2026-11-27)** — Plan maddeleri (arayüz onayı bekleyenler hariç) bitti; iyileştirme taraması:
  (1) Slicer'larda ayrılma kuvveti simülasyonu yok (Hackaday, 2026-08) ve başarısızlıkların önemli kısmı büyük
  kesit/peel kaynaklı (Formlabs delaminasyon notu) → **11.11** katman alanı analizi + uyarlamalı kaldırma
  (GOO katman başına parametreleri buna izin veriyor, biz zaten yazıyoruz). (2) Fil ayağı, uzun alt pozlamadan
  → **11.12** alt katman telafisi. (3) Saturn 3 Ultra için resmî ağ API'si yok; topluluk aracı Cassini (SDCP/MQTT,
  Saturn 3 Ultra'da test edilmiş) → **11.13** Wi-Fi gönderme. Kaynaklar: hackaday.com/2026/08/25/anatomy-of-an-sla-resin-printing-disaster,
  formlabs.com/support/Delamination, github.com/vvuk/cassini, raise3d.com/blog/resin-3d-printing-failures-troubleshooting.
- **11.11 Katman alanı analizi + uyarlamalı kaldırma** — `export_goo.analyze_layers`: dilimleme sırasında
  sayılan piksellerden katman alanları; ani sıçrama (≥2× ve ≥50 mm²) ve en büyük kesit raporu; CLI'de
  uyarı olarak basılır. Reçine profilinde `adaptive_lift` açılırsa eşik üstü katmanlarda kaldırma hızı
  düşürülür ve GOO `per_layer_setting` açılır (varsayılan kapalı — firmware'in katman başına hızı uyguladığı
  baskıyla doğrulanmadı). Referans: kullanıcının 3 başarılı D.va baskısında sıçrama 0 (yanlış alarm yok),
  en büyük kesit tabanda. Test: mantar modeli sıçrama yakalanıyor, yavaş kaldırma yalnız geniş katmanlarda.
- **11.12 Fil ayağı telafisi** — Reçine profilinde `elephant_foot: {layers, pixels}` verilirse ilk N katman
  dilimlenirken k piksel elips çekirdekle içe aşındırılır (varsayılan kapalı: desteklenen baskılarda taşma
  yalnız tabanı etkiler). Test: alt katman alanı küçülüyor, üst katmanlar değişmiyor.
  Süreç notu: 11.12 ilk commit'i başarısız bir testle atıldı (`pytest | tail` zinciri çıkış kodunu gizledi);
  test eşiği hesaplanan değere (0.974) göre düzeltildi, ek commit'le 172/172. Döngü artık pytest çıkış
  kodunu ayrı kontrol ediyor.
- **11.13 Wi-Fi gönderme (deneysel)** — `core/printer_net.py`: SDCP keşif (UDP 3000 "M99999"), küçük MQTT
  sunucusu (CONNECT kimlik denetimi, SUBSCRIBE, PUBLISH/PUBACK, PING), yazıcıya "M66666 <port>", CHITUBOX
  açılış sırası (0, 1, 512), 256 yükleme (yazıcı dosyayı bizim HTTP sunucumuzdan MD5 ile indirir), 128 baskı
  başlat. Protokol Cassini'den (MIT) öğrenilip sıfırdan yazıldı. CLI: `hephaistos discover`, `hephaistos send
  x.goo [--printer IP] [--start]`. Test: sahte SDCP yazıcısıyla uçtan uca (keşif → yükleme bayt bayt aynı →
  komut sırası). **Gerçek yazıcıyla doğrulanmadı** — dış cihaza komut gönderdiği için canlı deneme kullanıcı
  onayıyla yapılacak.

## 2026-11-27 — Kullanıcı kararları ve Faz 12
- Kullanıcı: "tasarımı Tango düzenine göre sen karar ver" → 6 bekleyen tasarım maddesi Tango düzeni (A) ile
  kapatıldı; uygulamaları Faz 12'ye taşındı. Wi-Fi canlı testi istenmedi (11.13 kapatıldı). Gerçek deneme
  baskısı kullanıcı tarafından sonra yapılacak. "Ben durdurana kadar devam et; ör. diğer yazıcı ayarları ve
  reçine türleri" → Faz 12: yazıcı/reçine kataloğu, kullanıcı profilleri, maliyet, ardından paneller.
- **12.1 Yazıcı kataloğu** — ELEGOO .goo ailesi eklendi: Mars 5 (4098×2560, 35 µm), Mars 5 Ultra (8520×4320,
  18 µm), Saturn 4 / 4 Ultra (11520×5120, 19×24 µm; Z 210/220), Saturn 4 Ultra 16K (15120×6230, 14×19 µm,
  211.68×118.37×220). Kaynak: ELEGOO ürün sayfaları. `verified: false` — ayna yönü ve katman ek süresi Saturn 3
  Ultra'dan varsayıldı; yalnız Saturn 3 Ultra gerçek baskılarla doğrulandı. `profiles.printers()`, CLI
  `hephaistos printers`, `slice --printer`. Test: tüm profillerde çözünürlük×piksel = ekran boyutu; 16K'da
  dilimleme doğru bitmap boyutu ve alanı veriyor.
- **12.2 Reçine kataloğu** — ABS-like, Su ile yıkanabilir, 8K, Bitki bazlı, Tough eklendi (yoğunluk, kg fiyatı,
  pozlama; Tough'ta yavaş kaldırma). Değerler doğrulanmış "normal" ayardan türetilmiş başlangıç değerleridir
  (`verified: false`) — marka/şişe farkı büyük, kalibrasyon şart. `per_printer` ile yazıcıya özel derin
  birleştirmeli geçersiz kılma; `profiles.resins()`, CLI `hephaistos resins`; `slice --printer` ilgili
  geçersiz kılmayı uygular. Test: katalog tutarlılığı + derin birleşme.
- **12.3 Kullanıcı profilleri** — `%LOCALAPPDATA%\Hephaistos\profiles\{printers,resins}\*.json`
  (HEPHAISTOS_DATA ile değiştirilebilir). Aynı id yerleşik profili gölgeler; silince yerleşik geri gelir.
  `validate` zorunlu alanları, pozitif değerleri ve güvenli id'yi (yol kaçışı yok) denetler; bozuk kullanıcı
  dosyası atlanır, diğer profilleri bozmaz. Kayıt atomik (tmp → replace). `save_user`, `delete_user`.
- **12.4 Reçine maliyeti** — Gram/fiyat zaten GOO başlığına yazılıyordu; `resin_cost` eklendi (profilde
  `price_per_liter` varsa hacimden, yoksa yoğunluk × `price_per_kg`). CLI dilimleme satırı maliyeti gösterir,
  `--price-per-liter` ile geçersiz kılınır; `info` komutu `total_price` gösterir.
- **12.5 Plaka Tanımları penceresi** — `app/plate_settings.py` (Tango düzeni, onaylı renk/yazı tokenları): solda
  yazıcı ve reçine listesi ("doğrulanmadı"/"başlangıç"/"kullanıcı" etiketleriyle), sağda yazıcı bilgisi ve 11
  düzenlenebilir reçine parametresi, altta "Profil olarak kaydet" + İptal + vurgu renkli Uygula. Yazıcı seçimi
  reçinenin `per_printer` değerlerini yükler. Uygula: sahne yazıcısı + 3B plaka/hacim yeniden çizilir, sığmayan
  nesneler uyarılır. Düzeltme: proje açılışı yazıcıyı/reçineyi geri yüklemiyordu — artık reçine verisi projeye
  (`extra.resin_data`) yazılıyor ve açılışta yazıcıyla birlikte geri yükleniyor. Test: diyalog akışı + kayıt
  + proje gidiş-dönüş; 3B modda hacim değişimi duman testi.
- **12.6 Dönüşüm panelleri** — `app/transform_panel.py`: Taşı (X/Y/Z konum — XY merkez, Z alt; Plakada ortala,
  Plakaya indir), Döndür (X/Y/Z açı + Döndür, hızlı ±90°, En büyük yüz aşağı; döndürme sonrası plakada kalır),
  Ölçekle (mm boyut, % oran, Orantılı, Ayna X/Y/Z). Araç düğmesi paneli açar/kapar (Tango gibi vurgulu durum).
  Nesne listesi çoklu seçimli ve seçim yenilemede korunuyor; seçim yoksa plakadaki tüm nesneler. Her değişiklik
  tek geri-al adımı. Düzeltmeler: QGridLayout satır sayısı küçülmediği için her kipte yeni kap; panel boyutu olay
  döngüsünden sonra ölçülüyor; genel QPushButton koyu tema stili eklendi. Test: seçim, taşı+geri al, X+90 (plakada
  kalır), orantılı/serbest/% ölçek, araç kapatma.
- **12.7 Otomatik Onar paneli** — `app/repair_panel.py`: seçili nesnenin sağlık tablosu (11 satır; sorunlu
  değerler vurgu renginde, "Sorun bulunmadı"/"Onarım gerekiyor" durumu), seçenekler (katı yap, küçük kabukları
  sil), vurgu renkli "Otomatik Onar", "Mesh azalt" (% kalsın) ve adım günlüğü. Yeni `SetMeshes` komutu: mesh
  değişiklikleri tek geri-al adımı (matris korunur). Dönüşüm paneliyle aynı yüzen panelde, araç seçimine göre
  içerik değişir. HTML tablo değer sütununu kırptığı için iki sütunlu QGridLayout'a geçildi. Test: delikli kutu
  → onar → su geçirmez → geri al/yinele; ikosfer %25 azaltma; panel geçişi.
- **12.8 Destek Modülü paneli** — `app/support_panel.py`: Çubuk/Ağaç biçimi, ankraj aralığı, kritik açı, uç ve
  gövde genişliği, Z kaldırma, taban türü ve kalınlığı (varsayılanlar Tango kalibrasyonu); "Otomatik Destek"
  seçili nesnelere uygular (yeni `SetSupports` komutu: matris + destek mesh'i tek geri-al adımı), "Desteği
  kaldır" plakaya indirir. Yeniden desteklemede kaldırma birikmez (önce plakaya indirilmiş hâl temel alınır).
  `SetMatrices` artık destekleri hesaba katıyor: saf öteleme destekleri taşır, döndürme/ölçek/ayna kaldırır
  (Tango davranışı), geri al ikisini de geri getirir. Panel geçişi `panels` sözlüğüyle genelleştirildi. Elle
  düzenleme (3B'de nokta ekle/sil) ayrı madde 12.11 olarak eklendi. Test: T-model destekleme, Z=5, taban z=0,
  tekrar destekleme, öteleme/döndürme etkisi, geri al, kaldır.
- **12.9 Boşalt / Delik panelleri** — `app/hollow_panel.py`, iki kip: Boşalt (duvar, dolgu yok/gyroid/bal
  peteği, hücre boyu ve kalınlığı, kendini taşıyan boşluk, otomatik drenaj — dolgulu boşaltmada her boşluk ağına
  ayrı delik) ve Delik/Tuzak (tuzak/vantuz denetimi; her bölgenin en alçak noktasının altından dikey delik).
  İşlemler dünya koordinatında (delikler gerçek Z yönünde), sonuç yerel koordinata çevrilir; `SetMeshes` ile tek
  geri-al adımı. Test: küre boşalt → tuzak bulunur → Delik → tuzak kalmaz → iki geri al ile özgün hacim.
  Bilinen kozmetik: iki form bölümünün alan sütunları hizalı değil.
- **12.10 DİLİMLEME sekmesi** — `app/slice_view.py`: başlıktaki DİLİMLEME sekmesi (veya Dilimle aracı) araç
  çubuğunu ve 3B görünümü gizler, plakayı dilimler. Sol: katmanın LCD önizlemesi (yazıcı çözünürlüğü ≤1600 px
  genişliğe küçültülerek, plaka çerçeveli); dikey katman kaydırıcısı; sağ panel: katman no/Z/kesit alanı/pozlama,
  yazıcı, reçine, katman, yükseklik, süre, hacim, ağırlık, maliyet, peel uyarıları; "Yeniden dilimle" ve vurgu
  renkli "Dışa aktar…" (.goo veya .zip). Boş plakada açıklayıcı boş durum. Düzeltme: görünümün arka plan stili
  alt öğelere yayılıp vurgu düğmesini görünmez yapıyordu → nesne adıyla sınırlandı. 900 katmanlı destekli torus
  dilim+önizleme ~0.1 s. Test: boş durum, 40 katman, alan 200 mm², katman bilgisi, .goo dışa aktarımı, geri dönüş.
- **12.11 Destek elle düzenleme** — Temas noktaları artık nesnede (`SceneObject.anchors`, YEREL koordinatta)
  saklanıyor; böylece öteleme sonrası da geçerli, döndürme/ölçekte destekle birlikte düşüyor (geri al ikisini
  getirir). Destek panelinde "Elle düzenle" (açılır/kapanır): 3B'de sol tık → yüzeye oturtulmuş yeni nokta,
  Shift+tık → 1.5 mm içindeki noktayı sil; her değişiklik desteği aynı kaldırma yüksekliğiyle yeniden kurar ve
  tek geri-al adımıdır. Viewport: `start_picking/stop_picking` (pyvista yüzey noktası seçimi). Hata düzeltmesi:
  `_project_up` hiç ışın çarpmadığında (trimesh `(0,)` boş dizi) çöküyordu — torus elle düzenlemede ortaya çıktı.
  Test: ekle/sil, kaldırma korunur, geri al, öteleme ile taşınma, döndürmede geçersiz kılma; boş çarpma.
  Kutu seçimiyle toplu silme (Ctrl+pencere) henüz arayüzde yok (çekirdekte `remove_in_box` hazır).

## 2026-11-27 — Faz 13 (iyileştirme taraması)
Faz 12 bitti (tüm Tango panelleri uygulandı). Uygulamayı uçtan uca kullanırken eksik kalanlar: nesne
silme/yeniden adlandırma yok (listeden yalnız seçim), araçlar yalnız fareyle açılıyor, dilim önizlemesi
desteksiz adaları göstermiyor (Tango'da kırmızı vurgu var), yeni reçine profilleri "başlangıç değeri" olduğu
için kalibrasyon parçası gerekli, ayarlar dişlisi işlevsiz, ve .exe paketi yeni panelleri içermiyor.
Bu maddeler Faz 13'e eklendi.
- **13.1 Nesne listesi işlemleri** — Sağ tık menüsü (Yeniden adlandır F2 / çift tık, Çoğalt Ctrl+D,
  Gizle/Göster, Sil Del); kısayollar yalnız liste odaktayken çalışır (sayı kutularında Del'i çalmaz). Yıkıcı
  işlemler yalnız gerçekten seçili nesnelere uygulanır (seçim yoksa "plakadaki tümü" varsayılanı burada YOK).
  Gizli nesneler listede soluk "(gizli)" etiketiyle. Yeni `SetAttribute` komutu; hepsi geri alınabilir.
- **13.2 Araç kısayolları** — M taşı, R döndür, S ölçekle, H onar, U destek, B boşalt, O yönlendir, A diz,
  Ctrl+E dilimle; Esc açık paneli (ve elle destek düzenlemeyi) kapatır, DİLİMLEME'de HAZIRLIK'a döner. Araç
  ipuçlarında kısayol yazıyor. Harf kısayolları metin/sayı kutularında yazarken tetiklenmez (Qt önceliği).
- **13.3 Dilim önizlemesinde ada vurgusu** — Her katmanda, alttaki katmanla (1 px genişletilmiş) hiç örtüşmeyen
  bağlı bölgeler "desteksiz ada" sayılır; ilgili katmanda vurgu renginde (Tango'daki kırmızı) çizilir, yan
  panelde sayısı ve ilk katmanlar listelenir. İlk denemede gerçek D.va plakasında (başarıyla basılmış) 8 katmanda
  ada çıktı — tam çözünürlükte kontrol edince 5'i önizlemenin kaba pikselinde ince detayların kopuk görünmesinden
  kaynaklanan SAHTE adaydı. Çözüm: önizleme yalnız aday bulur, aday katman yazıcı çözünürlüğünde yeniden
  rasterleştirilip doğrulanır (≥0.5 mm²; kullanıcının baskılarında ≤0.46 mm² adalar tolere edilmişti). D.va
  plakasında kalan 3 katmandaki gerçek adalar (0.56–8.8 mm²) Tango baskısında da vardı ve baskı başarılıydı —
  uyarı bilgilendirme amaçlı. Hızlı yol: alttakinin dışına taşan piksel yoksa bağlı bileşen analizi atlanır.
  Performans: D.va 1831 katman açılışı ~13 s (6 s dilimleme) → 13.7 maddesi eklendi.
- **13.4 Kalibrasyon parçası** — `core/calibration.py` (özgün tasarım, 40×24×11 mm): Ø0.3–1.2 mm pim dizisi
  (kopan en ince pim → pozlama düşük), tabandan Ø0.4–2.0 mm delikler (kapanan → pozlama yüksek), 0.2–1.0 mm ince
  duvarlar, 1–5 mm desteksiz kademeli çıkıntılar. CLI `hephaistos calibration -o k.stl`; uygulamada Plaka
  Tanımları → "Kalibrasyon parçası ekle" (seçili yazıcı/reçineyi uygular ve parçayı plakaya ekler; ipucu satırında
  ölçüler). Test: su geçirmez; Saturn 3 Ultra çözünürlüğünde her delik merkezi boş, en ince 0.3 mm pim dahil her
  pim LCD'de dolu.
- **13.5 Ayarlar penceresi** — `core/settings.py` (settings.json: varsayılan yazıcı/reçine, otomatik kayıt dk
  (0 = kapalı), son 8 proje; bozuk dosya → varsayılanlar, atomik yazım) + `app/settings_dialog.py` (başlık
  çubuğu dişlisi). Uygulama açılışta varsayılan profilleri yükler (silinmiş kullanıcı profili → yerleşik), proje
  kaydet/aç son projelere eklenir, listeden çift tıkla açılır. Test yalıtımı: conftest'te otomatik fixture ile
  her test ayrı HEPHAISTOS_DATA kullanır — testler artık kullanıcının gerçek ayar/son proje dosyasına yazamaz.
- **13.6 Paket** — `dist/Hephaistos/Hephaistos.exe` yeniden üretildi (815 MB). Selftest genişletildi: artık
  gecikmeli içe aktarılan pencereleri (Plaka Tanımları, Ayarlar), kalibrasyon parçası + otomatik destek,
  boşaltma + tuzak denetimi ve DİLİMLEME önizlemesini paket içinde çalıştırıyor → "selftest OK"; 3B açılış
  20 s boyunca hatasız çalıştı (timeout ile kapatıldı).
- **13.7 DİLİMLEME açılışı** — Analiz arayüzden ayrıldı (`analyze_plate`: dilimle + önizleme alanları + peel +
  doğrulanmış adalar) ve görünür pencerede arka plan iş parçacığında çalışıyor ("Dilimleniyor…", dışa aktar
  kilitli; numba nogil). Eski sonuçlar nesil sayacıyla yok sayılır. Sahne değişmediyse (mesh özeti + yazıcı +
  katman kalınlığı anahtarı) yeniden dilimlenmez. Gerçek D.va plakası (1831 katman): arayüz donması 13 s →
  0.46 s; sonuç 13 s sonra gelir; sekmeye geri dönüş 0.44 s (önbellek). Toplam süre aynı (dilimleme 6 s
  baskın) — gerçek hızlandırma için dilimlemenin paralelleştirilmesi ayrı iş.

## 2026-11-27 — Faz 14 (iş akışı taraması)
Faz 13 tamamlandı. Uçtan uca akışta kalan eksikler: araç çubuğundaki "Geçmiş" düğmesi hiçbir şey yapmıyor;
dışa aktarma ana iş parçacığında (büyük plakada donma); çok plakalı projelerde plakalar tek tek dışa
aktarılıyor; dilimleme tek iş parçacığında 6 s (D.va); AA çekirdekte var ama arayüzde yok. Faz 14'e eklendi.
- **14.1 Geçmiş paneli** — Araç çubuğundaki "Geçmiş" düğmesi artık yüzen panelde geri-al yığınını listeliyor
  ("Başlangıç" + adımlar; geri alınmışlar soluk, geçerli konum seçili). Bir adıma tıklayınca `UndoStack.goto(n)`
  ile o ana dönülür (ara adımlarda görünüm yenilenmez, sonda tek yenileme); sonraki adımlar yinelenebilir kalır.
  Test: üç taşıma → iki adım geri → ileri sar → başlangıç (içe aktarma da geri alınır).
- **14.2 Arka planda dışa aktarma** — `export_async(jobs)`: .goo/.zip yazımı iş parçacığında; yan panelde
  vurgu renkli ilerleme çubuğu ("katman i/n", çok iş varsa "k/m · katman i/n"), bitince ipucu satırında dosya
  adları, hata olursa metni. Çalışırken dışa aktar düğmeleri kilitli. Sinyaller Qt kuyruklu bağlantıyla ana
  iş parçacığına geçer.
- **14.3 Tüm plakaları dışa aktar** — Birden çok plaka varsa görünen düğme: her dolu plaka için ayrı dosya
  (`ad_plaka1.goo` …), boş plakalar atlanır, geçerli plakanın hazır dilimi yeniden kullanılır, tek ilerleme
  çubuğunda sırayla. Test: 3 plakalı projede 2 dosya, 40'ar katman, boş plaka dosyası yok.
- **14.4 Paralel dilimleme** — `slice_mesh`: üçgenler iş parçacığı sayısı kadar parçaya bölünüp mevcut nogil
  `_slice` çekirdeği eşzamanlı çalıştırılıyor (parça sırasıyla birleştirme → yüz sırası korunur); argsort yerine
  numba kararlı sayma sıralaması (`_bucket`). D.va plakası (3.8 M üçgen, 46 M kesit parçası): 5.1 s → 1.46 s,
  sonuç tek iş parçacıklı sürümle bit düzeyinde aynı (test). DİLİMLEME sekmesi toplamı 13 s → 8.8 s; kalan
  süre önizleme rasterleştirme + ada doğrulama (sonraki iyileştirme adayı). Tango karşılaştırma testleri geçiyor.
- **14.5 Kenar yumuşatma (AA)** — Plaka Tanımları'na "Kenar yumuşatma" seçimi (Kapalı / 2× / 4× alt
  örnekleme) eklendi; reçine verisine `anti_aliasing` + `anti_aliasing_level` olarak yazılır, projeyle saklanır
  ve pencere yeniden açıldığında geri okunur. GOO doğrulaması: 2× ile dışa aktarılan Ø10 mm silindir katmanında
  kenarlarda >100 gri ton pikseli, başlıkta anti_aliasing_level=2, gri değerlerle ağırlıklı alan πr²'ye 1 mm²
  içinde eşit (RLE gri kodlaması gidiş-dönüş doğru). Yazıcıda gerçek baskı denemesi yapılmadı.
- **14.6 Paket** — Yeniden üretildi (815 MB); genişletilmiş selftest OK, 3B açılış 20 s hatasız.

## 2026-11-27 — Faz 15 (tarama)
Araç çubuğunda hâlâ "henüz uygulanmadı" diyen araçlar var: Parçayı Dışa Aktar, Etiket, Petek, Boolean —
çekirdek işlevleri (mesh_io.save, modeling.label/boolean, hollow honeycomb) hazır, yalnız arayüz eksik.
Kullanıcının elindeki tüm baskılar Tango .vxp projeleri; okuyucumuz var ama uygulamaya içe aktarma yok.
DİLİMLEME açılışında kalan 7 s önizleme rasterleştirmesi tek iş parçacığında. Faz 15'e eklendi.
- **15.1 Parçayı Dışa Aktar** — Araç artık çalışıyor: seçili (yoksa plakadaki) görünür nesneler dünya
  koordinatında (Z kaldırma dahil) STL/OBJ (tek birleşik mesh) veya 3MF (her nesne ayrı gövde) olarak; destekli
  ya da yalnız model seçeneğiyle. Test: destekli > model hacmi, model 1000 mm³ ve z=5, 3MF'de 2 gövde.
- **15.2 Etiket** — `app/modeling_panels.py` LabelPanel: metin, yükseklik, derinlik, kabartma/oyma, yüzey
  (Ön/Arka/Sol/Sağ/Üst). Yazı, seçilen yönden modelin merkezine atılan ışının çarptığı yüzeye o yüzeyin
  normaliyle yerleşir (dünya koordinatında, sonuç yerel koordinata). Test: kabartma hacmi artırıp −Y'ye taşar,
  üstten oyma hacmi azaltır, geri al.
- **15.3 Boolean** — BooleanPanel: listede seçili iki nesne (üstteki A), birleşim/fark/kesişim; sonuç A'ya,
  B silinir, A'nın desteği geçersizleşir — hepsi yeni `Batch` komutuyla tek geri-al adımı. Test: 30×10×10
  kutudan iç içe kaydırılmış eşi çıkarılınca hacim 1000 mm³, geri al ile B ve hacim geri gelir.
- **15.4 Petek** — Araç, Boşalt panelini bal peteği dolgu ön ayarıyla açar.
  Araç çubuğunda artık "henüz uygulanmadı" diyen araç kalmadı.
- **15.5 Tango .vxp içe aktarma** — Dosya aracı / sürükle-bırak .vxp kabul ediyor: her Tango plakası ayrı
  plaka sekmesine (boş sahnede 1'den, değilse mevcutların arkasına), modeller Tango'daki konumlarıyla ve
  Tango destekleriyle gelir; otomatik dizme bu durumda çalışmaz (yerleşim bozulmasın); tek geri-al adımı.
  `VxpProject.scene_items()`. Test (gerçek D.va.vxp, salt okunur): nesne ve plaka sayıları, her plakanın sınırları
  Tango plaka mesh'iyle 1e-4 mm içinde aynı, destekler var, proje adı, geri al. Düzeltmeler: içe aktarma geri-al
  kaydı `scene.add` dışından gelen nesnelerde `list.remove` hatası veriyordu; yama sırasında silinen
  `drop_selected_to_plate` başlığı tam test takımıyla yakalanıp geri kondu.
- **15.6 Paralel önizleme** — `analyze_plate`: katmanlar iş parçacıklarına bölündü (her parça "önceki
  katmanı" kendi başlangıcından bir önce kurar → sıralı sürümle aynı sonuç; test ile doğrulandı), ada adaylarının
  tam çözünürlük doğrulaması da paralel. D.va plakası DİLİMLEME açılışı: 13 s (13.3) → 8.8 s (14.4) → 4.0 s.
  Sonuçlar (alanlar, gerçek adalar 134/367/375) değişmedi.
- **15.7 Paket** — Yeniden üretildi; selftest OK, 3B açılış hatasız.

## 2026-11-27 — Faz 16 (tarama)
Araçların tümü uygulandı. Kullanıcı deneme baskısını kendisi yapacak: uygulamanın nasıl kullanılacağını
anlatan Türkçe bir kılavuz yok (en önemli eksik). Tango'da olup bizde olmayan görsel çıkıntı analizi ve ölçüm
aracı hâlâ eksik. CLI .hep/.vxp projelerinden dilimleme yapamıyor. Faz 16'ya eklendi.
- **16.1 Kullanım kılavuzu** — `docs/KULLANIM.md` (Türkçe): başlatma, ekran düzeni, 8 adımlı tipik akış,
  araç/kısayol tablosu, yazıcı/reçine doğrulama durumu, kalibrasyon parçasının yorumu, ilk baskı kontrol
  listesi, CLI ve sık sorunlar. Başlık çubuğundaki "?" düğmesi kılavuzu uygulama içinde açar (QTextBrowser
  markdown); pakete `docs/` olarak eklendi. Test: kılavuz açılır ve kılavuzdaki tüm kısayollar gerçekten tanımlı.
- **16.2 Çıkıntı görselleştirmesi** — Destek panelinde "Çıkıntıları göster": kritik açıya göre destek isteyen
  üçgenler (`overhang_mask`, plakaya oturan taban hariç) 3B'de vurgu renginde boyanır (hücre skaleri + iki renkli
  harita); kritik açı değişince anında güncellenir. Görünüm değişikliği projeyi "değişti" saymaz. Test:
  T-modelde yalnız aşağı bakan kanat altları işaretli, taban işaretsiz; 3B duman testi.
- **16.3 Ölçüm aracı** — Araç çubuğuna "Ölç" (yeni cetvel ikonu, kısayol `D`): 3B'de iki yüzey noktasına
  tıkla → mesafe (büyük punto) ve ΔX/ΔY/ΔZ; noktalar vurgu renginde küre + çizgi; üçüncü tık yeni ölçüm;
  başka araca geçince/kapatınca seçim modu kapanır ve işaretler silinir. Kılavuza eklendi. Test: 3-4-12 → 13 mm,
  sıfırlama, araç değişiminde temizleme; 3B duman testi.
- **16.4 CLI proje dilimleme** — `hephaistos slice proje.hep|tango.vxp [--plate N | --all]`: .hep projesinden
  plakayı konum ve desteklerle dilimler; `--all` her dolu plakayı `ad_plakaN.goo` olarak yazar (boş plakalar
  atlanır). `--printer/--resin` verilmezse .hep projesinin yazıcısı ve kayıtlı reçine verisi kullanılır; açık
  bayrak önceliklidir. Test: 3 plakalı (biri boş) Mars 5 Ultra projesi → 2 dosya, doğru katman sayısı,
  çözünürlük 8520 ve projedeki 3.3 s pozlama; `--printer` geçersiz kılması.
- **16.5 Paket** — Yeniden üretildi; kılavuz pakette (`_internal/docs/KULLANIM.md`), selftest OK, 3B açılış hatasız.

## 2026-11-27 — Faz 17 (tarama)
Kullanılabilirlikte en büyük boşluk: nesneler yalnız listeden seçilebiliyor, 3B görünümde tıklayıp seçmek
mümkün değil ve seçili nesne görsel olarak ayrışmıyor. Destek kalitesi ancak DİLİMLEME'de görülüyor; Destek
panelinde doğrulama raporu olmalı. Yazıcı ekranındaki .goo önizlemesi şu an düz ayak izi — Tango 3B görünüm
koyuyor. Faz 17'ye eklendi.
- **17.1 3B'de tıklayarak seçim** — Viewport varsayılan etkileşimi nesne seçimi (pyvista aktör seçimi →
  nesne kimliği); Ctrl+tık ekler/çıkarır, boşluğa tık temizler. Nesne listesiyle tek kaynak (liste seçimi);
  seçili nesneler aktör yeniden kurulmadan `MODEL_SELECTED` renginde. Ölç/elle destek gibi nokta seçen araçlar
  kapanınca seçim etkileşimi geri gelir. Kılavuz güncellendi. Test: tek/çoklu/çıkarma/temizleme; 3B'de renk
  doğrulandı (#b8bbff) ve ölçüm sonrası seçim geri yüklendi. Gerçek fare tıklaması offscreen'de denenemedi.
- **17.2 Destek doğrulama raporu** — `verify_support(model, destek)`: destekli modelde (taban altı hariç) hâlâ
  desteksiz başlayan adalar (≥0.05 mm², Tango baskılarında tolere edilen eşik). Destek paneli otomatik üretim ve
  her elle düzenlemeden sonra "desteksiz ada kalmadı ✓" ya da vurgu renginde "N ada (toplam alan, en alttaki z)
  — Elle düzenle ile nokta ekleyin" gösterir; DİLİMLEME'ye geçmeden görülür. Test: T-modelde otomatik destek
  sonrası ada yok; desteksiz hâlde adalar raporlanır.
- **17.3 .goo 3B önizleme** — `core/preview.py`: pencere/GPU gerektirmeyen yazılımsal işleyici (iş
  parçacığında çalışır): yüzeyden 600 bin nokta örnekleme, izometrik ortografik izdüşüm, 3×3 serpme ile derinlik
  sıralı yazım (öndeki asla ezilmez), Lambert + ortam ışığı; model lavanta, destek mercan. İlk deneme seyrek
  örneklemede arkadaki desteklerin modelin içinden sızmasını gösterdi → yoğunluk + 3×3 serpme + merkez öncelikli
  derinlik ile giderildi (D.va plakası 0.28 s, temiz görüntü). `export_goo(preview_meshes=(model, destek))`;
  DİLİMLEME dışa aktarımları plaka parçalarını (`Scene.plate_parts`) geçirir; hata olursa ayak izi önizlemesine
  düşer. Test: 3B gölgelendirme (≥2 yüz tonu), .goo içindeki büyük önizleme dolu.
- **17.4 Paket** — Yeniden üretildi; selftest OK, 3B açılış hatasız.

## 2026-11-27 — Faz 18 (tarama)
Özellik seti Tango düzeyine geldi; asıl risk artık gerçek, büyük verilerdeki davranış. Kullanıcının tüm Tango
projeleriyle uçtan uca (içe aktar → dilimle → .goo) otomatik bir duman testi ve 3.8 M üçgenli projelerde
geri-al yığınının bellek kullanımı denetlenmeli. Faz 18'e eklendi.
- **18.1 Duman testi (yarım)** — `tools/smoke_all.py` yazıldı: 12 Tango projesinin her plakası → içe aktarma →
  analyze_plate → .goo (geçici klasör) → geri okuma; eşleşen Tango .goo ile katman sayısı + orta katman IoU;
  rapor `docs/smoke_report.md`. İlk çalıştırma, sistem belleği kritik düşük olduğu için Claude Code tarafından
  arka planda durduruldu (ilk plaka bitmeden, çıktı yok). Kural gereği kendiliğinden yeniden başlatılmadı;
  kullanıcı onayıyla, makinede yeterli boş bellekken çalıştırılacak. Bu durum 18.2 (bellek denetimi) maddesinin
  önemini de gösteriyor: betik tüm projeyi tek seferde belleğe alıyor.

## 2026-11-28 — Otomatik destek: çökme, hız ve kalite
Kullanıcı: "Otomatik destek atarken çöküyor" → "hızlandırmak ve oto desteği geliştirmek için yapabildiğin her şeyi yap".
- **Çökme (18.4)** — Üretim arayüz iş parçacığındaydı; D.va meka-right-leg (350 k üçgen) 313 s sürüyor, Windows
  pencereyi "yanıt vermiyor" sayıp kapatıyordu. Otomatik Destek ve elle düzenleme artık arka planda (kuyruklu);
  yakalanmamış hatalar `%LOCALAPPDATA%\Hephaistos\crash.log` + ileti.
- **Işın kesişimi** — `core/supports/raycast.py`: numba, düzgün 3B ızgara + Amanatides–Woo DDA, erken çıkış,
  `nogil` + iş parçacığı havuzu (numba'nın paralel katmanı başka iş parçacığından eşzamanlı çağrıda süreci
  düşürebildiği için kullanılmadı). trimesh/rtree'nin yerini aldı: eğik gövde araması 20 s → <0.5 s. Önbellek
  içerik anahtarlı (world_mesh() her çağrıda yeni nesne). Ayrıca `closest_point` (elle düzenlemede her tıklamada
  rtree kurulmuyordu: 0.9 s → ms).
- **Ada tespiti** — `analysis.find_islands` numba'da: taşkın yalnızca bu katmanda yeni beliren piksellerden
  başlar ve alttaki katmana değince bırakılır (iş, katman alanıyla değil büyüyen kenarla orantılı); katman
  grupları iş parçacıklarında. Eski cv2 sürümüyle bit düzeyinde aynı sonuç (testte referans + D.va parçaları);
  bacakta 2.5 s → 0.23 s. Model bir kez dilimlenir; doğrulama turları yalnızca destek uçlarını (modele değen
  vekiller, "destek pikseli içeren bileşen desteklidir") ve yalnızca kalan adaların katmanlarını sınar; son
  rapor basılacak tam geometride yapılır ve sonuçla döner (panel ikinci kez hesaplamaz).
- **Toplu geometri** — kesik koniler/küreler numpy ile tek seferde (dikey çubuklar eskisiyle bit düzeyinde aynı).
- **Kalite hataları (eskiden beri vardı, ölçümle bulundu)**:
  1. Modele oturan çubuğun yüksekliği 5 ışınlık sütunun en yüksek çarpmasından alınıyor, ters uç oradan sabit
     0.7 mm iniyordu → eğimli yüzey/çıkıntı kenarında uç havada (body-back: 208 model-üstü çubuktan 74'ü,
     6.8 mm'ye kadar). Kalan 25 adanın 23'ü bu uçlardı. Artık merkez yüzeye kadar iner; merkez ile sütun tepesi
     arasında > 1 mm fark varsa oraya oturulmaz, eğik gövdeyle tabana ya da modelin düz bir yerine inilir.
  2. Uç yönü engelliyken sınanmadan düz aşağı dönülüyordu → uç altı modelin içine düşüp gövde katının içinden
     geçerek aşağı bakan yüze "oturuyordu" (bacak: 386 çubuktan 40'ı; kalan adaların hepsi). Artık normal →
     düz aşağı → kısaltılmış uç sırayla ışınla sınanır; oturulan yüz yukarı bakmalı.
  3. Ada ankrajı ağırlık merkezinden atılıyordu (halka/hilal adada boşluğa düşer) → adanın üzerindeki temsil
     pikselinden, katman aralığıyla sınırlı ışın.
  Son çare: başka yol yoksa kısa gövdeli / daha engebeli iniş (atlamaktan iyi).
- **Ölçümler** (çubuk biçimi; önce → sonra): body-back 30 s → 0.7 s, kalan ada 25 → 2 (0.11 mm²), atlanan
  40 → 16; sol bacak 313 s → 1.7 s, kalan ada 89 → 0; leğen (ağaç biçimi) 42 s → 0.6 s; 2b Base2 (1.67 M üçgen)
  4.7 s. Tüm D.va projesi uygulamada (3 plaka, 19 nesne) 13.8 s, arayüzde en uzun duraksama 185 ms (bilgi
  paneli her geçmiş değişikliğinde tüm dünya mesh'lerini kopyalayıp hacim + su geçirmezlik hesaplıyordu: 1.4 s →
  `SceneObject.world_volume`, kopyasız). Kalan atlananlar çoğunlukla < 0.8 mm'lik yarıklar (alttaki yüzeye
  ortanca 0.25 mm): oraya destek konamaz, gerekmez.
- **Isınma** — numba çekirdekleri güncellemeden sonraki ilk açılışta ~8 s derlenir; uygulama açılırken arka
  planda küçük bir kutuyla ısıtılır, önbellek `%LOCALAPPDATA%\numba\Cache`.

## 2026-11-29 — Faz 19: yazıcı/reçine kataloğu, rakiplerden öğrenilenler
- **Araştırma** (`docs/05-recine-yazici-arastirmasi.md`). Topluluk tavsiyeleri yalnızca hangi profillerin
  ekleneceğini seçmek için kullanıldı; sayılar üretici kaynaklarından alındı: ELEGOO resmî tablosu, Siraya
  Tech'in Saturn 3 Ultra Chitubox profil dosyası (indirilip `.cfg` ayrıştırıldı) ve Liqcreate'in S3U sayfası.
  Yazıcı ekran/hacim değerleri UVtools'un PrusaSlicer yazıcı `.ini` dosyalarından alındı. Bu tanımların
  hepsinde yön ve ayna, doğrulanmış S3U ile aynı (landscape, mirror_x=1), bu yüzden ayna ayarı S3U'dan alındı.
- **Profil semantiği** — `motion_defaults` (yazıcı) + `motion_printer` (reçine, varsayılan saturn3ultra):
  reçinenin kaldırma/geri çekme değerleri başka bir yazıcı için ayarlanmışsa seçilen yazıcının ELEGOO
  değerleri uygulanır. Sıra: taban → yazıcı hareketi → reçine `per_printer` (en son, kazanır). S3U'da hiçbir
  şey değişmez (doğrulanmış normal profil aynen).
- **Biçim** — yazıcı `format` alanı (goo | pwsz | pm7m | pm4u | ctb). Dışa aktarma `.goo` yazar; hedef başka
  bir uzantıysa UVtools ile dönüştürür ve ara `.goo`'yu siler (`SliceView.write_file`, arayüz ve arka plan
  iş parçacığı aynı yolu kullanır). UVtools bulunamazsa hata ipucu satırında gösterilir, `.goo` kalır.
- Saturn 4 Z hacmi 210 → 220 mm düzeltildi (UVtools tanımı).
- Kullanıcının 12 Tango projesindeki betikler tarandı: kullanıcının kendi oluşturduğu tek betik "Anycubic Standart Reçine - Gri" (shadowhearth.vxp, etkin değil) → `anycubic_standard_grey` (doğrulanmadı). Tango'nun "Fast resin fast mode" betiği ELEGOO Rapid Standard tablosuyla aynı (1.8/35 s, 0.1 mm).
- Bilerek eklenmeyenler: Saturn 5 Ultra (resmî ölçü yok), Phrozen Aqua 8K / Sunlu (S3U için resmî değer
  yok), UniFormation GKtwo (UVtools'ta ayrı `GKTWO` biçimi; `convert` yalnız son uzantıyı kullandığı için
  yanlış biçim üretebilir).
- Reçine 6 → 21. 269 test geçiyor (+4: yeni katalog ve biçim, hareket birleşme sırası, kaynaklı reçine tutarlılığı
  (kaldırma = geri çekme toplamı, pozlama aralıkta), UVtools dönüştürmeli dışa aktarma).

- **19.6 Destek betikleri** — Onaylı tasarımın §2'si "minyatür/figür profilleri → Destek panelindeki Betik listesi" diyordu, ama panelde böyle bir liste yoktu. Tango'nun *Run Support Script* listesi gibi tek seçimde 8 değeri dolduruyor. Yerleşik betikler Tango'ya kalibre varsayılandan türetildi: *Minyatür · hafif iz* ucu 0.35 mm, gövdeyi 1.0 mm, aralığı 1.6 mm, Z kaldırmayı 3 mm yapıyor (daha çok ama daha ince temas, daha küçük iz). *Büyük parça · ağır* ucu 0.6 mm, gövdeyi 1.6 mm, aralığı 2.4 mm, açıyı 40°, tabanı 0.8 mm yapıyor. Bu değerler başlangıç noktası, baskıyla doğrulanmadı. Kullanıcı betikleri profillerle aynı klasörde saklanıyor, aynı id yerleşiği gölgeliyor, bozuk dosya listeyi bozmuyor. Bu arada Tango'nun "delikli taban plakası" özelliğinin bizde zaten olduğu görüldü (`BaseSettings.perforate`).

- **19.5 Tek tık hazırla (tasarım A onaylı)** — CHITUBOX ChituAction benzeri. İşlem hattı (`core/prepare.py`) nesne kopyaları üzerinde arka planda çalışıyor, sonuç tek `SetObjectStates` komutuyla uygulanıyor; Durdur ya da hata olursa sahne değişmiyor. Diz, Destek'ten önce çalışıyor: dizmede yapılan 90° döndürme dünya koordinatındaki destekleri geçersiz kılıyor. Diz için `place_new` kullanılıyor (seçili nesneler diğerlerini oynatmadan yerleşiyor). Bu sırada bulunan hata: `SetPlacements` (Diz) destekli nesneyi taşırken destekleri yerinde bırakıyordu; artık ötelemede taşıyor, döndürmede kaldırıyor (SetMatrices ile aynı kural). `transform_anchors` çekirdeğe taşındı. Görsel denetim gerçek yazı tipiyle çizilerek yapıldı: duvar kutusu genişletildi, özet metni paneli büyütüyor.

- **19.8 3B kesit görünümü** — Onaylı düzende sağda duran ama hiçbir yere bağlı olmayan kaydırıcı bağlandı (Lychee kesit çubuğu / PreForm kesit aracı). Kesit, mesh'e dokunmadan VTK eşleyici kırpma düzlemiyle yapılıyor, bu yüzden anında ve geri alınabilir. Kesit açıkken eklenen nesneler de kırpılıyor. Görsel denetim boşaltılmış kürede yapıldı (duvar + iç boşluk + destek). Kapak (kesit yüzeyi dolgusu) yok: içi boş görünür, amaç da bu.

- **19.9 Pozlama merdiveni** — UVtools'un Exposure Finder'ı aynı katmanda birden çok pozlamayı aynı z'de kaldırmasız alt katmanlarla basıyor; bu yazıcı yazılımına bağlı ve bizim donanımda denenmedi. Onun yerine güvenli yol seçildi: pozlama Z bantları boyunca değişiyor, yani yalnız katman başına pozlama kullanılıyor (GOO bunu zaten geçiş katmanlarında kullanıyor). Bantlar alttan üste azalıyor: az pozlanan bant koparsa yalnız üstü kaybolur ve kopma yeri alt sınırı gösterir. Ölçülebilir göstergeler: 10 mm blok genişliği (kumpas), Ø0.6–1.5 yatay delikler, 0.2–0.6 mm bitişik kanatlar. Bant sınırları 0.3 mm oluk, bant numarası sol yüzde çıkıntı sayısı. Taban 2 mm; alt + geçiş katmanlarından inceyse hata veriyor. Komut satırında Siraya Fast için denendi (2.9 → 1.3 s, 6 bant).

- **19.10 Ada gezgini** — Destek paneli artık adaları nesneyle birlikte tutuyor; önceden yalnızca toplam sayı vardı. Kamera mevcut döner tabla açılarıyla hedefe kayıyor ve en fazla 60 mm uzaklığa yaklaşıyor. Ekleme, elle düzenlemedeki üç adımı kullanıyor: anlık görüntü, hesap, tek geri-al adımı. Ada noktası olarak `Island.px/py` (adanın üzerindeki piksel) kullanılıyor; halka biçimli adalarda ağırlık merkezi boşluğa düşebildiği için.

- **19.16 Çapraz bağlantılar** — İlk denemede 30×20 mm'lik levhada 102 çubuğa 592 çapraz çıktı ve kafes duvarına döndü; çubuklar 2 mm aralıklı olduğu için her komşu çifti bağlanıyordu. Gövdeler en uzunlar önce, ≥ 5 mm aralıkla seyreltilince 29 çapraz kaldı (görsel denetim). Çaprazlar 45° (adım = komşu mesafesi) ve ayağın 1 mm üstünden ucun 1 mm altına kadar uzanıyor. Ağaç biçiminde yalnız kalan düz çubuklar arasında kuruluyor.

- **18.2 / 18.3** — Geri-al yığınına bellek bütçesi eklendi: komutların tuttuğu mesh/dizi belleği tahmin ediliyor, 1.5 GB ya da 200 adım aşılınca en eski adımlar unutuluyor. Paket yeniden üretildi (815 MB). İlk derleme selftest'e eklenen Faz 19 kodunu toplamadan bitti; ikinci derlemede paketlenmiş exe 'selftest faz19 OK'. 309 test geçiyor.

## 2026-11-29 — Faz 20: Aşama 1 ekran denemesi düzeltmeleri
Kullanıcının D.va ile ekranda yaptığı denemede (Hata Düzeltme Listesi) 6 hata ve 13 küçük kusur çıktı.
- **Hazırla adaları** — İşlem hattı kalan adaları yalnız sayıyordu; artık `PrepareResult.islands` nesne başına liste
  (destek adımı çalışmadıysa `None`) ve panel bunları Destek panelinin ada gezginine verip rozeti yeniden denetliyor.
  Rozetteki asıl yanlışlık daha genişti: adası hiç hesaplanmamış destekli nesneler (Tango'dan gelenler) "Desteksiz
  ada yok" sayılıyordu. Destek paneli artık hangi temas noktası kümesi için doğrulama yaptığını (zayıf başvuru)
  tutuyor; destek yeniden üretilince ya da geri alınınca doğrulama geçersiz → rozet "doğrulanmadı" diyor.
- **Kesme pimi** — `pin_points` 2 mm'lik duvar halkasında boş dönüyor, kesme pimsiz sürüyordu. Pim istenip
  hiçbiri sığmazsa artık `ValueError` (panelde gösterilir, sahne değişmez).
- **Kilit** — Hazırla dizme adımında tüm nesnelerin desteğini siliyor, destek adımında kilitliye de üretiyordu.
  Kilitli: yönlendirme/dizme/destek atlanır, desteği varken boşaltılmaz (drenaj deliği temas noktasını bozabilir).
  Sağ tık Qt listesinde seçimi değiştirmediği için menü görünmez bir çoklu seçime uygulanıyordu → dosya gezgini
  davranışı (seçim dışı satır tek başına seçilir).
- **Donma** — Diz ana iş parçacığındaydı; artık kopyalar üzerinde arka planda, sonuç nesneler değişmediyse
  uygulanıyor (Hazırla ile aynı desen). Ekransız testlerde (`use_3d=False`) eşzamanlı kalıyor. Elle düzenlemede her
  sıradaki tıklama ayrı yeniden kurma + ayrı çizimdi; biriken tıklamalar tek hesaplamada birleşiyor.
- **Geri-al belleği** — `command_bytes` yalnız köşe/yüz diziliyordu; büyük modelde trimesh önbellekleri (normaller,
  komşuluk, kenarlar) ham veriden büyük. Artık sayılıyor, yinele yığını da bütçede; son 2 adımdan eskilerin
  önbellekleri boşaltılıyor (gerekirse yeniden hesaplanır). Süreç belleğinin kalanı (VTK, ışın/dilim önbellekleri)
  geri-al değil; Geçmiş paneli geri-al payını ayrıca gösteriyor.
- Açık: pozlamaları arayüzden seçme yeni bir arayüz parçası → tasarım onayı bekliyor. Ctrl+sürükle fırça ve rozetin
  0.7 s takılması yeniden ekranda denenmeli.

## 2026-11-29 — 20.9 Destek seçip silme (tasarım A)
Kullanıcı sorusu: "otomatik destek attıktan sonra destekleri tek tek elle seçip silme imkânım var mı?" Önceden yalnız
Shift+tık (1.5 mm içindeki temas noktası, görmeden) ve fırçayla silme vardı. Üç seçenek (A tıkla-seç-Delete, B + türe
göre toplu seçim, C silme kipi) tuvalde sunuldu, A seçildi.
- **Desteği bulmak** — Destek tek mesh; hangi çubuğun tıklandığı bilinmiyor. `geometry.bar_paths` her çubuğun yolunu
  (temas noktası → uç altı → dirsek → gövde sonu) verir; üretim ve elle düzenleme sonuçlarıyla nesnenin YEREL
  koordinatında saklanır (Diz ile taşınınca geçerli kalır), temas noktası kümesine zayıf başvuruyla bağlı (yeniden
  üretim/geri alma eskisini geçersiz kılar). Tık → en yakın yol (≤ 1.5 mm). Yolu olmayan destek (ağaç gövdeleri,
  Tango'dan gelen, Hazırla) için temas noktasından plakaya dikey çizgi yaklaşık yol.
- **Silme** — Seçim indeksle tutulur ama silme işlemi KONUMLA (`remove_pts`): sırada bekleyen düzenlemeler indeksleri
  kaydırsa da doğru noktalar gider. Tek geri-al adımı "destek sil (N)".
- **Kutu** — Görünümde Shift+sürükle `QRubberBand`; temas noktaları `Viewport.project_points` (screen_ray'in tersi,
  dik izdüşümde de) ile ekrana izdüşürülür. Döner tablanın Shift 15° adımı Seç kipinde kutu seçimine bırakıldı.
- Davranış değişikliği: Elle düzenle artık *Seç* kipinde açılır; tıkla-ekle *Nokta ekle* kipinde (fırça da orada).
  335 test geçiyor. Gerçek pencerede ve D.va'da elle denenmedi.

## 2026-11-30 — Yeniden test düzeltmeleri; ikon, açılış ekranı, yükleniyor şeridi
- **Tıklar neden düşüyordu** — Döner tabla için QtInteractor'ın etkileşim stili `vtkInteractorStyleUser` ile
  değiştiriliyor. pyvista'nın `enable_surface_point_picking` / `enable_mesh_picking` gözlemcileri olayda
  `GetInteractorStyle()._parent()` çağırıyor → AttributeError, geri çağrı hiç çalışmıyor (Ctrl+tık fırçası kendi
  kodumuz olduğu için çalışıyordu). Testler işlevleri doğrudan çağırdığı için yakalanmadı. Çözüm: `Viewport._click`
  (sürüklemesiz sol tık) → `pick(xy)` (numba ışın, nokta + nesne kimliği) → nokta seçimi ya da nesne seçimi; yeni test
  gerçek fare tıklaması gönderir (QTest).
- **Açılış** — `__main__` artık MainWindow'u açılış ekranından sonra içe aktarır; trimesh/VTK/numba içe aktarmaları
  arka plan iş parçacığında, halka beklenen süreye göre dolar (en çok %95), adım bitince ✓. Pencere kurulumu ana iş
  parçacığında olduğundan son adımın halkası o sırada durur.
- **Şerit** — Aynı anda birden çok iş: en yenisi gösterilir, o bitince sürmekte olan öncekine döner. Otomatik destek
  nesneler arasında durur (`_Stopped`), sonuç uygulanmaz.
- 347 test geçiyor. Gerçek pencerede elle denenmedi.

## 2026-12-12 — Formware karşılaştırması 1: XY telafisi
- **Neden** — REA ile Formware 3D incelendi (özellik adları; kod kopyalanmadı). İlk eksik: genel XY telafisi
  (Formware `XYCompensation` + `XYCompensationInside`). Hephaistos'ta yalnız alt katman fil ayağı vardı.
- **Ne** — Reçine profilinde `xy_compensation: {outer_mm, hole_mm}`; tüm katmanlarda dış çevre ve delikler ayrı
  ofsetlenir (+ büyüt, − küçült). Delik = kenara bağlı olmayan boş bölge (taşma dolgusu). Elips çekirdek piksel
  ölçüsüne göre X/Y ayrı (Saturn 3 Ultra pikseli kare değil: 19×24 µm). Kenar yumuşatmalı gri bitmap'te de çalışır.
  Fil ayağı ayrıca, alt katmanlarda üstüne uygulanır. Plaka Tanımları'nda iki alan: XY telafisi (dış/delik).
- **Bedel** — 12K katmanda ~100 ms/katman/iş parçacığı; varsayılan kapalı (0).
- **Bilinen sınır** — Delik içindeki ada (deliğe giren pim) delik ofsetiyle birlikte aşınır. Destekler de
  telafi edilir (Formware'deki "destekleri atla" yok: dilim tek mesh). Gerçek baskıyla doğrulanmadı;
  değer kalibrasyon parçasıyla ölçülerek seçilmeli.

## 2026-12-12 — Formware karşılaştırması 2–3: büzülme ve Z sızma telafisi
- **Büzülme** — Reçine profilinde `shrinkage_pct: {x, y, z}` (% büzülme). Dışa aktarırken mesh 1/(1−p) ile
  büyütülür: XY parça kutusu merkezinde, Z plakada (taban yerinde kalır). Önizlemeden gelen dilim ölçeksiz
  olduğundan ayar açıksa yeniden dilimlenir. .goo ve PNG .zip ikisinde de uygulanır. Formware `ShrinkageScaleX/Y/Z`.
- **Z sızma (Z-bleed)** — Işık yeni katmandan önceki katmanlara sızar; aşağı bakan yüzeyler kalın çıkar.
  `z_bleed: {depth_mm, skip_layers}`: k = depth/katman. Bir piksel, altındaki k katmandan biri boşsa (aşağı
  bakan yüzeyin ilk k katmanı) VE üstündeki k katmanın hepsinde doluysa basılmaz; üstten gelen sızma onu
  doldurur. Daha ince çıkıntılara dokunulmaz (sızmayla dolmazlardı). Alt katmanlar (varsayılan `bottom_layers`)
  atlanır. Komşu katmanlar için dilimleme parçalar halinde sıralı yapılır, komşu maskeler bit paketli tutulur;
  ayar açıkken iş parçacığı en çok 4 (her biri k tam katman önbelleğe alır). Formware `ZBleedCorrection`.
- **Bilinen sınır** — Z-bleed derinliği elle girilir (Formware ışık işleme derinliği ve kritik dozdan hesaplıyor;
  reçine verisi yok). Destek dalı altları da kırpılır. İkisi de gerçek baskıyla doğrulanmadı.
- **Not** — PNG .zip dışa aktarımı XY telafisi, fil ayağı ve Z-bleed uygulamıyor (önceden de fil ayağı yoktu).

## 2026-12-12 — Formware karşılaştırması 5: yönlendirmede ada sayısı
- **Ne** — `orient.count_islands`: aşağı doğru yerel minimum sayısı (dilimlemede kendiliğinden başlayan ada; her
  biri destek ister). Aynı yükseklikte kenarla bağlı köşeler tek grup; grupta alçak komşulu köşe yoksa grup adadır
  (dişler arası tavan gibi alçak bölgeye bağlı düz alt yüzey çıkıntı sayılır). `evaluate` metriğe `islands`
  ekler, varsayılan ağırlık 1.0; açıklamada "N ada". Formware `MinimizeIslandCount`. "Desteksiz hacmi azalt"
  karşılığı zaten `support` metriğiydi. 4 (adaptif katman) Mete'nin kararıyla atlandı: firmware'in katman başına z
  desteği doğrulanmadı.
- **Bedel** — 82k yüzde 132 aday için ~0.8 s (değerlendirme azaltılmış mesh'te).
- **Sınır** — Köşe tabanlı: çok ince/gürültülü mesh'te sahte minimumlar sayılabilir; yönlendirme sonuçları değişebilir
  (varsayılan ağırlıklara yeni terim girdi). Gerçek modellerle elle denenmedi.

## 2026-12-12 — Formware karşılaştırması 6: keskin alt kenar ve tavan sıklığı
- **Kıvrım (crease)** — `points.crease_points`: dışbükey, yüz normalleri arası ≥ 60°, normallerin ortası aşağı
  (z < −0.5) olan kenarlar = aşağı bakan bıçak sırtı. Yan yüzleri dik olduğu için çıkıntı maskesine girmiyor ve
  destekten kaçıyordu. Kenar boyunca min_spacing/2 adımla örneklenir, ankraj aralığıyla seyreltilir; tür
  `KIND_CREASE` (4, "kıvrım"). Varsayılan açık. Formware `SupportProfile.Crease`.
- **Tavan sıklığı** — `critical_spacing_factor`: yataydan < 20° eğik aşağı yüzeylerde ankraj aralığı bu
  çarpanla küçülür (Formware CriticalSurfaceDensity / NonCriticalSurfaceDensity). Varsayılan 1 (ayrım yok).
  `_greedy` nokta başına aralık kabul eder.
- **Arayüz** — Destek paneli: *Tavan sıklığı* (0.3–1 ×) ve *Keskin alt kenarlar* onayı; destek betiklerine
  isteğe bağlı `creases`, `critical_spacing_factor` (eski betikler varsayılanla açılır; çarpan 0.3–1 denetlenir).
- **Atlanan** — Formware'in örnekleme desenleri (ızgara/altıgen/iskelet): rastgele + açgözlü seyreltme zaten
  düzgün aralık veriyor.
- **Sınır** — Kıvrım açık olduğu için kalibre edilmiş D.va ankraj sayıları keskin sırtlı modellerde artabilir;
  gerçek baskıyla denenmedi.

## 2026-12-12 — Formware karşılaştırması 7: kafes, iç destek, ayak bağlantıları
- **Kafes (a)** — `BarSettings.lattice`: çapraz bağlantı mekanizması, ≥ 3 mm dikey gövdeler, 6 mm içindeki
  komşular, gövde başına en çok 4 bağlantı. Zikzak sığmayan kısa gövdeler ortadan yatay bağla birleşir (iki ucu
  gövdede, ≤ 6 mm köprü). Destek panelinde *Kafes* onayı. Formware `SupportStructureType.Lattice`.
- **İç destek (b)** — Ek kod gerekmedi: boşaltılmış parçada boşluk tavanı aşağı bakan yüzey olduğundan ankraj
  alıyor, çubuk boşluk tabanına oturuyor (`on_model`). 30 mm küpte 119 iç çubuk, ada yok. Davranış testle kilitlendi.
- **Ayak bağlantıları (c)** — `base.feet_connectors`: taban *Yok* iken ayaklar plaka seviyesinde raylarla bağlanır:
  *En kısa ağ* (Delaunay kenarlarının en kısa yayılan ağacı) ya da *Üçgen ağ* (Delaunay). 12 mm'den uzun ray atılır;
  aynı doğrudaki ayaklar zincir. Raylar çapraz çubuk geometrisiyle çizilir (r = brace_width/2, plakaya değer).
  Formware `FeetConnectorType` Minimal/Grid; Spider/Triangulation ayrıca yok.
- **Düzeltme** — `presets.save_user` yalnız `braces`'i saklıyordu: d036212'deki `creases` ve
  `critical_spacing_factor` kullanıcı betiğine kaydedilmiyordu. İsteğe bağlı anahtarlar artık `OPTIONAL` sözlüğünde
  (tip korunur); `lattice`, `feet_connect` de orada. `feet_connect` değeri denetlenir.
- **Sınır** — Elle düzenleme auto_support'u yeniden çalıştırdığı için bağlantı/raylar her düzenlemede yeniden
  üretilir. Kafes reçine tüketimini artırır. Gerçek baskıyla denenmedi.

## 2026-12-12 — Formware karşılaştırması 8: dizi halinde destek
- **Ne** — `points.array_points(shape, clicks, spacing)`: *çizgi* (2 tık, uçlar dahil), *yay* (başlangıç → ara → bitiş,
  3 noktadan geçen çember yayı), *çember* (çevrede 3 tık). Noktalar ankraj aralığıyla; eklerken en yakın yüzeye
  oturtulur (`add_anchor`). Aynı doğrudaki 3 tık → doğru. Formware `ArrayPlaceSupportDirection` Line/Arc3Point/Circle.
- **Arayüz** — Destek düzenle → *Nokta ekle* kipinde *Dizi* seçici (tek nokta / çizgi / yay / çember). Tıklar
  toplanır, son tıkta tek düzenleme `add_array` (geri al: "dizi: temas noktası ekle (N)"). Esc yarım diziyi iptal
  eder. Shift+tık (sil) ve Ctrl+sürükle (fırça) değişmedi. Formware'in *Surface* dizisinin karşılığı fırça.
- **Sınır** — Ara noktalar uzayda doğru/yay üzerinde, en yakın yüzeye oturtulur: oyuk yüzeyde yanlış yüze
  düşebilir (fırçadaki durumla aynı). 3B önizleme yok (tıklar işaretlenmiyor). Gerçek pencerede elle denenmedi.

## 2026-12-12 — Formware karşılaştırması 9: gerçek şekle göre dizme
- **Ne** — `arrange.nest`: nesnenin üçgen izdüşümü 1 mm ızgarada (aşağı bakan üçgenler yeter: kapalı mesh'te
  izdüşüm aynı, iş yarıya iner), aralığın yarısı + taban payı kadar genişletilir. Büyükten küçüğe, desteksizler
  0/90/180/270° denenerek plakada sol-alttan ilk boş yere konur (`cv2.matchTemplate` ile çakışma = 0; en alçak
  üst kenar, sonra en sol). Sığmayan yeni plakaya; her plaka ortalanır. Formware `NestAlgoritm.Irregular`.
- **Bağlantı** — Diz (tüm plaka) `nest`; kısmi Diz ve Tek tık hazırla `place_new(nest_shapes=True)` (boş plakaya
  düşenler nest ile; dolu plakadaki boş yer araması hâlâ dikdörtgen). `arrange` (raf) değişmedi.
- **Bedel** — 327k yüzlü nesne başına ~0.9 s (4 döndürme); Diz arka planda çalışır.
- **Sınır** — 1 mm ızgara: aralık ±1 mm yuvarlanır. `overlaps()` sınır kutusuna baktığı için iç içe dizilmiş
  (halka + içindeki parça) nesneleri çakışık sayar (yalnız testlerde kullanılıyor). Destekli nesne döndürülmez.

## 2026-12-12 — Formware karşılaştırması 10: çakışma ve büyük kesit denetimi
- **Çakışma** — `printability.colliding_pairs`: aynı plakada gerçek XY izleri (0.5 mm ızgara, `arrange._footprint_mask`)
  kesişen nesne çiftleri; sınır kutusu kesişmeyenler atlanır, destekler sayılmaz. Halka deliğindeki parça çakışma
  değildir. Uygunluk listesinde *Çakışan nesne* → Diz. Formware `Collisions`.
- **Büyük kesit** — Dilim raporunun en büyük katman alanı > 5000 mm² ise uyarı → Yönlendir (ayrılma kuvveti).
  Formware `LargeCrossSection`. Dilim yoksa satır gösterilmez.
- **Atlanan** — Formware `ShallowParts`: adından ne ölçtüğü belli değil. Ölü bölge/plaka uyarısı: *Baskı hacmi*
  denetimi zaten var.
- **Sınır** — 5000 mm² eşiği varsayım (Saturn 3 Ultra plakasının ~%19'u); baskıyla kalibre edilmedi.

## 2026-12-12 — Formware karşılaştırması 11: piksel karartma
- **Ne** — `export_goo.pixel_dim`: kenardan `wall_mm` içerideki pikseller %`pct` karartılır (255·(1−p)); duvar tam
  güçte kalır, duvardan ince kesitlere dokunulmaz. Reçine profili `pixel_dimming: {pct, wall_mm, skip_bottom}`;
  alt katmanlar varsayılan atlanır (tutunma tam güç ister). XY telafisi, fil ayağı ve Z-bleed'den sonra uygulanır.
  Plaka Tanımları: *Piksel karartma* (%) ve *Karartma duvarı* (mm). Varsayılan kapalı. Formware `PixelDimming*`.
- **Doğrulanmadı** — Kenar yumuşatma kapalıyken GOO başlığında AA seviyesi 0; Saturn 3 Ultra firmware'inin gri
  pikselleri kısık güçle mi pozladığı yoksa eşiklediği bilinmiyor. Önce kalibrasyon parçasıyla denenmeli.
  Formware'in ızgara deseni (`PixelDimmingUseGrid`) yok.

## 2026-12-12 — Formware karşılaştırması 12: ışık maskesi
- **Ne** — Yazıcı profilinde isteğe bağlı `light_mask: {points_x, points_y, values}` (ölçülen UV yoğunluk ızgarası;
  satır 0 = .goo bitmap'inin 0. satırı, başlıktaki ayna bayrağından bağımsız). `light_mask_factor`: çarpan
  min/değer (en zayıf bölge tam güç), doğrusal ara değerle çözünürlüğe; her katmana uint16 çarpma + kaydırma.
  Profil doğrulaması: ≥ 2×2 ızgara, points_x·points_y pozitif değer. Formware `LightMask*`.
- **Sınır** — Ölçüm verisi gerektirir (UV ölçer, ekran ızgarası); yerleşik profillerde yok, arayüz alanı yok.
  Piksel karartmadaki gibi AA kapalıyken gri pozlamanın firmware'de çalıştığı doğrulanmadı.

## 2026-12-12 — Formware karşılaştırması 13: bağlı kopyalar
- **Çoğalt** — `arrange.duplicate` artık temas noktalarını (yerel) da taşır: kopyanın desteği düzenlenebilir kalır
  (önceden `anchors` None kalıyor, kopyada Destek düzenle kapalıydı).
- **Bağlı kopya** — `arrange.linked_copies`: aynı mesh nesnesini paylaşan (Çoğalt'ın ürettiği), aynı dönüş/ölçekte,
  kilitsiz nesneler. Destek panelinde *Elle düzenlemeyi kopyalara da uygula*: düzenleme sonucu (destek mesh'i,
  temas noktaları, matris) XY'de ötelenerek kopyalara da yazılır; kopya asılla aynı Z kaldırmasını alır. Tek
  geri-al adımı ("… (+N kopya)"). Varsayılan kapalı: kopyanın kendi desteğinin üzerine yazar. Formware `FLinkedCopy`.
- **Sınır** — Kopyaların ada doğrulaması yapılmaz (asılın adaları dünya konumunda): kopyalar *doğrulanmadı* görünür.
  Döndürülmüş kopya bağlı sayılmaz. Otomatik Destek (toplu) her nesneyi ayrı hesaplar, bağlantı kullanmaz.

## 2026-12-12 — ZIP katman hattı ortak; 14: SVG/CLI vektör dilimler
- **Ortak hat** — `export_goo.render_layers(sr, printer, resin, encode)`: rasterleme (AA), XY telafisi, Z-bleed,
  fil ayağı, piksel karartma, ışık maskesi, paralel parçalar. .goo, .zip ve vektör çıktılar bunu kullanır.
- **Düzeltme** — PNG .zip çıktısı AA, XY telafisi, fil ayağı, Z-bleed, karartma ve ışık maskesini uygulamıyordu
  (aynı ayarla .goo ile farklı parça basardı). Artık katmanlar .goo ile bit bit aynı (test); başlıkta antiAliasing
  gerçek seviye. Not: PNG'ler artık yazılmadan önce bellekte toplanır (.goo gibi).
- **SVG / CLI (14)** — `formats/vector_slices`: konturlar aynı hattın bitmap'lerinden `cv2.findContours`
  (RETR_CCOMP: dış + delik), mm, piksel merkezi. SVG: tek dosya, katman başına `<g z=…>`, evenodd yol.
  CLI ASCII: `$$UNITS/0.001`, `$$LAYER/z`, `$$POLYLINE/1,yön,n,…` (1 dış, 0 delik, kapalı). Dışa aktar
  penceresinde ve komut satırında (.svg/.cli). Formware ExportSvg/ExportCli/ExportSlc karşılığı; SLC (ikili) yok.
- **Sınır** — Çözünürlük piksel boyutu (19×24 µm); kenar yumuşatma grisi > 0 dolu sayılır. Görünüm PNG'leri yok.

## 2026-12-13 — Katman başına ayar riski: uyarlamalı kaldırma ve pozlama merdiveni uyarılı
- **Neden** — UVtools #838: Saturn 3 Ultra'da GOO `PerLayerSettings`=1 olan dosya Z'de ölçekli basıldı; bayrak
  kapalıyken katman başına değerler yok sayılıp genel değerler kullanılıyor (bakımcı: firmware hatası). Uyarlamalı
  kaldırma bayrağı açar; pozlama merdiveni bayrak kapalıyken katman başına pozlamaya dayanır.
- **Ne** — `export_goo.PER_LAYER_RISK` ortak uyarı metni. Plaka Tanımları'nda *Uyarlamalı kaldırma (deneysel)*
  onayı: varsayılan kapalı (yerleşik profillerde zaten yok), işaretlenince uyarı + Evet/Hayır (varsayılan Hayır);
  profilden yüklerken sorulmaz. Pozlama merdiveni: kaydet penceresinden önce aynı onay. Komut satırı: `--ladder`
  ve profilde `adaptive_lift.enabled` iken stderr'e UYARI. Doğrulanmamış reçine önerisi artık önce Kalibrasyon
  parçasını gösteriyor, merdiveni deneysel diye anıyor. Madde 4 (adaptif katman) aynı nedenle uygulanmayacak.

## 2026-12-13 — Ölçü kalibrasyonu: test + ölçümden telafi hesabı
- **Neden** — XY/büzülme/Z sızma/fil ayağı için hazır değer yok (Formware varsayılanları kapalı; internetteki
  değerler başka reçine). UVtools *XYZ Accuracy* fikri: aynı özelliği iki boyutta basınca orantılı büzülme ile
  sabit kenar sapması ayrılır (ölçülen = s·tasarım + 2·sapma). AmeraLabs: pozlamayı değil telafiyi ayarla.
- **Test** — `calibration.dimension_test` (özgün): A 10×10×10 (4×4 kare delik), B 25×25×20 (17×17), 3 köprü
  (1.0 mm, 8 mm açıklık, z 5). Plakaya doğrudan, ~8 ml. `export_dimension_test` telafileri kapatır
  (`uncompensated`); `compensated=True` doğrulama baskısı. Kare delik: kumpas düz yüzden ölçer.
- **Hesap** — `compute_compensation`: XY ölçek ve dış sapma (iki blok), delik daralması, Z ölçek (iki yükseklik),
  köprü fazlası → z_bleed, B taban − orta → fil ayağı pikseli (ilk alt katmanlar). `apply_compensation`.
- **Arayüz** — Plaka Tanımları: *Ölçü testi…* (.goo + ölçüm kılavuzu .txt, arka planda) ve *Ölçümleri gir…*
  (10 ölçü; boş bırakılan atlanır; alanlara yazar, fil ayağı profile eklenir; reçine değişince bekleyen sıfırlanır).
  Komut satırı: `calibration --dimensions [--compensated]`. Katman başına ayar kullanmaz.
- **Sınır** — Kumpas doğruluğu (±0.02 mm) küçük blokta ölçeği ±%0.13 belirsiz yapar; 2-3 ölçüm ortalaması
  önerilir. Gerçek baskıyla denenmedi.

## 2026-12-13 — Kesme bağlantıları: geçme pim, kırlangıç, pim şekli, yüz boşluğu
- **Neden** — CatPin (Blender) ve PrusaSlicer kesme aracıyla karşılaştırma
  (`docs/superpowers/plans/2026-12-13-kesme-baglantilari.md`): yalnız ayrı pim vardı, yuvarlak pim dönüyordu.
- **Ne** — `cut.CutSettings`: `pin_shape` (circle/hex/square; yuva yarıçapı `r + tol/cos(π/n)` → düz kenarda tam
  tolerans), `taper` (simetrik konik pim), `connector="plug"` ve `"dovetail"` (`plug_side`; erkek çıkıntı
  `şekil ∩ kaynak` hedefe eklenir, kaynaktan toleranslı şekil çıkarılır), `cut_gap` (iki ayrı `split_by_plane`;
  bağlantılar boşluk kadar uzar). Çıkıntılı parça kesik yüzü yukarı yatırılır. Kes panelinde yeni alanlar.
- **Sınır** — Gerçek baskıyla denenmedi. Snap pim, elle pim yeri, eğri/çokgen kesim Faz 2.

## 2026-12-13 — Kes: çıkıntı tarafı, bağlantı önizlemesi, küçük düzeltmeler, oturma testi
- **Panel** — *Çıkıntı* (Parça 1/2) seçimi; bağlantı seçenekleri 2×2 (tek satıra sığmıyordu). Köşeli pimde etiket
  *Pim Ø (köşe)* (çevrel çap).
- **Önizleme** — `cut.connector_preview`: pim/çıkıntı/ray şekilleri kesmeden önce gösterilir, kesilecek model yarı
  saydam olur (`Viewport.show_connectors`). Boolean gerektiği için 250 ms bekletilir (kaydırırken her adımda değil).
  `cut._connectors` önizleme ile kesimin ortak geometri kaynağı.
- **Düzeltmeler** — Kırlangıç kanadında boşluk dik yönde tam tolerans (`_dovetail_profile`, yatay pay tol/cos);
  açık kesitte Türkçe hata; ray kesitte birden çok bölgeden geçerse (içi boş parça) `CutResult.note` ile bilgi.
- **Oturma testi** — `calibration.connector_fit_test` / `export_connector_test`, `calibration --connectors`:
  6 kupon (ayrı pim, geçme 0.10/0.15/0.20, altıgen, kırlangıç), numara = yan yüzdeki çentik sayısı.
- **Sınır** — Gerçek baskıyla denenmedi.

## 2026-12-13 — Kes Faz 2: snap, elle pim yeri, çizgi ve kapalı şekil kesim
- **Plan** — `docs/superpowers/plans/2026-12-13-kesme-faz2.md`.
- **Snap** — `connector="snap"`: gövde + ok başı (`snap_bulge`), ortadan yarık (`snap_slit`); yuvada ok başı kadar
  kilit boşluğu. Oturma testinde 7. kupon.
- **Elle pim yeri** — `manual_pins` + `cut.check_pins` (kesit içi, kenardan pay). `Viewport.start_picking(cb,
  plane=…)`: tık model yüzeyine değil kesme düzlemine düşer (`ray_plane`).
- **Çizgi / kapalı şekil** — `path`, `path_closed`, `path_smooth`: düzlem çerçevesinde açık çizgi uçları uzatılıp
  kareyi ikiye böler (shapely `split`), kapalı çizgi poligondur; normal boyunca ekstrüde edilip `model ∩ K` /
  `model − K`. Chaikin yumuşatma, `cut_gap` için `buffer(∓g/2)`. Bu kipte bağlantı ve yatırma yok.
  Panel: *Kesim* Düz/Çizgi/Kapalı şekil, *Çiz*, *Son noktayı sil*, *Temizle*, çizgi önizlemesi (model yarı saydam).
- **Sınır** — Gerçek baskıyla denenmedi; snap reçinede kırılabilir.

## 2026-12-13 — Çizgi kesimde bağlantı
- **Ne** — `cut._path_connectors`: kullanıcının düz parçalarının her biri için perde yüzünde kesit (`mesh.section`,
  normal parça 1'e bakar) parça şeridiyle kırpılır, `_pins_in_polys` ile pim yerleri seçilir; pim/geçme/snap
  `_point_connector` ile düz kesimle ortak. Yumuşatılmış eğride düz kısım parçanın 1/8'i: şerit en az 1.2·Ø açılır,
  pim parça ortasında (eğrinin üstü, teğet = parça yönü). Kırlangıç bu kipte yok (`note`). Pim sığmazsa açık hata.
- **Arayüz** — Çizgi kipinde bağlantı seçenekleri görünür; elle pim yeri yalnız düz kesimde.
- **Sınır** — Baskıyla denenmedi.

## 2026-12-13 — Kes: mıknatıs yuvası bağlantısı
- **Neden** — Mete: ayrı parçaları yuvarlak mıknatısla birleştirmek.
- **Ne** — `connector="magnet"` (`magnet_d`, `magnet_h`, `magnet_recess`; çap payı = `tolerance`): her parçaya
  h + gömme derinlikte karşılıklı silindir yuva (`_magnet_pocket`), pim yok. Kutup işareti: parça 1'de 1, parça 2'de
  2 nokta (Ø1, 0.5 mm). Yerleşim pim altyapısı (`_placement_d` = r + tol + 3 mm), elle yer ve çizgi kesimde de.
  `_check_inside`: yuva modelden taşarsa hata. Panel: hazır boyutlar + Özel. Oturma testinde 8. kupon (6×2, 0.10).
- **Sınır** — Reçinede baskı durdurup gömme yok (yuva açık, sonradan yapıştırma). Baskıyla denenmedi.

## 2026-12-13 — Yuva yönü testi; mıknatıs incelemesi düzeltmeleri
- **İnceleme** — Kutup noktaları eş düzlemde bitiyordu: eğik/eğri kesimde parçalar onlarca kırık gövdeye bölünüyordu
  (FUSE ile düzeltildi). Yumuşak eğride noktalar perde yönünde. Yuva duvarı ≥ 0.8 mm (`MAGNET_WALL`), yuva çakışması
  hatası. Kupon çentikleri `notch_xs` (blokta kalır); bu düzeltmede döngü değişkeni yerleşim imlecini ezip kuponları
  üst üste bindirmişti (goo hacmi yarıya indi) → düzeltildi, örtüşme testi eklendi.
- **Yuva yönü testi** — `calibration.socket_orientation_test` / `export_socket_test`, `calibration --sockets`,
  Plaka Tanımları *Yuva testi…*: mıknatıs ve pim yuvası, ağız plakaya / yukarı. Karar (Mete): yatırma şimdilik aynı,
  test sonucuna göre yüzü yukarı seçeneği eklenecek. Test düğmeleri ayrı satırda.

## 2026-12-26 — Denetim düzeltmeleri
- **Neden** — Genel denetimde 20 bulgu çıktı (her biri çalıştırılarak); Mete hepsinin düzeltilmesini istedi.
- **Baskıyı etkileyenler** — Dilim önbelleği köşe toplamına bakıyordu: 90° döndürülen parça eski yerleşimle .goo'ya
  yazılıyordu → içerik özeti. Dilimleme sürerken eski dilim dışa aktarılabiliyordu. Köşeler tam kesit düzlemindeyken
  yuvarlama yüzünden katman boş kalıyordu (`_count`/`_slice` aralığı ±1). *Plakaya* destekleri z<0'a itiyordu
  (`transform.rest_on_plate`). Onar, kısmen örtüşen gövdeyi oyuk yapıyordu. Yüze yatırma eşit olmayan ölçekte eğikti.
- **Veri kaybı** — Kaydedilmemiş iş sorusu; .ctb vb. için ara .goo geçici klasörde (`uvtools.via_goo`); açık mesh'te
  delik önce onarır; küçük kabuk filtresi büyük açık gövdeyi silmez; `.hep` temas noktalarını saklar.
- **Diğer** — Uygunluk denetimi destekleri sayar; Çoğalt seçime bakar; fazla plaka sekmeleri kalkar; bozuk profil /
  .hep iletiyle geçilir; .hep/.vxp sürüklenir; CLI çok modeli yan yana dizer. Kullanılmayan fonksiyonlar silindi
  (`shrink_wrap`, `scale_to_size`, `remove_in_box`, `move_anchor`, `apply_compensation` …).
- **Sınır** — Tümüyle içte kalan kapalı gövde hâlâ boşluk sayılır (boşaltılmış model ile gömülü katı parça
  ayırt edilemiyor). "Desteksiz bölge" arayüzü sonraki girişte eklendi. Gerçek baskıyla denenmedi. Testler: `test_audit_fixes.py`.

## 2026-12-26 — Desteksiz bölge, baskı günlüğü, .goo gezgini
- **Desteksiz bölge** — `SceneObject.no_support`: yerel koordinatta küreler (`supports/regions.py`). `auto_support` ve
  *Tek tık hazırla* `exclude_spheres` ile uyar; `.hep`'e yazılır, kopya ve kesilen parçalara geçer. 3B boya
  `regions.patch` ile yüzeyden kesilir (kaba üçgenler bölünür; 327 bin yüzde 40 küre 0,14 s). Bölgede kalan ada
  panelde ayrıca söylenir.
- **Baskı günlüğü** — `core/journal.py`: uygulamadan dışa aktarılan yazıcı dosyaları ve kalibrasyon testleri; sonuç/not
  `app/journal_dialog.py`. Bozuk dosya silinmez, `print_journal.bozuk-*.json` olur; günlük yazılamazsa dışa aktarma sürer.
- **.goo gezgini** — `SliceView.open_goo`: salt okunur dosya kipi, sahne değişmez. Alan RLE parçalarından sayılır
  (`goo.lit_pixels`), 300 MB'lık Tango dosyası 0,8 s'de açılır. İçteki boş katmanlar bildirilir.
- **shrink_wrap** — Denetimde silinmişti, `03-tasarim.md`'de Boolean paneli için planlı olduğundan geri kondu.
- **Sınır** — Fırça küre biçimli: ince duvarın arka yüzünü de kapsar. Dosya gezgininde ada denetimi yok. CLI günlüğe yazmaz.
  Boolean birleşiminde yalnız ilk nesnenin bölgeleri kalır. Gerçek baskıyla denenmedi.

## 2026-12-27 — Uzun işler pencereyi dondurmuyor
- **Ortak iş** — `MainWindow.run_job`: Diz'in arka plan düzeni genelleştirildi; Yönlendir, Onar, Mesh azalt, Boşalt, Delik aç ve
  Tuzak denetimi de onu kullanır. Aynı anda bir iş; nesne bu arada taşınır, silinir ya da değişirse sonuç uygulanmaz.
  Testlerde (3B kapalı) eşzamanlıdır.
- **Onar paneli** — Sağlık denetimi arka planda ve model başına bir kez. Boşaltılmış 648 bin yüzde paneli açmak 2-8 s donduruyordu.
- **Sınır** — Hesap durdurulamaz (Durdur yok). Yeni modelin ekrana yüklenmesi ve çizimi hâlâ arayüzde: çok büyük modelde sonuç
  gelirken kısa takılma kalır. İnce yer görünümü de hâlâ arayüz iş parçacığında.

## 2026-12-27 — Pozlama merdiveninde değer seçimi
- **Pencere** — `plate_settings.LadderDialog`: en düşük, en yüksek pozlama ve bant sayısı (2-8); reçinenin önerilen aralığıyla açılır,
  bantları alttan üste listeler. Aralık bant sayısına dar gelirse kaydetme kapanır. Hesap `calibration.ladder_exposures`.
- **Tema** — Kapalı vurgu düğmesi artık gri: açık gibi görünüyordu.
- **Sınır** — Değerler eşit aralıklı; tek tek yazmak için komut satırında `--exposures`. Gerçek baskıyla denenmedi.
