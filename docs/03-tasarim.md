# Hephaistos — Onaylanan Arayüz Tasarımı

> Onay: 2026-11-27 — Ana pencere **A: Tango düzeni** onaylandı.
> Görsel: https://claude.ai/artifact/U2M793SrM9AhcDarFbs8i9#artboard-Main
> Referans: VOXELDANCE Tango 4.0 ekran görüntüleri (kullanıcı tarafından sağlandı)

## 1. Genel Düzen (1440×900 referans)

```
┌──────────────────────────────────────────────────────────────────────────┐
│ [logo] Hephaistos - [proje]      HAZIRLIK | DİLİMLEME      ↶ ↷ ⚙ ?       │ 32px başlık
├──────────────────────────────────────────────────────────────────────────┤
│ [Plaka Tan.][Geçmiş]   Dosya DışaAktar OtoOnar Taşı Döndür ... Dilimle   │ 58px araç çubuğu
├──────────────────────────────────────────────────────────────────────────┤
│ (>) ┌ Yüzen panel ┐                                          [görünüm   │
│     │ (aktif araç)│              3D GÖRÜNÜM                   küpü]     │
│     └─────────────┘                                                 │   │ katman
│                                                                     │   │ kaydırıcı
│ Makine/Reçine/Süre/...        [Plaka 1][2][3][+]                    ●   │
├──────────────────────────────────────────────────────────────────────────┤
│                    İpucu satırı (aktif araca göre)                       │ 22px durum
└──────────────────────────────────────────────────────────────────────────┘
```

- **Kalıcı yan panel yoktur.** Her araç, görünümün sol üstünde yüzen bir panel açar (kapatılabilir).
- Sol üstteki `(>)` düğmesi nesne listesini açar/kapatır.
- **Modül sekmeleri:** HAZIRLIK (model hazırlama) ve DİLİMLEME (dilim önizleme + parametreler).

## 2. Araç Çubuğu (HAZIRLIK)

Sol: **Plaka Tanımları**, **Geçmiş**.
Orta (tek sıra, ikon + 10px etiket): Dosya · Parçayı Dışa Aktar · Otomatik Onar · Taşı · Döndür ·
Ölçekle · Çoğalt · Plakaya · Yönlendir · Diz · Boşalt · Delik · Etiket · Petek · Boolean ·
Kes (K-A onaylı) · Destek Modülü · **Hazırla** (tek tık, 2026-11-29 A onaylı) · Dilimle.

Çubukta görünmeyen özelliklerin yeri:
- Ağaç destek, minyatür/figür profilleri → Destek panelindeki **Betik** listesi
- Ankraj düzenleme, desteksiz bölge → **Desteği düzenle** modu
- Kalite kontrol, mesh azaltma, küçük kabuk filtresi → **Otomatik Onar** paneli
- Shrink wrap → **Boolean** paneli
- Dilim önizleme, AA/gri/bulanıklık, ölçü telafileri → **DİLİMLEME** sekmesi

## 3. Görsel Dil

| Token | Değer | Kullanım |
|---|---|---|
| `bg` | `#1e1e1e` | 3D görünüm zemini |
| `chrome` | `#2b2b2b` | Başlık, araç çubuğu, durum çubuğu, paneller |
| `border` | `#3a3a3a` / `#444444` | Ayırıcılar, giriş kutuları |
| `text` | `#d9d9d9` | Ana metin |
| `muted` | `#a8a8a8` | İkincil metin |
| `accent` | `#f07c6b` (somon) | Aktif sekme çizgisi, panel düğmeleri (koyu metinle), destekler |
| `model` | `#9a9ef0` → `#7f83d6` (lavanta) | Model rengi |
| `support` | `#ef8f7e`, taban `#e8806f` | Destek kafesi ve taban |
| `logo` | `#e5483a` | Uygulama logosu |

- Yazı tipleri: **Montserrat** (başlık/sekme), **Mulish** (gövde) — 12px gövde, 10–11px etiket.
- İkonlar: 20px, 1.6 çizgi kalınlığı, tek renk (`#d6d6d6`); aktif araç ikonu `accent`.
- Panel düğmeleri: düz somon zemin + koyu metin (kontrast için).

## 4. Görünüm Öğeleri

- Plaka: koyu ızgara, ön kenarda **ÖN** etiketi; yapı hacmi ince çizgi kutu.
- Sağ üst: görünüm küpü. Sağ: dikey katman/kesit kaydırıcısı.
- Sol alt: bilgi kaplaması — Makine, Reçine, Baskı süresi, Maliyet, Kalınlık, Katman, Hacim, Ağırlık, Boyut X/Y/Z.
- Alt orta: plaka sekmeleri.
- Kısayollar (Tango ile aynı): 1/7 ön, 2 alt, 4 sol, 5 üstten 45°, 6 sağ, 8 üst, 9 arka; orta tık kamera merkezi; F9 gizmo.

## 5. Bekleyen Tasarım Onayları


Her biri alternatifli taslak olarak sunulacak (bkz. `02-uygulama-plani.md` §6.1); döngü onay
beklerken tasarım dışı işlerle devam eder:
- DİLİMLEME sekmesi (katman önizleme + parametreler)
- Otomatik Onar paneli / sağlık raporu
- Taşı/Döndür/Ölçekle panelleri + gizmo
- Destek Modülü (Bağlantı/Çubuk/Taban sekmeleri, düzenleme modu)
- Boşalt / Delik / Petek panelleri
- Plaka Tanımları (yazıcı + reçine profili) penceresi
