# Hephaistos — Kullanım Kılavuzu

Hephaistos, reçine yazıcınız (ELEGOO Saturn 3 Ultra ve diğer ELEGOO .goo yazıcıları) için modeli hazırlayıp
doğrudan yazıcı dosyası (.goo) üreten bir masaüstü uygulamasıdır. Başka bir dilimleyiciye gerek yoktur.

> **Önemli:** Uygulama henüz gerçek bir baskıyla denenmedi. İlk baskıdan önce aşağıdaki
> "İlk baskı kontrol listesi"ni uygulayın.

---

## 1. Başlatma

| Yol | Nasıl |
|---|---|
| Paket (önerilen) | `dist\Hephaistos\Hephaistos.exe` — klasörü istediğiniz yere kopyalayabilirsiniz |
| Proje klasöründen | `Hephaistos.bat` (Python ortamı `.venv` gerekir) |
| Komut satırı | `hephaistos slice model.stl -o cikti.goo --supports` (bkz. §8) |

Ayarlar, kullanıcı profilleri ve otomatik kayıt `%LOCALAPPDATA%\Hephaistos` klasöründedir.
Uygulama beklenmedik şekilde kapanırsa bir sonraki açılışta kurtarma önerilir.

---

## 2. Ekran düzeni (Tango düzeni)

- **Başlık satırı:** proje adı · **HAZIRLIK / DİLİMLEME** sekmeleri · geri al / yinele · ⚙ Ayarlar · ? Yardım (bu kılavuz)
- **Araç çubuğu:** solda *Plaka Tanımları* ve *Geçmiş*, ortada tüm araçlar
- **3B görünüm:** solda nesne listesi düğmesi (›) ve araç paneli, altta bilgi kutusu ve plaka sekmeleri
- **Durum satırı:** o anki ipucu / uyarı

Fare: modele sol tık → seç (Ctrl+tık çoklu seçim) · sol sürükle döndür · orta tık kaydır · tekerlek yakınlaştır. Görünümler: `1`/`7` ön, `5` izometrik, `8` üst.

---

## 3. Tipik akış

1. **Aç** — *Dosya* aracı (`Ctrl+O`) veya dosyayı pencereye sürükleyin: STL, OBJ, 3MF, PLY, Hephaistos
   projesi (.hep) ya da **Tango projesi (.vxp)** (plakalar, konumlar ve Tango destekleri olduğu gibi gelir).
2. **Plaka Tanımları** — yazıcıyı ve reçineyi seçin; gerekirse pozlama vb. değerleri düzenleyip
   *Profil olarak kaydet* ile saklayın.
3. **Onar** (`H`) — sağlık raporu kırmızı satır gösteriyorsa *Otomatik Onar*.
4. **Yönlendir** (`O`) ve/veya **Döndür** (`R`) — en az destek/ayrılma kuvveti için.
5. **Boşalt** (`B`) — büyük parçalarda reçine tasarrufu; drenaj delikleri otomatik açılır.
   *Delik/Tuzak* aracıyla kapalı tuzak ve vantuz denetlenir.
6. **Destek** (`U`) — *Otomatik Destek*. Gerekirse *Elle düzenle*: modele tık → nokta ekle, Shift+tık → sil.
7. **Dilimle** (`Ctrl+E`) — katmanları kaydırıcıyla inceleyin. **Kırmızı** bölgeler desteksiz başlayan
   adalardır; ani alan artışı uyarılarına dikkat edin.
8. **Dışa aktar** — `.goo` dosyasını USB belleğe kopyalayıp yazıcıda açın. Birden çok plaka varsa
   *Tüm plakaları dışa aktar* her plaka için ayrı dosya üretir.

Her işlem `Ctrl+Z` ile geri alınır; *Geçmiş* panelinden herhangi bir adıma tıklayarak o ana dönebilirsiniz.

---

## 4. Araçlar ve kısayollar

| Araç | Kısayol | Ne yapar |
|---|---|---|
| Dosya | `Ctrl+O` | model / proje aç |
| Parçayı Dışa Aktar | — | seçili parçaları (destekli/desteksiz) STL/3MF/OBJ kaydet |
| Otomatik Onar | `H` | delik, ters normal, manifold olmayan kenar onarımı; mesh azaltma |
| Taşı / Döndür / Ölçekle | `M` / `R` / `S` | sayısal değer; hızlı +90°, en büyük yüz aşağı, ayna |
| Çoğalt | `Ctrl+D` (listede) | seçili nesneleri kopyala |
| Plakaya | — | nesneleri plakaya indir |
| Yönlendir | `O` | en iyi baskı yönü (destek, çıkıntı, ayrılma kuvveti) |
| Diz | `A` | plakaya yerleştir, sığmayanları yeni plakaya |
| Boşalt / Delik / Petek | `B` | duvar kalınlığı, gyroid / bal peteği dolgu, drenaj |
| Etiket | — | kabartma/oyma yazı |
| Boolean | — | iki nesne: birleşim / fark / kesişim |
| Ölç | `D` | 3B'de iki noktaya tıkla → mesafe ve ΔX/ΔY/ΔZ |
| Destek Modülü | `U` | çubuk/ağaç destek, taban, elle düzenleme |
| Dilimle | `Ctrl+E` | DİLİMLEME sekmesi |
| Paneli kapat | `Esc` | DİLİMLEME'den HAZIRLIK'a döner |

Nesne listesi (sağ tık): yeniden adlandır (`F2`), çoğalt, gizle/göster, sil (`Del`).
Araçlar listede seçili nesnelere uygulanır; seçim yoksa plakadaki tüm nesnelere (silme hariç).

---

## 5. Yazıcılar ve reçineler

- **Saturn 3 Ultra** sizin Tango baskılarınızla doğrulandı (katman sayısı, görüntü %99.9, süre ±1.5 s).
- Mars 5, Mars 5 Ultra, Saturn 4, Saturn 4 Ultra, Saturn 4 Ultra 16K: ELEGOO ölçüleriyle eklendi,
  **gerçek baskıyla doğrulanmadı**.
- Reçineler: *Normal* (sizin kanıtlanmış ayarınız) dışındakiler **başlangıç değeridir** — kalibrasyon yapın.
- Kenar yumuşatma (AA) Plaka Tanımları'nda seçilir (Kapalı / 2× / 4×).

---

## 6. Kalibrasyon (yeni reçine / yeni yazıcı)

Plaka Tanımları → **Kalibrasyon parçası ekle** (veya `hephaistos calibration -o k.stl`):

| Özellik | Gözlem | Anlamı |
|---|---|---|
| Pimler Ø0.3–1.2 mm | ince pimler kopuk / yok | pozlama **düşük** |
| Delikler Ø0.4–2.0 mm | küçük delikler kapalı | pozlama **yüksek** |
| Duvarlar 0.2–1.0 mm | en ince sağlam duvar | detay sınırı |
| Çıkıntılar 1–5 mm | sarkma / kopma | desteksiz sınır |

Pozlamayı 0.2–0.3 s adımlarla değiştirip tekrar basın; iyi değeri *Profil olarak kaydet*.

---

## 7. İlk baskı kontrol listesi

1. Önce **kalibrasyon parçasını** basın (kısa sürer, reçine az).
2. DİLİMLEME sekmesinde kırmızı ada ve ani alan uyarısı olmadığını kontrol edin.
3. Bilgi kutusundaki süre/hacim makul mü? (Tango ile aynı modelde karşılaştırabilirsiniz.)
4. İlk gerçek modelde, Tango'da başarıyla bastığınız bir .vxp projesini açıp aynı ayarlarla dilimleyin —
   en güvenli karşılaştırma budur.
5. Sorun olursa: `.goo` dosyasını ve gözleminizi not edin (`hephaistos info dosya.goo` başlık özetini verir).

---

## 8. Komut satırı

```
hephaistos slice model.stl -o cikti.goo [--supports] [--tree] [--repair] [--printer saturn3ultra] [--resin normal]
hephaistos slice proje.hep -o cikti.goo --all     # her dolu plaka ayrı dosya (projenin yazıcı/reçinesiyle)
hephaistos slice tango.vxp -o cikti.goo --plate 2
hephaistos info cikti.goo
hephaistos printers | resins
hephaistos calibration -o kalibrasyon.stl
```

Çıktı uzantısı biçimi belirler: `.goo` (yazıcı), `.zip` (PNG katmanları), `.stl/.3mf/.obj` (destekli model).

---

## 9. Sık sorunlar

| Belirti | Olası neden / çözüm |
|---|---|
| Model plakadan kopmuş | alt pozlama düşük veya taban küçük → Destek paneli taban türü *İzdüşüm*, alt pozlamayı artırın |
| Destekler kopuk | uç genişliği küçük → Destek paneli *Uç genişliği* 0.5–0.6 mm |
| Parçada delik/çökme | DİLİMLEME'de kırmızı ada → o bölgeye elle destek ekleyin |
| Boşaltılmış parçada çatlak | drenaj deliği yok/küçük → Delik aracı, çap 2–3 mm |
| Taban kenarı taşkın (fil ayağı) | reçine profilinde `elephant_foot` (ileri seviye) |
| Pencere yavaş | büyük mesh → Onar paneli *Mesh azalt* |
