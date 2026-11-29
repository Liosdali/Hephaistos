# 3B görünüm döndürme — B: döner tabla + görünüm küpü (onaylı)

Tarih: 2026-11-28 · Onay: kullanıcı "B güzel" (prototip: https://claude.ai/artifact/Jworvu5JtHx7Mgk3LHNiv6)

## Amaç
Plaka döndürülürken x/y/z birlikte dönüp beklenmedik (yan yatmış) açılara düşülmesin. Neden: PyVista'nın
varsayılan serbest (trackball) etkileşimi kamera "yukarı" yönünü kaydırıyor.

## Yaklaşımlar (değerlendirilen)
- A · Döner tabla — yalnızca sürükleme davranışı. Yeterli ama kaybolunca geri dönüş yalnızca 1–9 tuşları.
- **B · Döner tabla + görünüm küpü — seçildi.** A + küp + ⌂ + Shift 15° + çift tık dönüş merkezi.
- C · Eksen kilitli — en öngörülebilir ama alışılmışın dışında, çapraz açılar iki hareket ister.

## Davranış (prototiple aynı)
- Z hep yukarı; yan yatma yok. Sol sürükleme: yatay → plaka kendi Z ekseninde döner (yön), dikey → eğim,
  eğim −89°…+89° arasında sınırlı (alttan bakılabilir, kutupta takla yok).
- Sağ veya orta sürükleme: kaydırma (hedef nokta kamera düzleminde kayar). Tekerlek: yakınlaştırma.
- **Shift** basılıyken yön/eğim 15° adımlara yuvarlanır.
- Modele **çift tık**: dönüş merkezi tıklanan nokta olur (yumuşak geçiş, yakınlaşarak).
- **Görünüm küpü** sağ üstte (bugünkü eksen göstergesinin yerine): yüzler ÜST/ALT/ÖN/ARKA/SAĞ/SOL, üzerine
  gelince vurgu, tıklayınca o görünüme ~0.35 s yumuşak geçiş. Altında **⌂** (izometrik, kısayol 5) düğmesi.
- 1/7 ön, 2 alt, 4 sol, 5 izometrik, 6 sağ, 8 üst, 9 arka kısayolları aynı yönlerle kalır, artık yumuşak geçişle.
- Sol tıkla seçim, elle destek düzenleme ve ölçüm tıklamaları bugünkü gibi çalışır.
- İpucu satırı: "Sol tık: çevir/eğ · Shift: 15° adım · Çift tık: dönüş merkezi · Orta/sağ tık: kaydır · Tekerlek: yakınlaştır".

## Kararlarım (kullanıcı itiraz edebilir)
- Ayarlar'a "Serbest döndürme" seçeneği **eklenmedi** (istenmedi; gerekirse sonra eklenir).
- Küp Qt üzerinde çizilir (VTK değil): tema renkleriyle tutarlı, tıklama/vurgu kolay ve test edilebilir.
- Kamera durumu (hedef, yön, eğim, uzaklık) her sürükleme başında gerçek kameradan okunur; başka bir kod
  kamerayı değiştirse bile (ör. PyVista) tutarlı kalır.

## Kapsam dışı
Çoklu plakaların yan yana gösterimi ayrı iş (taslak onayı bekliyor).
