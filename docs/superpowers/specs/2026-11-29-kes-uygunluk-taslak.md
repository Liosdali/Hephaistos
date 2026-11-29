# Taslak (onay bekliyor): Düzlemsel kes + pimler · Baskı uygunluk denetimi

Tarih: 2026-11-29 · Durum: **K-A ve U-A onaylandı** (kullanıcı: "Önerdiğin şekilde yap", 2026-11-29) — uygulandı: 19.18, 19.19. Kırlangıç bağlantı henüz yok (yalnız Yok/Pim).
Kaynak: docs/04-rakip-ozellik-boslugu.md #3 (PrusaSlicer/Bambu/Lychee kesme aracı) ve #6 (PreForm canlı uygunluk).

---

## 1. Düzlemsel kes + bağlantı pimleri (04 #3)

Amaç: büyük figürü plakaya/hacme sığacak parçalara bölmek, parçaları hizalı yapıştırmak (pim + yuva, toleranslı).

### K-A · Yüzen panel (Tango düzeni — diğer araçlar gibi) — **öneri**
```
┌ Kes ─────────────────────── × ┐   3B görünüm: turuncu yarı saydam kesme düzlemi,
│ Eksen  (•)Z ( )X ( )Y ( )Serbest│   pim konumları küçük daireler
│ Konum  ───────●──────  42.0 mm │
│ Eğim   X [  0° ]  Y [  0° ]    │
│ Bağlantı ( )Yok (•)Pim ( )Kırl.│
│   Pim Ø [3.0] derinlik [4.0]   │
│   Tolerans [0.15] mm · adet: oto│
│ [x] Parçaları ayrı nesne yap    │
│ [x] Kesik yüzleri plakaya yatır │
│ [        Kes        ] (somon)   │
└─────────────────────────────────┘
```
\+ Diğer 18 araçla aynı kalıp; sayısal hassasiyet. − Düzlemi sürükleyerek konumlamak yok (kaydırıcıyla).

### K-B · Model üzerinde düzlem + mini şerit (PrusaSlicer tarzı)
```
          ┌─[Z][X][Y]  ◯Pim  ⟲  [Kes]─┐   ← kesme düzleminin yanında yüzen şerit
   ═══════╪══════════●══════════════  │   ← düzlem; ● tutamaç sürüklenir (yükseklik),
          │      (model)              │     halka döndürür
```
\+ Doğrudan; konum gözle. − Yeni etkileşim kalıbı (3B tutamaç), sayısal ayar ikinci planda.

---

## 2. Baskı uygunluk denetimi (04 #6)

Mevcut ayrı denetimleri (kalan ada, reçine tuzağı/vantuz, hacim dışı, ani alan artışı, ince duvar, öneriler)
tek bakışta toplar.

### U-A · Bilgi kaplamasında durum rozeti + açılır liste — **öneri**
```
 Makine  ELEGOO Saturn 3 Ultra
 Reçine  Normal resin
 [● 2 uyarı ▾]  ← yeşil "Baskıya uygun ✓" / turuncu "2 uyarı" / kırmızı "Sorun"
   ┌──────────────────────────────────────┐
   │ ✓ Desteksiz ada yok                   │
   │ ⚠ Reçine tuzağı: 1 boşluk  → Delik    │  ← satıra tık: ilgili araç/ada gezgini
   │ ✓ Baskı hacmi içinde                  │
   │ ⚠ Ani alan artışı: katman 412 → Dilim │
   │ ✓ İnce yer yok (< 0.4 mm)             │
   └──────────────────────────────────────┘
```
\+ Yer kaplamaz, mevcut kaplamaya eklenir; sorun yoksa tek satır. − Ayrıntı bir tık uzakta.

### U-B · Sağda kalıcı kontrol kartı (kesit kaydırıcısının solunda)
```
                                   ┌ Uygunluk ────────┐
                                   │ ● Ada        0   │
                                   │ ● Tuzak      1 ⚠ │
                                   │ ● Hacim      ✓   │
                                   │ ● Alan sıçr. 1 ⚠ │
                                   │ ● İnce       ✓   │
                                   └──────────────────┘
```
\+ Her an görünür. − 3B görünümde kalıcı yer kaplar; görünüm küpü/kaydırıcıyla kalabalık.

---

Seçim: K-A / K-B ve U-A / U-B (ya da değişiklik isteği).
