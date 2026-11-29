# Çoklu plaka — Y2: plakalar yan yana, etkin plaka odakta (onaylı)

Tarih: 2026-11-28 · Onay: kullanıcı "Y2'yi yap" (prototip: https://claude.ai/artifact/QdubGvDh88XDyC92m4AKLw, sürüm 2)

## İstek
"Birden fazla model eklendiğinde modelleri otomatik yerleştir; birden fazla plaka gerekiyorsa plakalar görünümde
yan yana olsun; kayıt edilirken plaka1, plaka2 diye kaydedilsin."

## Yaklaşımlar
- Y1 · Tümü eşit (etkin yalnızca turuncu kenarla belli) — reddedildi.
- **Y2 · Etkin plaka odakta — seçildi.** Diğer plakalar ve modelleri soluk; plakaya/sekmeye/nesneye tıklayınca
  etkin olur ve kamera oraya kayar; `0` tümünü çerçeveler.
- Y3 · Izgara — "yan yana" isteğinden sapıyor.

## Davranış
- Plakalar +X yönünde yan yana, aralarında 30 mm; plaka i'nin görünümdeki ötelemesi `i·(genişlik + 30)` mm.
  Sahne koordinatları değişmez (her nesne kendi plakasının 0…genişlik aralığında); öteleme yalnızca çizimde.
- Etkin plaka: zemin, ızgara, hacim kutusu normal renkte, turuncu kenar çizgisi, etiketi turuncu.
  Diğerleri: zemin/ızgara koyu, **hacim kutusu soluk ama görünür** (kararım: kullanıcının sorusu üzerine "her
  plakada" önerildi, yanıt gelmedi), modeller ve destekler soluk/yarı saydam.
- Her plakanın ön kenarının altında "Plaka n" etiketi (eski tek "ÖN" etiketinin yerine).
- Etkin olmayan plakaya, nesnesine ya da alttaki sekmeye tıklamak o plakayı etkin yapar; kamera yönü/eğimi
  korunarak oraya ~0.35 s'de kayar. `0` tüm plakaları çerçeveler. 1–9 görünümleri ve ⌂ etkin plakaya göre.
- Araçlar (destek, boşalt, dilimle …) bugünkü gibi yalnızca etkin plakaya uygulanır. Elle destek düzenleme ve
  ölçümde başka plakaya yapılan tıklama yok sayılır.

## Otomatik yerleştirme (içe aktarma)
1. Etkin plaka boşsa yeni modeller bugünkü `arrange` ile ortalanarak dizilir; sığmayan sonraki boş/yeni plakalara.
2. Etkin plakada model varsa yeni modeller **boş yerlere** konur, mevcut modeller **yerinden oynamaz**; sığmayanlar
   diğer dolu plakaların boş yerine, kalanlar boş/yeni plakalara (1. maddedeki gibi).
3. Aralık: modeller arası 3 mm + her yanda 2.5 mm taban payı (bugünkü `arrange` ile aynı). Sığmazsa 90° denenir
   (yeni modellerin desteği yoktur).
4. Tango .vxp projeleri kendi yerleşimiyle gelir; **Diz** aracı plakayı baştan dizmeye devam eder.
5. İçe aktarma tek geri-al adımıdır.

## Dışa aktarma
Birden fazla dolu plaka varsa **Dışa aktar** hepsini tek seferde yazar: `<ad>_plaka1.goo`, `<ad>_plaka2.goo` …
(kararım: proje adı önde — farklı projelerin dosyaları USB'de birbirinin üzerine yazmasın; yanıt gelmedi).
İkinci düğme "Yalnızca bu plaka…" olur (`<ad>_plakaN.goo`). Tek plakada bugünkü gibi `<ad>.goo`.

## Performans
Görünüm her geçmiş değişikliğinde yalnızca değişen nesneleri yeniden yükler (imza: mesh kimliği, matris, destek
kimliği, plaka, çıkıntı görünümü). Seçim ve etkin plaka değişimi yalnızca renk/saydamlık günceller.
