# Hephaistos — Pazar Araştırması ve Özellik Listesi

> Amaç: Reçine (MSLA/DLP) yazıcılar için 3D modelleri baskıya hazırlayan bir masaüstü uygulaması.
> Tarih: 2026-11-27 · Güncel boşluk listesi (2026-11-28): `04-rakip-ozellik-boslugu.md`

## 1. İncelenen Benzer Uygulamalar

| Uygulama | Tür | Güçlü yanları | Zayıf yanları / not |
|---|---|---|---|
| **CHITUBOX** (Free / Pro) | Reçine slicer | Sektör standardı, en büyük topluluk pozlama profili kütüphanesi, hızlı otomatik destek, çok sayıda yazıcı formatı (.ctb vb.) | Gelişmiş destek, hollow ve analiz araçları Pro'da |
| **Lychee Slicer** (Free / Plus / Pro) | Reçine slicer | En gelişmiş otomatik destek (7.5: 4 destek kategorisi, her biri için ayrı strateji), voxel tabanlı hollowing + otomatik hollow blocker, suction cup (vantuz) tespiti ve otomatik doldurma (7.6), ada (island) ve çarpışma analizi, multi-plate | Otomasyonun çoğu ücretli abonelikte |
| **ELEGOO SatelLite** | Üretici slicer'ı | Elegoo yazıcılara optimize; bazı yeni modeller (ör. Jupiter 2) sadece bunu destekliyor | Tek marka |
| **Anycubic Photon Workshop** | Üretici slicer'ı | Anycubic formatları (.pwmx, .pm3 …), basit arayüz | Sınırlı destek editörü |
| **Formlabs PreForm** | Kapalı ekosistem | "Tek tıkla baskı": otomatik yönlendirme + destek + yerleşim + onarım; kullanıcı deneyimi referansı | Sadece Formlabs yazıcılar |
| **PrusaSlicer (SLA modu)** | Açık kaynak (C++, AGPL) | Ağaç tipi destekler, pad (taban), hollowing, drenaj delikleri, açık kaynak — algoritma referansı | Sadece Prusa SL1 formatları |
| **Formware 3D** | Profesyonel slicer | Çok detaylı destek kontrolü, mesh onarımı, hollow, çok kullanışlı layout | Ücretli |
| **UVtools** | Açık kaynak (C#) | Katman dosyası düzeyinde analiz (ada, overhang, resin trap), onarım, format dönüştürme (CTB, GOO, PWMX, OSLA …), kalibrasyon testleri, CLI | Mesh düzenlemez; slicing sonrası çalışır |
| **Materialise Magics / Netfabb** | Endüstriyel | En güçlü mesh onarımı, kalınlık analizi, nesting | Çok pahalı |
| **Meshmixer** (artık geliştirilmiyor) | Mesh aracı | Ağaç destekler, hollow, analiz, "Make Solid" ile onarım | Terk edilmiş |

## 2. Birleşik Özellik Listesi

Öncelik: **P0** = MVP'de şart, **P1** = ilk büyük sürüm, **P2** = ileri seviye / farklılaştırıcı.

### 2.1 Dosya & Proje
- P0 — STL (ASCII/binary), OBJ, 3MF içe aktarma
- P0 — Birim tespiti/uyarısı (model çok küçük → inç mi? çok büyük → yanlış ölçek mi?)
- P0 — Desteklenmiş modeli STL/3MF olarak dışa aktarma (CHITUBOX/Lychee ile slice edilebilsin)
- P1 — Proje dosyası (modeller + dönüşümler + destekler + ayarlar)
- P1 — Katman görüntüsü üretimi + ZIP/PNG çıktı; UVtools CLI ile .ctb / .goo / .pwmx dönüşümü
- P2 — Doğrudan yerel yazıcı formatı yazımı, Wi-Fi/ağ üzerinden yazıcıya gönderme

### 2.2 Görüntüleme
- P0 — 3D viewport (orbit/pan/zoom), yazıcı yapı hacmi ve plaka gösterimi
- P0 — Overhang renklendirme (açıya göre ısı haritası), hacim dışı uyarısı
- P1 — Kesit görünümü (layer slider), X-ray / şeffaf mod
- P1 — Katman önizleme (2D piksel görüntüsü)

### 2.3 Hizalama & Dönüşüm
- P0 — Taşı / döndür / ölçekle (sayısal giriş + gizmo), uniform / eksen bazlı
- P0 — Plakaya indir (drop to plate), ortala
- P0 — Yüzeye yatır (lay flat: seçilen yüzü plakaya oturt)
- P0 — Ayna (mirror)
- P1 — Otomatik yerleşim (auto-arrange / nesting), çoğaltma (çoklu kopya dizilimi)
- P1 — **Otomatik yönlendirme**: kesit alanı (peel kuvveti), destek hacmi, overhang alanı, yükseklik ve "görünür yüz" ağırlıklarıyla puanlama
- P2 — Hedef boyuta / yazıcıya sığdırma ölçeği, ölçüm aracı (mesafe, açı)

### 2.4 Analiz & Otomatik Onarım
- P0 — Mesh sağlık raporu: manifold olmayan kenarlar, delikler, ters normaller, dejenere üçgenler, tekrarlı köşeler, ayrık kabuklar
- P0 — Tek tık otomatik onarım (normal düzeltme, delik kapama, tekrar temizleme, dejenere silme)
- P1 — Kendi kendini kesen yüzeylerin çözümü (boolean union ile "make solid")
- P1 — Ada (island) tespiti — katmanda alttaki katmana bağlı olmayan bölgeler
- P1 — Minimum duvar kalınlığı analizi
- P2 — Basitleştirme (decimate) / yeniden örgüleme, ince detay kaybı uyarısı

### 2.5 Destekler (Supports)
- P0 — Overhang + yerel minimum noktalarının tespiti
- P0 — Otomatik destek: düz (straight) destekler, ayarlanabilir uç çapı, gövde çapı, açı, yoğunluk
- P0 — Taban/raft (pad) oluşturma, model yükseltme (lift)
- P0 — Elle destek ekleme / silme / taşıma
- P1 — Destek boyutları (hafif / orta / ağır) önayarları; bölgeye göre yoğunluk
- P1 — Ağaç (tree) / dallanan destekler, çapraz bağlantılar (braces)
- P1 — Destek–model çarpışma kontrolü (ray-cast), modelden modele destek
- P2 — Lychee tarzı akıllı sınıflandırma (kenar, düz yüzey, uç noktası, ada) ve her sınıfa ayrı strateji
- P2 — Destek profilleri ve kullanıcı ayarlarını kaydetme

### 2.6 Boşaltma (Hollowing) & Reçine Tuzakları
- P1 — Duvar kalınlığı verilen içi boşaltma (SDF/voxel offset)
- P1 — Drenaj delikleri (elle + otomatik konum önerisi)
- P1 — Suction cup (vantuz) ve resin trap tespiti + uyarı
- P2 — İç dolgu (infill / kafes) ve otomatik doldurma

### 2.7 Slicing & Baskı Ayarları
- P1 — Yazıcı profilleri (çözünürlük, piksel boyutu, yapı hacmi, ayna/ters çevirme)
- P1 — Reçine/pozlama profilleri (katman kalınlığı, normal/alt pozlama, alt katman sayısı, kaldırma hızları)
- P1 — Anti-aliasing'li katman rasterizasyonu
- P1 — Baskı süresi, reçine hacmi (ml), maliyet tahmini
- P2 — Değişken katman yüksekliği, kalibrasyon test modelleri

### 2.8 Kullanılabilirlik
- P0 — Geri al / yinele
- P1 — "Tek tık hazırla" sihirbazı: Onar → Yönlendir → Destekle → Yerleştir → (Hollow) → Dışa aktar
- P1 — Çoklu model / çoklu plaka
- P2 — Toplu işlem (klasördeki tüm modelleri aynı akışla hazırla) — CLI modu

## 2.9 VOXELDANCE Tango'dan Eklenen Özellikler

Kaynak: Tango 4.0 kurulumundaki sürüm notları (`whatsnew_en.txt`), kullanıcının `.vxp`/`.goo` dosyalarındaki
ayar alanları ve Tango 4.0 duyurusu. Kullanıcı Tango'ya alışkın olduğu için bunlar listeye alındı.

**Destek**
- P0 — **Çubuk (Bar) destek**: uçta top bağlantı (çap ayarlı), modelin üst yüzüne temas etmeme seçeneği
- P1 — **Akıllı (Smart) destek**: küme uzunluğu, kısa destek filtresi + kısa destek genişliği, yüzeye dik uç, top temas,
  en alçak noktayı güçlendirme, desteği plaka içinde sınırlama, 90° yüzeylerde büyüme
- P1 — **Ağaç destek** (organik şekiller ve ince detaylar için)
- P0 — **Ankraj (destek noktası) düzenleme**: noktaları doğrudan ekle/sil/taşı
- P1 — **Desteksiz bölge işaretleme**: işaretli alana otomatik destek üretilmez
- P0 — **Taban plakası tipleri**: standart ve "izdüşüm alanı" tipi; tabanda delikler; destek–plaka bağlantı ayarları
- P1 — **Hazır destek profilleri**: minyatür ve figür için varsayılanlar

**Boşaltma ve delikler**
- P1 — **Dolgu yapıları**: bal peteği, FCC kafes
- P1 — **Kendini destekleyen boşaltma**, desteklenmiş modeli boşaltabilme
- P1 — **Delme (Perforate)**: yuvarlak delik, yarık (slot), bal peteği delik; yarıçap ve aralık ayarı; delinen parçaları ayrı nesne yapma

**Model düzenleme**
- P1 — **Boolean**: birleştir / kesişim / çıkar
- P2 — **Dış yüzeyi sarma (shrink wrap)**
- P2 — **Etiket**: model yüzeyine kabartma/oyma yazı
- P1 — **Mesh azaltma**, küçük kabukları filtreleme
- P0 — **Kalite kontrol (isteğe bağlı)**: içe aktarırken otomatik kontrolü açıp kapatma
- P2 — **Koruyucu kutu (sinter box)** ve sanal parça

**Yerleşim ve görünüm**
- P1 — Dizme: destekleri hesaba katma seçeneği, yalnızca seçili modelleri dizme; çoğaltma
- P1 — **Çoklu plaka** (Tango projelerinde 3 plaka kullanılıyor)
- P0 — Görünüm kısayolları (sayı tuşları: 1/7 ön, 2 alt, 4 sol, 5 üstten 45°, 6 sağ, 8 üst, 9 arka); orta tıkla kamera merkezi; Z ekseni kilidi
- P1 — Gizmo aç/kapa (F9), plaka ızgara boyutu, koordinat sistemi gösterimi, özelleştirilebilir kısayollar
- P0 — Gizli modelleri dilimleme ayarı; desteklerle birlikte STL dışa aktarma; dışa aktarırken birleştirme

**Dilimleme ve baskı parametreleri** (hepsi kullanıcının `.goo` dosyalarında var)
- P0 — **İki aşamalı kaldırma/geri dönüş** (her aşamanın mesafesi ve hızı ayrı)
- P0 — Geçiş katmanları; alt/normal bekleme süreleri (kaldırma öncesi/sonrası, geri dönüş sonrası, kür öncesi/sonrası)
- P0 — Işık PWM (alt/normal)
- P1 — Kenar yumuşatma (AA), gri seviye, bulanıklık; **desteklerde AA açık/kapalı**
- P1 — **Ölçü telafileri**: XY ölçek (scale_x/y), Z faktörü, ışın telafisi (beam compensation), iç telafi
- P1 — **Dilim önizlemesi**: önizleme sırasında AA/gri/bulanıklık ayarlarını değiştirebilme
- P2 — Statik / dinamik (hızlı / yumuşak) hareket modu
- P1 — Reçine fiyatı (kg başına), yoğunluk, maliyet; üçüncü parti reçine profil paketleri

**Proje güvenliği**
- P0 — Beklenmedik kapanmada otomatik kurtarma; birden fazla dosyayı aynı anda içe aktarma; 3MF okuma/yazma

Bilerek alınmayanlar: hesap/giriş, cihaz bağlama, bulut senkronu, lisans kuponu (kişisel kullanım).

## 3. Farklılaşma Fırsatları
1. **Ücretsiz otomasyon:** Rakiplerde ücretli olan otomatik destek + hollow + suction cup tespiti tek akışta.
2. **Toplu / CLI işleme:** Minyatür basanlar için onlarca modeli tek komutla hazırlama.
3. **Şeffaf puanlama:** Otomatik yönlendirmede "neden bu açı" bilgisini gösteren skor paneli.

## Kaynaklar
- [Best Resin Slicer in 2026: SatelLite vs CHITUBOX vs Lychee](https://openelab.io/blogs/learn/best-resin-slicer-in-2026-satellite-vs-chitubox-vs-lychee)
- [All3DP — Lychee Slicer vs Chitubox](https://all3dp.com/2/chitubox-vs-lychee-slicer-compared/)
- [All3DP — SLA/resin slicer rehberi](https://all3dp.com/2/sla-slicer-resin-printer/?critical=1)
- [Lychee Slicer özellikleri](https://account.mango3d.io/lychee-slicer-features)
- [Lychee Slicer 7.6.0 changelog](https://lychee.co/changelogs/lychee-slicer-7-6-0)
- [Lychee Slicer 7.5.0 changelog](https://lychee.co/changelogs/lychee-slicer-7-5-0)
- [UVtools (GitHub)](https://www.github.com/sn4k3/UVtools)
- [3dprinting.com — Best 3D printer slicers](https://3dprinting.com/software/best-3d-printer-slicers/)
- [3printr — Voxeldance presents slicer software Tango 4.0](https://www.3printr.com/voxeldance-presents-slicer-software-tango-4-0-4463094/)
- Yerel: `C:\Program Files\Voxeldance Tango\Voxeldance Tango 4.0\whatsnew\whatsnew_en.txt`
