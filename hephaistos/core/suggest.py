"""Otomatik ayar önerileri (UVtools "auto-suggestions" benzeri; 04 #14). DİLİMLEME sekmesinde, dilimden çıkan
katman alanlarına ve seçili reçine/yazıcı profiline bakar. Kurallar yalnızca elimizdeki veriye dayanır:
üreticinin önerdiği pozlama aralığı (profilde `exposure_range_s`), profilin doğrulanma durumu, alt/geçiş
katmanları ve kesit alanları. Her öneri (düzey, metin); düzey "uyarı" | "öneri".
"""
from __future__ import annotations

import numpy as np

SMALL_CONTACT_MM2 = 25.0      # ilk katman temas alanı bunun altındaysa tutunma zayıf
HOLLOW_ML = 40.0              # plaka hacmi bunun üstünde ve kesit büyükse boşaltma önerilir
HOLLOW_AREA_MM2 = 1500.0
TRANSITION_JUMP_S = 10.0      # alt ↔ normal pozlama farkı bundan büyükse geçiş katmanı önerilir


def suggestions(areas_mm2, resin, printer=None) -> list[tuple[str, str]]:
    a = np.asarray(areas_mm2, float)
    lh = float(resin["layer_thickness_mm"])
    out: list[tuple[str, str]] = []
    e = float(resin["exposure_s"])
    rng = resin.get("exposure_range_s")
    if rng and not (rng[0] - 1e-9 <= e <= rng[1] + 1e-9):
        out.append(("uyarı", f"Pozlama {e:g} s, üreticinin önerdiği {rng[0]:g}–{rng[1]:g} s aralığının dışında"))
    if not resin.get("verified"):
        out.append(("öneri", "Bu reçine profili baskıyla doğrulanmadı: önce Plaka Tanımları → Kalibrasyon parçası "
                             "ile birkaç pozlamada ayrı baskı alarak doğru pozlamayı bulun (Pozlama merdiveni bu "
                             "yazıcıda katman başına pozlamayı uygulamayabilir — deneysel)"))
    b, nt = float(resin["bottom_exposure_s"]), int(resin.get("transition_layers", 0) or 0)
    if b - e > TRANSITION_JUMP_S and nt == 0:
        out.append(("öneri", f"Alt ({b:g} s) ile normal ({e:g} s) pozlama arasında geçiş katmanı yok: 4–8 geçiş "
                             "katmanı ani kesit çizgisini ve fil ayağını azaltır"))
    if len(a):
        first = float(a[0])
        nb = int(resin["bottom_layers"])
        if 0 < first < SMALL_CONTACT_MM2 and nb < 4:
            out.append(("uyarı", f"Plakaya temas alanı küçük ({first:.0f} mm²) ve {nb} alt katman: taban (Destek "
                                 "paneli → İzdüşüm/Dışbükey) ekleyin ya da alt katmanı 4–6'ya çıkarın"))
        vol_ml = float(a.sum() * lh / 1000)
        if vol_ml > HOLLOW_ML and float(a.max()) > HOLLOW_AREA_MM2:
            out.append(("öneri", f"Hacim {vol_ml:.0f} ml ve en büyük kesit {a.max():.0f} mm²: Boşalt (duvar 2 mm, "
                                 "drenaj delikli) reçineyi ve ayrılma kuvvetini azaltır"))
    return out
