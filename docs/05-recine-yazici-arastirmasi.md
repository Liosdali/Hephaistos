# Hephaistos — Reçine ve Yazıcı Araştırması, Rakiplerden Öğrenilenler

> Tarih: 2026-11-29 · Önceki: `04-rakip-ozellik-boslugu.md` (2026-11-28)
> Kapsam: (1) YouTube/Reddit ve üretici kaynaklarında öne çıkan reçine ve yazıcı tavsiyeleri, (2) bunlardan
> kataloğa eklenenler, (3) CHITUBOX / VOXELDANCE Tango ve eklentilerinden çıkan yeni iş kalemleri.
> Kural: sayılar **yalnızca** üretici ya da üreticinin yayımladığı profil dosyasından alındı. Topluluk
> yorumları yalnızca hangi reçine/yazıcının ekleneceğini seçmek için kullanıldı.

## 1. Topluluk ne öneriyor (özet)

**Reçine**
- **Vitrin figürü:** standart/8K reçine yeterli. **Oynanan minyatür ve ince parçalar:** ABS-like ya da "tough"
  reçine önerisi baskın ([All3DP](https://all3dp.com/2/best-resin-for-miniatures-3d-printing/),
  [JLC3DP 2026](https://jlc3dp.com/blog/best-resin-for-miniatures)).
- **Siraya Tech Fast** ve **ELEGOO ABS-Like 3.0** en çok anılanlar. En yaygın "püf nokta" **standart/Fast
  reçineye %10–30 Siraya Tenacious karıştırmak**: kırılganlığı azaltıyor. Karışım için üreticinin
  yayımladığı bir pozlama değeri yok, pozlamayı testle bulmak gerekiyor.
- **Su ile yıkanabilir** reçineler kolay temizleniyor ama belirgin biçimde daha kırılgan, topluluk ince
  parçalarda bunlardan kaçınmayı öneriyor.
- Ucuz seçenek olarak **Sunlu** sık anılıyor. Yüksek çözünürlüklü ekranlarda ince ayrıntı için **Phrozen
  Aqua 8K** öneriliyor. İkisi için de Saturn 3 Ultra'ya özel resmî değer bulunamadı, bu yüzden kataloğa
  eklenmedi.

**Yazıcı**
- **ELEGOO Saturn 4 Ultra 16K** çoğu 2026 karşılaştırmasında "en iyi genel" seçim. Bazı Reddit
  kullanıcıları ilk haftalarda güvenilirlik sorunu bildirmiş
  ([Tom's Hardware](https://tomshardware.com/best-picks/best-resin-3d-printers),
  [Loot Studios](https://blog.lootstudios.com/print/the-best-resin-printers-full-guide/)).
- **Anycubic Photon Mono M7 Pro**: ısıtmalı hazne ve otomatik reçine doldurma sayesinde kışın sorun çıkarmıyor.
- **Phrozen Sonic Mighty Revo**, **UniFormation GKtwo / GK3 Ultra**: büyük hacimli, meraklısına yönelik.
- **ELEGOO Jupiter 2** (Nisan 2026): 16K, 302×162×300 mm büyük hacim
  ([Tom's Hardware inceleme](https://tomshardware.com/3d-printing/elegoo-jupiter-2-resin-3d-printer-review)).
- **ELEGOO Saturn 5 Ultra**: Formnext 2026'da gösterildi, eğik hazne, otomatik reçine, 1080p kamera. **Teknik
  özellikleri açıklanmadı**, çıkışı 2027 başı. Resmî ölçüler gelince eklenecek
  ([OC3D](https://overclock3d.net/news/misc/elegoo-details-its-saturn-5-ultra-resin-3d-printer-at-formnext/)).

## 2. Kataloğa eklenenler

### Yazıcılar (toplam 15; yalnız Saturn 3 Ultra doğrulanmış)
Ekran ve hacim değerleri [UVtools yazıcı tanımlarından](https://github.com/sn4k3/UVtools/tree/master/PrusaSlicer/printer)
alındı. Bu tanımlarda ayna yönü, doğrulanmış Saturn 3 Ultra ile aynı.

| id | Yazıcı | Ekran | Piksel µm | Hacim mm | Dosya |
|---|---|---|---|---|---|
| saturn3 | ELEGOO Saturn 3 | 11520×5120 | 19×24 | 218.88×122.88×250 | .goo |
| mars4 | ELEGOO Mars 4 | 8520×4320 | 18 | 153.36×77.76×175 | .goo |
| mars4ultra | ELEGOO Mars 4 Ultra | 8520×4320 | 18 | 153.36×77.76×165 | .goo |
| mars4max | ELEGOO Mars 4 Max | 5760×3600 | 34 | 195.84×122.4×150 | .goo |
| jupiter2 | ELEGOO Jupiter 2 | 15120×6230 | 20×26 | 302.4×161.98×300 | .goo |
| anycubic_m7pro | Anycubic Photon Mono M7 Pro | 13312×5120 | 16.8×24.8 | 223.64×126.98×230 | .pwsz* |
| anycubic_m7max | Anycubic Photon Mono M7 Max | 6480×3600 | 46 | 298.08×165.6×300 | .pm7m* |
| anycubic_mono4ultra | Anycubic Photon Mono 4 Ultra | 9024×5120 | 17 | 153.41×87.04×165 | .pm4u* |
| phrozen_mighty_revo | Phrozen Sonic Mighty Revo | 13320×5120 | 16.8×24.8 | 223.78×126.98×235 | .ctb* |

\* Hephaistos önce .goo yazar, ardından **UVtools** (ayrı kurulur) ile yazıcının biçimine çevirir. Dışa
aktarma penceresinde yazıcının biçimi ilk sırada çıkar. Çevrilmiş dosyalar ilgili yazıcıda **denenmedi**.

Mevcut profillerde yapılan düzeltmeler:
- **Saturn 4**: Z hacmi 210 → 220 mm.
- **Saturn 4 / Mars 5**: ELEGOO'nun yayımladığı kaldırma/geri çekme değerleri yazıcıya bağlandı
  (`motion_defaults`). Saturn 4: 3+4 mm @ 65+180, bekleme 0.5 s. Mars 5: 2+3 mm @ 75+230, bekleme 0.5 s.
  Başka bir yazıcı için ayarlanmış (`motion_printer`) reçine bu yazıcılarda kullanılınca bu değerler uygulanır.
  Reçinenin `per_printer` değerleri yine de en son uygulanır ve önceliklidir.
- **Saturn 4 Ultra / 16K / Mars 5 Ultra**: UVtools'un varsayılanı şifreli CTB. ELEGOO wiki'sine göre 16K
  model GOO da kabul ediyor. Not alanlarına eklendi.

### Reçineler (toplam 21; 15 yeni, hepsi "başlangıç değeri")
Önerilen değer, üreticinin verdiği aralığın ortası. Aralık profilde saklanıyor ve Plaka Tanımları'nda
kaynağın bağlantısıyla birlikte gösteriliyor.

| id | Reçine | S3U pozlama (aralık) | Alt pozlama | Kaynak |
|---|---|---|---|---|
| elegoo_standard_2 | ELEGOO Standard 2.0 | 2.75 (2.5–3.0) | 27.5 (25–30) | ELEGOO tablosu |
| elegoo_abs_like_2 | ELEGOO ABS-Like 2.0 | 2.75 (2.5–3.0) | 27.5 | ELEGOO tablosu |
| elegoo_abs_like_3 | ELEGOO ABS-Like 3.0 / 3.0+ / Pro | 3.0 (2.8–3.2) | 32.5 (30–35) | ELEGOO tablosu |
| elegoo_8k_standard | ELEGOO 8K Standard | 2.75 (2.5–3.0) | 27.5 | ELEGOO tablosu |
| elegoo_8k_abs_like_3 | ELEGOO 8K ABS-Like 3.0 | 2.75 (2.5–3.0) | 30 (25–35) | ELEGOO tablosu |
| elegoo_8k_water_washable | ELEGOO 8K Su ile Yıkanabilir | 2.75 (2.5–3.0) | 27.5 | ELEGOO tablosu |
| elegoo_plant_based | ELEGOO Standard Bitki Bazlı | 2.75 (2.5–3.0) | 32.5 (30–35) | ELEGOO tablosu |
| elegoo_rapid_standard | ELEGOO Rapid Standard (0.1 mm) | 1.8 | 35 | ELEGOO tablosu |
| siraya_fast | Siraya Tech Fast (ABS-like) | 2.0 | 30 | Siraya S3U profili |
| siraya_fast_tough | Siraya Tech Fast Tough | 2.2 | 30 | Siraya S3U profili |
| siraya_build | Siraya Tech Build | 2.65 | 30 | Siraya S3U profili |
| siraya_blu | Siraya Tech Blu (Clear V2) | 2.0 | 25 | Siraya S3U profili |
| siraya_tenacious | Siraya Tech Tenacious (Clear) | 3.0 | 30 | Siraya S3U profili |
| liqcreate_premium_model | Liqcreate Premium Model | 3.5 | 45 | Liqcreate S3U sayfası |
| anycubic_standard_grey | Anycubic Standart Reçine - Gri | 3.0 | 50 | **sizin Tango betiğiniz** (shadowhearth.vxp) |

- **ELEGOO** değerleri ELEGOO'nun resmî tablosundan ([Mr Resin derlemesi, 19.08.2025](https://mrresin.es/en/blogs/mr-resin-3d-blog/resin-settings-elegoo)).
  Saturn 4 Ultra 16K için pozlama ~0.2 s daha kısa, Mars 5 / 5 Ultra için alt pozlama 27–32 s. Bunlar
  `per_printer` olarak eklendi.
- **Siraya Tech** değerleri, üreticinin Saturn 3 Ultra için yayımladığı Chitubox profil dosyasından
  ("_ELEGOO_Saturn_3_Ultra_all_profile.cfg", [indirme sayfası](https://siraya.tech/pages/print-settings-download)).
  Diğer renklerin değerleri profil notlarında. 5 alt katman, 8 geçiş katmanı, iki aşamalı kaldırma.
- **Liqcreate**: [Saturn 3 Ultra 12K sayfası](https://www.liqcreate.com/supportarticles/parameters-resin-elegoo-saturn3-12k-ultra/).
  6 mm @ 90 kaldırma, 120 geri çekme. Üretici 0.2–0.3 s adımlarla ayar öneriyor.
- **Sizin Tango projeleriniz**: 12 .vxp'deki 21 Tango betiği tarandı. Sizin oluşturduğunuz tek betik *Anycubic Standart Reçine - Gri* (3.0 s, alt 50 s, 8 alt katman, 5 mm @ 65 kaldırma). Hiçbir projede etkin değildi, bu yüzden "doğrulanmadı" olarak eklendi. Tango'nun hazır *Fast resin fast mode* betiği (1.8 s / 35 s / 0.1 mm / 300 mm/dk) ELEGOO Rapid Standard tablosuyla birebir aynı, bu da tabloyu destekliyor. Diğer betikler Tango'nun Çince reçine kütüphanesinden geliyor ve eklenmedi.
- **Eklenmeyenler**: 3DRS HERO HD ([S3U ayarları](https://3drs.com/pages/resin-settings-elegoo-saturn-3-ultra),
  ABD dışında zor bulunuyor), Phrozen Aqua 8K ve Sunlu (S3U için resmî değer yok), ELEGOO diş/termokromik
  reçineler (bu kullanıma uygun değil).

## 3. CHITUBOX ve Tango'dan öğrenilenler

Eklenti kataloglarının ikisi de herkese açık biçimde belgelenmemiş. CHITUBOX, 2025'te Basic ve Pro
sürümlerini tek uygulamada abonelik katmanlarıyla birleştirdi ve bir yapay zekâ asistanı ekledi
([All3DP](https://all3dp.com/4/new-chitubox-beta-merges-basic-pro-tiers-adds-advanced-paid-tier-ai/),
[3DNatives](https://www.3dnatives.com/en/chitubox-reinvents-itself-a-faster-smarter-and-more-connected-slicer-290920254/)).
Ücretli özellikleri ve Tango'nun öne çıkanları, bizdeki karşılıklarıyla:

| Özellik | Kimde | Hephaistos'ta | Not |
|---|---|---|---|
| **ChituAction** (tek tık: onar → yönlendir → destek → diz → dilimle; makro) | CHITUBOX Pro | yok | 04 belgesi #7, sıradaki iş |
| **Destek betikleri** (Minyatür/Figür …) | Tango "Run Support Script" | **eklendi** (19.6) | Destek panelinde Betik listesi + Kaydet |
| **Toplu destek** (birçok dosyaya) | CHITUBOX Pro | CLI'de var | arayüzde yok (04 #17) |
| Gelişmiş onarım, metin etiketi, 3B boşaltma/dolgu, delik | CHITUBOX Pro | var | — |
| **V-support / iskele destek** (köşe çubuktan güçlü, kolay sökülür) | Tango 4 | yok | 04 #8 (çapraz bağlantı) ile birlikte ele alınmalı |
| **Akıllı destek + ada kaçırmama** | Tango 4 | var (doğrulama turu, ada=0) | — |
| **Delikli taban plakası** otomatik | Tango | var (`BaseSettings.perforate`, Ø1.2 mm / 3 mm aralık) | — |
| **2B yoğun yerleşim** | Tango | var (`arrange.place_new`) | — |
| Yapay zekâ asistanı, bulut | CHITUBOX 2025 | bilerek yok | kişisel kullanım |

Kaynaklar: [VOXELDANCE Tango 4.0](https://3dprintingcenter.net/voxeldance-introduces-tango-4-0-a-new-version-of-the-slicer-for-photopolymer-3d-printers),
[Tango kişisel sürüm](https://www.3printr.com/voxeldance-releases-personal-edition-of-its-tango-software-for-resin-3d-printing-4055698/),
[ELEGOO Tango başlangıç kılavuzu](https://wiki.elegoo.com/lcd-slicing-software/begineer-guide-to-voxeldance-tango-slicing-software).

## 4. Sonraki adımlar (döngü sırası)

1. **Tek tık hazırla** (ChituAction benzeri): görsel tasarım gerektirmeyen sıralı çalıştırıcı + ilerleme.
   Düğme yerleşimi için önce görsel öneri sunulacak.
2. ~~Destek ön ayarları~~: yapıldı (19.6, Destek panelinde Betik listesi).
3. **Ada gezgini** (04 #2) ve **3B kesit görünümü** (04 #1): arayüz işi, görsel onay gerekli.
4. **Çapraz bağlantı / V-destek**: önce Tango çıktılarına bakılarak ölçülecek.
5. Saturn 5 Ultra'nın resmî ölçüleri yayımlanınca profil eklenecek.
