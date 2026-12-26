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
Kaydedilmemiş iş varken pencereyi kapatınca ya da başka proje açınca *Kaydet / Kaydetme / Vazgeç* sorulur.

---

## 2. Ekran düzeni (Tango düzeni)

- **Başlık satırı:** proje adı · **HAZIRLIK / DİLİMLEME** sekmeleri · geri al / yinele · ⚙ Ayarlar · ? Yardım (bu kılavuz)
- **Araç çubuğu:** solda *Plaka Tanımları* ve *Geçmiş*, ortada tüm araçlar
- **3B görünüm:** solda nesne listesi düğmesi (›) ve araç paneli, altta bilgi kutusu ve plaka sekmeleri
- **Durum satırı:** o anki ipucu / uyarı

Fare: modele sol tık → seç (Ctrl+tık çoklu seçim) · sol sürükle: sağa-sola plakayı çevirir, yukarı-aşağı eğer
(plaka hiç yan yatmaz) · **Shift**+sürükle 15° adımlarla · modele **çift tık** → dönüş merkezi orası · orta/sağ
tık kaydır · tekerlek yakınlaştır. Sağ üstteki **görünüm küpünün** bir yüzüne tıklayınca o görünüme geçer; altındaki
**⌂** izometrik görünüme döner.

**Birden çok plaka** 3B görünümde yan yana durur: etkin plaka tam renkli, diğerleri soluk. Başka bir plakaya, onun bir modeline ya da alttaki sekmesine tıklayınca o plaka etkin olur ve görünüm oraya kayar; `0` tüm plakaları birlikte gösterir. Araçlar yalnızca etkin plakaya uygulanır. Model eklerken (Aç / sürükle-bırak) yeni modeller boş yerlere yerleşir, plakadaki modeller yerinden oynamaz; sığmayanlar diğer plakaların boşluğuna ya da kendiliğinden açılan yeni plakaya gider. Görünümler: `1`/`7` ön, `2` alt, `4` sol, `5` izometrik, `6` sağ, `8` üst, `9` arka.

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
6. **Destek** (`U`) — *Otomatik Destek*. Hesaplama arka planda çalışır (pencere donmaz; düğmede
   *Hesaplanıyor…* ve altta kaçıncı nesnede olduğu yazar; D.va'nın 350 bin üçgenli bir parçası ~2 s).
   Bittiğinde panel kalan desteksiz adaları **listeler**: birine tıklayınca kamera adaya alttan bakar, ada her zaman önde görünen turuncu **ada** etiketiyle işaretlenir; *Buraya destek ekle* oraya temas noktası koyar. Tek tık hazırla'nın bulduğu adalar da bu listeye gelir. Gerekirse *Elle düzenle* (açıkken temas noktaları 3B'de turuncu noktalar olarak görünür; panel kapanınca kip de kapanır). İki kipi var:
   - Düzenlenen nesne panelde yazar; başka bir nesnenin desteğine 3B'de tıklamak hedefi o nesneye çevirir.
   - **Seç** (varsayılan): desteğe tık → seçilir ve sarı vurgulanır; Ctrl+tık → seçime ekle/çıkar; Shift+sürükle → kutunun içindeki destekler; Ctrl+A → tümü. **Delete** (ya da paneldeki *Seçileni sil*) seçilenleri siler — hepsi tek geri-al adımı; Esc seçimi bırakır (ikinci Esc paneli kapatır). Panelde kaç destek seçili olduğu ve yükseklikleri yazar.
   - **Nokta ekle**: modele tık → nokta ekle, Shift+tık → sil; hesaplama sürerken yapılan tıklamalar birikir ve tek hesaplamada, tek geri-al adımıyla uygulanır. **Fırça** (*Nokta ekle* kipinde): Ctrl+sürükle geniş bölgeye aralıklı nokta ekler, Ctrl+Shift+sürükle siler (tüm darbe tek geri-al). Birden çok plakadaki tüm modellere tek seferde destek için panelde *Tüm plakalardaki nesneler*'i işaretleyin.
7. **Dilimle** (`Ctrl+E`) — katmanları kaydırıcıyla inceleyin. **Kırmızı** bölgeler desteksiz başlayan
   adalardır; ani alan artışı uyarılarına dikkat edin.
8. **Dışa aktar** — `.goo` dosyasını USB belleğe kopyalayıp yazıcıda açın. Birden çok dolu plaka varsa
   *Dışa aktar* hepsini tek seferde yazar: `proje_plaka1.goo`, `proje_plaka2.goo` …; yalnızca etkin plaka için
   *Yalnızca bu plaka…*.

Her işlem `Ctrl+Z` ile geri alınır; *Geçmiş* panelinden herhangi bir adıma tıklayarak o ana dönebilirsiniz.

---

## 4. Araçlar ve kısayollar

| Araç | Kısayol | Ne yapar |
|---|---|---|
| Dosya | `Ctrl+O` | model / proje aç |
| Parçayı Dışa Aktar | — | seçili parçaları (destekli/desteksiz) STL/3MF/OBJ kaydet |
| Otomatik Onar | `H` | delik, ters normal, manifold olmayan kenar onarımı; mesh azaltma |
| Taşı / Döndür / Ölçekle | `M` / `R` / `S` | sayısal değer; hızlı +90°, en büyük yüz aşağı, ayna |
| Çoğalt | `Ctrl+D` (listede) | seçili nesneleri kopyala (seçim yoksa plakadaki son nesneyi) |
| Plakaya | — | nesneleri (destekleri varsa destekleriyle birlikte) plakaya indir |
| Yönlendir | `O` | en iyi baskı yönü (destek, çıkıntı, ayrılma kuvveti, ada sayısı) |
| Diz | `A` | plakaya gerçek şekline göre yerleştir (halka deliğine, L köşesine parça girer; desteksizler 90° adımlarla döndürülür), sığmayanları yeni plakaya |
| Boşalt / Delik / Petek | `B` | duvar kalınlığı, gyroid / bal peteği dolgu, drenaj |
| Etiket | — | kabartma/oyma yazı |
| Boolean | — | iki nesne: birleşim / fark / kesişim |
| Ölç | `D` | 3B'de iki noktaya tıkla → mesafe ve ΔX/ΔY/ΔZ |
| Destek Modülü | `U` | **Betik** listesi (Figür · Tango kalibre, Minyatür · hafif iz, Büyük parça · ağır, Ağaç · organik/minyatür; *Kaydet* ile kendi betiğiniz), çubuk/ağaç destek, taban, elle düzenleme |
| Hazırla | `P` | **Tek tık hazırla**: işaretli adımlar sırayla (Onar → Yönlendir → Boşalt → Diz → Destek → Dilimle), arka planda; Durdur sahneyi değiştirmez; bitince tek Ctrl+Z ile hepsi geri alınır |
| Kes | `K` | seçili modeli düzlemle ikiye böler (eksen + konum + eğim, 3B önizleme); Bağlantı: **Pim** iki parçaya yuva açar, pimler ayrı basılır (Ø3 mm, tolerans 0.15 mm varsayılan); **Geçme** pimi ikinci parçaya bağlı çıkıntı yapar; **Kırlangıç** kesitin uzun ekseni boyunca kayan ray açar (çıkıntılı parça kesik yüzü yukarı yatırılır). Pim şekli Daire/Altıgen/Kare (köşeli pim dönmez), Koniklik <1 uçları daraltır, Yüz boşluğu kesik yüzler arasında yapıştırıcı payı bırakır. **Snap** yarıklı, ok başlı pim takılınca kilitlenir (reçinede önce oturma testi). **Mıknatıs** iki parçaya karşılıklı yuva açar (hazır 6×2, 5×3, 8×3, 10×2 mm ya da Özel; *Gömme* mıknatısı yüzün altında bırakır); mıknatıslar sonradan yapıştırılır, kutup için tek noktalı parçadakiler aynı yönde (ör. N), iki noktalıdakiler ters takılır; yuva parçayı delecekse hata verir. *Pim yeri → Tıkla ekle*: pimler kesme düzleminde tıklanan yerlere konur. **Kesim: Çizgi / Kapalı şekil**: *Çiz* açıkken kesme düzleminde tıklayarak çizgi çizilir; çizgi modeli ikiye böler (uçlar kendiliğinden uzatılır), kapalı şeklin içi ayrı parça olur (göz, ağız gibi bölgeleri çıkarma); *Köşeleri yumuşat* eğri yapar; Pim / Geçme / Snap çizginin düz parçalarına kesik yüze dik konur (yumuşak eğride parça ortasına), kırlangıç bu kipte yok |
| ● Uygunluk rozeti | — | sol altta bilgi kaplamasının üstünde: 'Baskıya uygun ✓' ya da 'N uyarı'; tıklayınca liste, satıra tık ilgili araca götürür |
| Kesit kaydırıcısı | — | 3B görünümün sağındaki dikey kaydırıcı: aşağı çekince modelin (ve desteklerin) üstü gizlenir, boşaltılmış parçanın içi, dolgu ve drenaj delikleri görünür; en üstte kapalı |
| ▶ Oynat (DİLİMLEME) | — | katmanları baskı sırasıyla oynatır; hız 1×–50× katman/kare |
| Kilitle (nesne listesi sağ tık) | — | kilitli model taşınmaz/döndürülmez/ölçeklenmez/yönlendirilmez; Diz ve Tek tık hazırla onu yerinde bırakıp çevresine dizer, desteğini de yeniden üretmez. Listede adın başında 🔒. Sağ tık, seçimde olmayan satıra yapılırsa yalnız o nesne seçilir; menü kaç nesneye uygulanacağını yazar (ör. *Kilitle (3 nesne)*) |
| İnce yerleri göster (Onar paneli) | — | yerel kalınlığı eşikten (varsayılan 0.4 mm) az yüzler vurgu renginde; panelde ince alan ve en ince ölçü — ölçeklenen figürde kırılgan yerleri bulmak için |
| ◫ Dik izdüşüm | `V` | perspektifsiz görünüm (ölçüler ve hizalar bozulmaz); tekrar basınca perspektif |
| Dilimle | `Ctrl+E` | DİLİMLEME sekmesi |
| Paneli kapat | `Esc` | DİLİMLEME'den HAZIRLIK'a döner |

Uzun işlerde (Otomatik destek, Tek tık hazırla, Diz, pozlama merdiveni) 3B görünümün tepesinde ince bir ilerleme çizgisi ve üst ortada iş adı, n / N ve geçen süreyi gösteren bir şerit çıkar; *Durdur* işi keser (sahne değişmez). Görünüm bu sırada kullanılabilir.

Nesne listesi (sağ tık): yeniden adlandır (`F2`), çoğalt, gizle/göster, sil (`Del`).
Araçlar listede seçili nesnelere uygulanır; seçim yoksa plakadaki tüm nesnelere (silme hariç).

---

### Desteksiz bölge

Destek panelinde **Desteksiz bölge**'yi açın, yarıçapı seçin; Ctrl+sürükle boyar, Ctrl+Shift+sürükle siler,
*Temizle* seçili nesnelerdekini kaldırır (hepsi geri alınır). Boyalı yere *Otomatik Destek* ve *Tek tık hazırla*
temas noktası koymaz; işaret modelle taşınır, `.hep`'e kaydolur, kopya ve kesilen parçalara geçer. Bölgede desteksiz
ada kalırsa panel uyarır. Fırça küre biçimindedir: ince duvarda arka yüzü de kapsar. Elle eklenen nokta engellenmez.

### Uzun işler

Diz, Yönlendir, Onar, Mesh azalt, Boşalt, Delik aç ve Tuzak denetimi arka planda çalışır; pencere donmaz, altta süre
görünür. Aynı anda biri çalışır. O sırada modeli taşır, siler ya da değiştirirseniz sonuç uygulanmaz ve bu söylenir.

### Baskı günlüğü

DİLİMLEME → **Baskı günlüğü…** Uygulamadan dışa aktarılan her yazıcı dosyası (kalibrasyon testleri dahil) tarih,
reçine, pozlama, katman, süre, ml ve maliyetle kendiliğinden kaydolur. Baskıdan sonra *Tuttu / Tutmadı* seçin, not
yazın. Sonucu girilmemiş dosyayı yeniden aktarırsanız aynı satır güncellenir. Komut satırı kaydetmez. Dosya:
`%LOCALAPPDATA%\Hephaistos\print_journal.json`.

### Hazır .goo dosyasını gezme

Dosya → bir `.goo` seçin (ya da pencereye sürükleyin): DİLİMLEME ekranında katmanlar, kesit alanı, pozlama ve
başlıktaki süre/hacim görünür, içteki boş katmanlar bildirilir. Salt okunurdur, sahneniz değişmez; ada denetimi
yapılmaz. *Sahneye dön* dosyayı kapatır.

## 5. Yazıcılar ve reçineler

- **Saturn 3 Ultra** sizin Tango baskılarınızla doğrulandı (katman sayısı, görüntü %99.9, süre ±1.5 s).
- Diğer 14 yazıcı ELEGOO/UVtools ölçüleriyle eklendi, **gerçek baskıyla doğrulanmadı**. ELEGOO tarafında
  Saturn 3/4/4 Ultra/4 Ultra 16K, Mars 4/4 Ultra/4 Max/5/5 Ultra ve Jupiter 2 var. Öbür markalardan
  Anycubic M7 Pro/M7 Max/Mono 4 Ultra ve Phrozen Mighty Revo var.
- .goo okumayan yazıcılarda (Anycubic, Phrozen) dışa aktarma penceresi yazıcının biçimini (.pwsz, .ctb …)
  önerir. Dosya geçici bir .goo üzerinden **UVtools** ile çevrilir; UVtools'u ayrıca kurmanız gerekir
  (`winget install UVtools`).
- Reçineler: *Normal* (sizin kanıtlanmış ayarınız) dışındakiler **başlangıç değeridir**, kalibrasyon yapın.
  Marka reçineleri (ELEGOO, Siraya Tech, Liqcreate) üreticinin yayımladığı Saturn 3 Ultra değerleriyle
  geliyor. Plaka Tanımları'nda önerilen aralık ve kaynak bağlantısı görünür. Ayrıntı:
  `docs/05-recine-yazici-arastirmasi.md`.
- Başka bir yazıcı seçildiğinde, o yazıcı için ELEGOO'nun yayımladığı kaldırma/geri çekme hızları (Saturn 4,
  Mars 5) ve reçinenin yazıcıya özel pozlaması (ör. 16K'da ~0.2 s kısa) kendiliğinden uygulanır.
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

### Ölçü kalibrasyonu (büzülme, XY telafisi, Z sızma, fil ayağı)

Pozlama doğru olduktan sonra: Plaka Tanımları → **Ölçü testi…** (ya da `hephaistos calibration --dimensions -o olcu.goo`).
İki kare blok (10 ve 25 mm, ortada kare delik) ve üç 1.0 mm köprü telafiler **kapalı** basılır; yanında ölçüm kılavuzu
(.txt) yazılır. Yıkayıp kürledikten sonra kumpasla ölçün ve **Ölçümleri gir…** ile girin: büzülme X/Y/Z, XY dış ve
delik telafisi, Z sızma ve fil ayağı hesaplanıp alanlara yazılır. *Uygula* / *Profil olarak kaydet*; sonra testi
telafili basıp (`--compensated`) doğrulayın — ölçüler tasarıma ±0.05 mm yaklaşmalı.

### Kes bağlantıları oturma testi

`hephaistos calibration --connectors -o baglanti.goo`: sekiz küçük blok ortasından kesilip plakaya yatırılır — ayrı
pim, geçme pim (tolerans 0.10 / 0.15 / 0.20 mm), altıgen geçme, kırlangıç ray, snap pim, mıknatıs yuvası (6×2 mm). Kupon numarası bloğun yan yüzündeki
çentik sayısıdır. Yıkayıp kürledikten sonra elle birleştirin; zorlamadan oturan ve sallanmayan toleransı Kes
panelindeki *Tolerans* alanına girin. Kılavuz .txt olarak yanına yazılır.

### Yuva yönü testi

Plaka Tanımları → **Yuva testi…** (ya da `hephaistos calibration --sockets -o yuva.goo`): 6×2 mm mıknatıs yuvası ve
Ø3 pim yuvası, her biri ağzı plakaya bakarak (Kes'in yatırdığı gibi) ve yukarı bakarak basılır. Plakaya bakan yuva
belirgin şekilde sıkıysa ilk katman taşması vardır: fil ayağı telafisini artırın ya da yuvalı parçaları yüzü
yukarı basın.

### Pozlama merdiveni (tek baskıda doğru pozlama)

Plaka Tanımları → reçineyi seçin → **Pozlama merdiveni…** (ya da
`hephaistos calibration --ladder --resin siraya_fast -o merdiven.goo`). Plaka Tanımları penceresi açık kalır; merdiven o an seçili yazıcı ve reçineyle yazılır. 20 mm'lik bir kule .goo olarak kaydedilir; bant tablosu ayrı bir pencerede gösterilir ve dosyanın yanına aynı adla `.txt` olarak kaydedilir.
Kaydetmeden önce açılan pencerede en düşük ve en yüksek pozlamayı, bant sayısını (2–8) seçin; reçinenin önerilen
aralığı hazır gelir, bantların kaç saniye olacağı altta listelenir. Kulenin her **3 mm'lik bandı farklı pozlamayla**
basılır, pozlama **alttan üste azalır**. Komut satırında: `--exposures 3.2,2.9,2.6`.
Bant numarası, sol yüzdeki küçük çıkıntıların sayısıdır.

| Bakılacak | Anlamı |
|---|---|
| Blok genişliği (kumpas, her bantta) | 10.00 mm'den büyükse o bantta **fazla** pozlama |
| Yatay delikler Ø0.6 / 0.8 / 1.0 / 1.5 | küçük delikler kapalıysa **fazla** pozlama |
| Sağdaki kanatlar 0.2–0.6 mm | yırtık/eksikse **az** pozlama |
| Kulenin koptuğu bant | bu pozlama ve altı tutunmuyor: **alt sınır** |

Genişliği 10.00 mm'ye en yakın olan, delikleri açık ve kanatları sağlam olan bandın pozlamasını seçin, sonra
*Profil olarak kaydet* ile saklayın. Alt katmanlar ve geçiş katmanları reçine profilindeki gibi basılır.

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
hephaistos slice a.stl b.stl -o cikti.goo        # birden çok model tek plakaya yan yana dizilir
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
| Parça büyük, delikler dar çıkıyor | Plaka Tanımları → *XY telafisi*: dış negatif, delik pozitif (ör. −0.05 / +0.05 mm); kalibrasyon parçasıyla ölçün |
| Ölçüler her eksende orantılı küçük | Plaka Tanımları → *Büzülme X/Y/Z* (%): ölçülen küçülme oranını girin |
| Çıkıntı altları kalın, detay kayboluyor | Plaka Tanımları → *Z sızma telafisi* (mm): ör. 0.1; ince çıkıntılara dokunulmaz |
| Pencere yavaş | büyük mesh → Onar paneli *Mesh azalt* |
| Uygulama beklenmedik şekilde kapandı / hata iletisi | ayrıntı `%LOCALAPPDATA%\Hephaistos\crash.log` dosyasında; sorunu bildirirken bu dosyayı ekleyin |
| Güncellemeden sonra ilk Otomatik Destek birkaç saniye geç başlıyor | hızlandırılmış hesap çekirdekleri ilk açılışta bir kez derlenir (arka planda), sonraki açılışlarda önbellekten gelir |
