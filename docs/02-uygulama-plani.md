# Hephaistos — Uygulama Planı

> Önkoşul: `01-pazar-arastirmasi-ve-ozellikler.md` içindeki P0/P1/P2 listesi.
> Güncelleme: 2026-11-27 — hedef yazıcı ve kapsam netleşti.

## 1. Netleşen Kararlar

| Konu | Karar |
|---|---|
| Hedef yazıcı | **ELEGOO Saturn 3 Ultra** (tek yazıcı; profil sistemi yine de genişletilebilir) |
| Ana çıktı | Yazıcıya doğrudan gidecek **.goo** dosyası (USB / ağ) |
| Ek çıktılar (opsiyonel) | Desteklenmiş **STL/3MF**, katman **ZIP/PNG**, UVtools ile **.ctb** ve diğer formatlar |
| Dil | Serbest → **Python** (gerekçe aşağıda) |
| Kullanım | Kişisel — dağıtım, lisans satışı, kurulum sihirbazı, çoklu dil gereksiz |
| Bağımsızlık | **Başka uygulamaya gerek kalmamalı** (Tango/CHITUBOX olmadan model → .goo). Dilimleme çekirdek özellik |

### Referans veriler (`3D print/`)
- `*.vxp` — 12 başarılı VOXELDANCE Tango projesi (model + destek mesh'leri + ayarlar)
- `Dilimlenmiş/*.goo` — 18 başarılı baskı dosyası; `Meka-D.va_1..3.goo` ↔ `D.va.vxp` aynı projenin kaynağı ve çıktısı
- GOO başlığı çözüldü (V3.0, big-endian). Kanıtlanmış profil: 0.05 mm, 2 alt katman × 35 s,
  normal 2.5 s, 8 geçiş katmanı, **iki aşamalı kaldırma** (3 mm @ 90 → 4 mm @ 320) ve
  **iki aşamalı geri dönüş** (5.5 mm @ 320 → 1.5 mm @ 90), geri dönüş sonrası 1 s bekleme,
  PWM 255, Y aynalı, AA kapalı

## 2. Hedef Yazıcı: Saturn 3 Ultra

| Parametre | Değer |
|---|---|
| Ekran | 10" 12K mono LCD |
| Çözünürlük | **11520 × 5120 px** |
| Piksel boyutu | **19 × 24 µm** — kare değil! X ve Y ölçekleri rasterizasyonda ayrı tutulmalı |
| Baskı hacmi | **218.88 × 122.88 × 260 mm** |
| Dosya formatı | **GOO** (ELEGOO'nun açık formatı: şifresiz, katman bitmap'leri RLE kodlu, iki boyutta önizleme resmi, big-endian, v3.0). CHITUBOX ve VOXELDANCE Tango da destekliyor |

Kaynak doğrulaması: Değerler ELEGOO spesifikasyon sayfası ve satıcı sayfalarından alındı. İlk iş olarak
CHITUBOX ile bu yazıcıya bir test modeli dilimleyip `.goo` başlığındaki gerçek değerleri (çözünürlük,
piksel boyutu, makine adı, pozlama alanları) referans olarak çıkaracağız.

## 3. Teknoloji

Dil serbest olduğu için en güçlü geometri ekosistemine sahip **Python**'u seçtim. Saturn 3 Ultra'da her
katman ~59 milyon piksel. Bu yüzden dilimleme ve kodlama hızlandırılmış kütüphanelerle yapılacak.

| Katman | Seçim | Gerekçe |
|---|---|---|
| GUI | **PySide6 (Qt 6)** | Olgun masaüstü çatısı |
| 3D görüntüleme | **PyVista / VTK** (`pyvistaqt`) | Qt'ye gömülür; seçim, renk haritası, kesit hazır |
| Mesh çekirdeği | **trimesh** + **numpy** | G/Ç, ray-cast, kesit alma, kabuk ayrımı |
| Onarım / boolean | **pymeshfix**, **manifold3d** | Delik kapama, manifold'a çevirme, sağlam union/çıkarma |
| Hollow | **openvdb** veya numpy voxel + **scikit-image** marching cubes | SDF offset ile kabuk |
| Rasterizasyon | **OpenCV** `fillPoly` (+ süper örnekleme ile anti-aliasing) | 12K katmanı onlarca milisaniyede doldurur |
| GOO kodlama | numpy + **numba** RLE kodlayıcı | Saf Python döngüsü çok yavaş kalır |
| Paralellik | `concurrent.futures` (process pool) | Katmanlar birbirinden bağımsız, tüm çekirdekler kullanılabilir |
| Diğer formatlar | **UVtools CLI** (`UVtoolsCmd convert`) | Şifreli CTB vb. formatları dönüştürmek için |
| Test | **pytest** | Geometri ve format regresyon testleri |

Referans açık kaynak projeler (kişisel kullanım → lisans engeli yok, ama algoritmaları kendimiz yazacağız):
- **mslicer** (Rust): açık kaynak MSLA slicer, GOO/CTB yazımı → format ve rasterizasyon referansı
- **msla_format** (Rust crate): GOO/CTB kodlama referansı
- **UVtools**: format dönüştürme ve katman analizi
- **PrusaSlicer SLA**: destek ve hollow algoritmaları

## 4. Mimari

```
hephaistos/
  core/                  # GUI'den bağımsız saf geometri — CLI ve testler buraya bağlanır
    mesh_io.py           # STL/OBJ/3MF yükle/kaydet, birim tespiti
    scene.py             # modeller + dönüşüm matrisleri + destekler; proje dosyası
    transform.py         # taşı/döndür/ölçek, drop-to-plate, lay-flat, mirror
    analysis.py          # sağlık raporu, overhang haritası, ada tespiti, kalınlık
    repair.py            # onarım hattı (her adım raporlu, geri alınabilir)
    orient.py            # otomatik yönlendirme
    supports/            # points.py, geometry.py, tree.py, collision.py
    hollow.py            # SDF kabuk, drenaj delikleri, suction cup tespiti
    arrange.py           # plakaya yerleşim
    slicing/
      slicer.py          # mesh → katman poligonları (trimesh section_multiplane)
      rasterizer.py      # poligon → 11520×5120 bitmap, AA, X/Y ayrı piksel ölçeği
      estimate.py        # süre, reçine hacmi, maliyet
    formats/
      goo.py             # GOO yazıcı/okuyucu (ana çıktı)
      zip_png.py         # katman PNG + ZIP
      uvtools.py         # UVtools CLI ile CTB ve diğer formatlara dönüştürme
    profiles/
      saturn3ultra.json  # yazıcı profili
      resins/*.json      # reçine/pozlama profilleri
  app/                   # PySide6 arayüzü: main_window, viewport, panels/, commands (undo/redo)
  cli.py                 # hephaistos prepare model.stl -o model.goo --resin standard-grey
tests/
  fixtures/              # bozuk/zor modeller + CHITUBOX'tan alınmış referans .goo
```

İlkeler:
- **Komut deseni:** Her işlem geri alınabilir.
- **Uzun işlemler arka planda** (QThread / process pool) ve iptal edilebilir.
- **Dönüşümler matris olarak tutulur**, mesh yalnızca dilimleme/dışa aktarma anında "pişirilir".

## 5. Anahtar Algoritmalar

**Otomatik onarım:** tekrarlı köşe birleştirme → dejenere/tekrarlı yüz silme → tutarlı yüz yönü +
dışa bakan normaller → küçük delik kapama → gerekirse pymeshfix → kendi kendini kesme varsa
manifold3d union → rapor.

**Overhang:** normali −Z'ye eşikten (varsayılan ~30–45°) yakın olan yüzler.

**Ada tespiti:** katman kalınlığında dilimle → her katmandaki 2B bölgeyi bir alttakiyle kesiştir →
alt katmanda karşılığı olmayan bölge = ada → destek noktası. Aynı kesitler dilimlemede tekrar kullanılır.

**Otomatik yönlendirme:** Fibonacci küre üzerinde 200–500 aday + "lay flat" yönleri → puan =
overhang alanı + tahmini destek hacmi + en büyük katman kesit alanı (peel kuvveti) + yükseklik +
görünür yüz cezası. En iyi 3 aday skorlarıyla birlikte gösterilir.

**Destek:** Poisson-disk örnekleme → aşağı ışın → plakaya ulaşıyorsa düz destek, modele çarpıyorsa
model-üstü destek veya kaydırma → uç (koni), gövde, raft → tek mesh'te birleştirme.

**Hollowing:** voxel SDF → içe offset → marching cubes → ters çevrilmiş iç kabuk; drenaj deliği =
silindir çıkarma; suction cup = plakaya bakan kapalı boşlukların katman bazlı tespiti.

**Dilimleme → GOO:**
1. Model + destekler tek mesh → `section_multiplane` ile katman Z'lerinde poligonlar
2. Poligonlar mm → piksel: `x / 0.019`, `y / 0.024`, yazıcının ayna/yön ayarına göre çevrilir
3. OpenCV `fillPoly` (iç delikler için even-odd kuralı), AA için 2–4× süper örnekleme + küçültme
4. Bitmap → GOO RLE kodlama (numba), katman başlığı (pozlama, kaldırma mesafe/hız, bekleme)
5. Dosya başlığı: makine bilgisi, alt katman ayarları, toplam süre/hacim, iki önizleme resmi
6. Doğrulama: oluşan dosyayı UVtools ile açıp katmanları ve başlığı karşılaştırma

## 6. Yol Haritası

Dilimleme artık zorunlu. Bu yüzden ilk uçtan uca sürüme (model → .goo) mümkün olduğunca erken
ulaşmak için **GOO çıktısını öne aldım**.

| Faz | İçerik | Kabul kriteri |
|---|---|---|
| **0 — Temel** | İskelet, mesh_io, scene, viewport, Saturn 3 Ultra hacmi, fixture'lar, referans .goo analizi | STL plakada görünüyor; referans .goo okunup başlığı yazdırılıyor |
| **1 — GOO okuyucu/yazıcı** | `formats/goo.py`, referans dosyayı oku → yaz → bayt bayt aynı mı | Round-trip testi geçiyor |
| **2 — Dönüşüm** | Taşı/döndür/ölçek + gizmo, drop/ortala/lay-flat/mirror, undo/redo | Model istenen pozisyonda |
| **3 — Dilimleme + rasterizasyon** | slicer, rasterizer (AA, kare olmayan piksel), reçine profili, süre/hacim tahmini, katman önizleme | **Kalibrasyon küpü** (desteksiz, plakaya düz) Saturn 3 Ultra'da basılıyor ve ölçüleri doğru |
| **4 — Analiz & Onarım** | Sağlık raporu, tek tık onarım, overhang ısı haritası | Bozuk fixture'lar onarım sonrası watertight |
| **5 — Destek v1** | Overhang + yerel min. noktaları, düz destekler, raft, elle düzenleme | **MVP:** desteklenmiş bir minyatür uygulamadan doğrudan .goo olarak basılıyor |
| **6 — Otomatik yönlendirme** | Aday üretimi + puanlama + skor paneli | 100k üçgende 3 öneri < 5 sn |
| **7 — Destek v2** | Ada tespiti, çarpışma, ağaç destek, braces, hafif/orta/ağır önayarları | Ada kaynaklı baskı hatası yok |
| **8 — Hollow** | SDF hollow, drenaj delikleri, suction cup tespiti | Boşaltılmış model sızıntısız basılıyor |
| **9 — Akış & ek formatlar** | "Tek tık hazırla", auto-arrange, toplu işlem CLI, STL/3MF/ZIP çıktısı, UVtools ile CTB vb. | 20 model tek komutla .goo'ya |
| **10 — İsteğe bağlı** | Ağ üzerinden yazıcıya gönderme, kalibrasyon test modelleri, değişken katman yüksekliği | — |

## 6.1 Tasarım Onay Süreci

Arayüzle ilgili her madde (ana pencere düzeni, paneller, araç çubuğu, diyaloglar, viewport görünümü,
renkler, ikonlar) kodlanmadan önce:
1. Görsel taslak hazırlanır, **2–3 alternatif** versiyonla (A/B/C) yan yana sunulur, her birinin artısı/eksisi yazılır.
2. Kullanıcı birini seçer veya değişiklik ister.
3. **Sadece onaylanan versiyon** kodlanır.

Görsel olmayan işler (geometri, GOO formatı, algoritmalar) bu sürece tabi değildir.

Planda tasarım onayı gereken ilk noktalar:
- **Faz 0:** ana pencere düzeni ve 3D viewport görünümü
- **Faz 2:** dönüşüm paneli ve gizmo
- **Faz 3:** dilimleme ayarları ve katman önizleme ekranı
- **Faz 4–5:** onarım raporu ve destek düzenleme araçları

## 7. Riskler

| Risk | Önlem |
|---|---|
| GOO başlığında yanlış alan → yazıcı dosyayı reddeder | Faz 0–1'de CHITUBOX referans dosyasıyla bayt düzeyinde karşılaştırma; mslicer/msla_format kaynakları |
| Kare olmayan piksel → ölçü hatası | Kalibrasyon küpünü X/Y ayrı ölçmek; birim testi |
| 12K dilimleme süresi / RAM (katman başına ~59 MB ham bitmap) | Katmanları akış halinde işleyip hemen RLE'ye çevirmek; process pool |
| Destek kalitesi | Her destek fazında gerçek baskı; ayarları profillere bağlamak |
| Firmware güncellemesinin formatı değiştirmesi | GOO sürüm alanını kontrol edip uyarı vermek |

## 8. Sıradaki Adım
Referans dosyalar hazır. Sıradaki işler:
1. Faz 0 ana pencere tasarımı: alternatifli görsel taslaklar ve kullanıcı onayı (bkz. 6.1)
2. Paralelde, görsel olmayan iş: GOO okuyucu/yazıcı + 18 dosyayla round-trip testi
3. `.vxp` içindeki `.bms` mesh/destek formatını çözüp gerçek test verisine dönüştürmek
