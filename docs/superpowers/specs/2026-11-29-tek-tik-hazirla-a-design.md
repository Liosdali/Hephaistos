# Tek Tık Hazırla — Tasarım A (yüzen panel)

Tarih: 2026-11-29 · Onay: kullanıcı "A'yı yap" (taslak: https://claude.ai/artifact/T2Ac7Fbggv8nqZzq1JcAwZ, A çerçevesi)
Örnek alınan: CHITUBOX Pro **ChituAction** (tek tıkla hazırlama makrosu), Lychee Magic, PreForm.

## Davranış
- Araç çubuğunda **Hazırla** (Destek Modülü ile Dilimle arasında, kısayol **P**) → solda yüzen panel
  "Tek Tık Hazırla" açılır (diğer araçlarla aynı Tango düzeni).
- Adımlar (aç/kapa): Onar (otomatik) · Yönlendir (en iyi puan) · Boşalt (duvar mm; varsayılan kapalı, 2 × Ø2 mm
  drenaj) · Diz (aralık 3 mm, taban payı 2.5 mm) · Destek (Betik listesi, Destek panelindekiyle aynı) ·
  Dilimle ve önizle (bitince DİLİMLEME sekmesi).
- Uygula: Seçili (seçim yoksa plakadaki tümü — `selected_objects`) / Plakadaki tümü.
- Çalışırken: her satırda durum (k / n turuncu · ✓ süre yeşil · sırada · atla), etkin satır vurgulu, düğme
  "Çalışıyor… i / n", **Durdur** etkin. Pencere donmaz (arka plan iş parçacığı).
- Bitince: tek geri-al adımı **"tek tık hazırla"** (`SetObjectStates`: mesh, matris, plaka, destek, temas
  noktaları); panelde özet (onarım, boşluk, dizilen, temas/çubuk/kalan ada). Sığmayan modeller yeni plakaya.
- Durdur ya da hata: sahne hiç değişmez (işlem hattı kopyalar üzerinde çalışır). Hazırlık sürerken nesne
  taşınır/silinirse sonuç uygulanmaz, kullanıcı uyarılır.
- Son ayarlar `settings.json` → `prepare` alanında hatırlanır.

## Taslaktan bilinçli sapmalar
- **Diz, Destek'ten önce çalışır** (taslakta Destek önce). Destekler dünya koordinatında; dizerken yapılan 90°
  döndürme desteği geçersiz kılar. Diz 2.5 mm taban payıyla destek tabanına yer bırakır. Satır sırası da
  çalışma sırasıyla aynı olsun diye Diz, Destek'in üstüne alındı.
- Yönlendir alt metni "görünür yüzü koru" yerine "en iyi puan": görünür yüz işaretleme henüz arayüzde yok.

## Kod
- `core/prepare.py` — `PrepareSettings`, `run(objs, others, volume, plate_count, active, s, progress, cancel)`.
- `core/commands.py` — `SetObjectStates`; `SetPlacements` artık destekleri ötelemede taşır, döndürmede kaldırır
  (önceden Diz destekli nesnede destekleri yerinde bırakıyordu).
- `app/prepare_panel.py` — panel; `main_window.py` — araç, kısayol, panel kaydı.
- Testler: `tests/test_prepare.py`, `tests/test_prepare_app.py`.
