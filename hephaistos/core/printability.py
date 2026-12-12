"""Baskı uygunluk denetimi (onaylı tasarım U-A; PreForm "Live Printability Check" benzeri).

Dağınık denetimleri tek listede toplar: desteksiz nesne, kalan desteksiz ada, reçine tuzağı/vantuz, baskı
hacmi, ince duvar, çakışan nesne, büyük kesit ve ani alan artışı (dilim varsa). Her denetim: ok True (sorun yok) / False (uyarı) /
None (bilinmiyor — ör. dilimlenmeden alan artışı). `tool`: satıra tıklayınca açılacak araç.
Arka plan iş parçacığında çalışabilir (sahneye dokunmaz; nesne listesi + kopya veriler alır).
"""
from __future__ import annotations

from dataclasses import dataclass

TRAP_VOXEL = 0.8     # hızlı denetim için kaba ızgara (Delik panelindeki ayrıntılı arama 0.3 mm)
LARGE_AREA_MM2 = 5000.0   # bu kesitin üstü: ayrılma (peel) kuvveti yüksek (Formware LargeCrossSection)
COLLISION_CELL = 0.5      # çakışma denetimi ızgarası (mm)


def colliding_pairs(objs, cell: float = COLLISION_CELL) -> list[tuple[str, str]]:
    """Aynı plakada gerçek XY izleri (modelin üçgen izdüşümü) kesişen nesne çiftleri (Formware Collisions).
    Sınır kutusu kesişmeyen çiftlere bakılmaz. Destekler hesaba katılmaz."""
    import numpy as np
    from .arrange import _footprint_mask
    eye = np.eye(4)
    data = []
    for o in objs:
        w = o.world_mesh()
        if len(w.faces):
            mask, origin = _footprint_mask(w, eye, cell, 0.0)
            data.append((o, mask, origin, w.bounds))
    out = []
    for i, (a, ma, oa, ba) in enumerate(data):
        for b, mb, ob, bb in data[i + 1:]:
            if getattr(a, "plate", 0) != getattr(b, "plate", 0):
                continue
            if (ba[1][:2] <= bb[0][:2]).any() or (bb[1][:2] <= ba[0][:2]).any():
                continue
            d = np.round((ob - oa) / cell).astype(int)          # b'nin a ızgarasındaki kayması (x, y)
            ys, xs = max(0, d[1]), max(0, d[0])
            ye, xe = min(ma.shape[0], d[1] + mb.shape[0]), min(ma.shape[1], d[0] + mb.shape[1])
            if ye > ys and xe > xs and (ma[ys:ye, xs:xe] & mb[ys - d[1]:ye - d[1], xs - d[0]:xe - d[0]]).any():
                out.append((a.name, b.name))
    return out


@dataclass
class Check:
    key: str
    ok: bool | None
    text: str
    tool: str = ""


def run_checks(objs, fits: list[bool], islands: int | None, slice_report: dict | None,
               thin_mm: float = 0.4, cancel=None, unverified: int = 0,
               large_area_mm2: float = LARGE_AREA_MM2) -> list[Check]:
    """`islands`: doğrulanmış nesnelerdeki kalan ada sayısı (destekli nesne yoksa None); `unverified`: adaları
    hiç hesaplanmamış destekli nesne sayısı (ör. Tango'dan gelen destek) — bunlar için "ada yok" denmez."""
    from .analysis import thin_faces
    from .holes import find_traps
    out: list[Check] = []
    if not objs:
        return out
    bare = [o.name for o in objs if o.supports is None]
    out.append(Check("support", not bare, "Tüm nesneler destekli" if not bare else
                     f"Desteksiz nesne: {len(bare)} ({', '.join(bare[:2])}{'…' if len(bare) > 2 else ''})", "support"))
    if islands is not None:
        tail = f" · {unverified} nesne doğrulanmadı" if unverified else ""
        if islands:
            out.append(Check("islands", False, f"Kalan desteksiz ada: {islands}{tail}", "support"))
        elif unverified:
            out.append(Check("islands", None, f"Kalan ada: {unverified} nesnede doğrulanmadı → Destek", "support"))
        else:
            out.append(Check("islands", True, "Desteksiz ada yok", "support"))
    n_traps = 0
    thin_area = 0.0
    for o in objs:
        if cancel is not None and cancel.is_set():
            return out
        w = o.world_mesh()
        try:
            n_traps += len(find_traps(w, voxel=TRAP_VOXEL))
        except Exception:  # noqa: BLE001 — bozuk mesh denetimi düşürmesin
            pass
        mask, _ = thin_faces(w, thin_mm)
        thin_area += float(w.area_faces[mask].sum())
    out.append(Check("traps", n_traps == 0, "Reçine tuzağı / vantuz yok" if n_traps == 0 else
                     f"Reçine tuzağı / vantuz: {n_traps} boşluk → Delik", "hole"))
    pairs = colliding_pairs(objs)
    out.append(Check("collision", not pairs, "Çakışan nesne yok" if not pairs else
                     f"Çakışan nesne: {len(pairs)} çift ({pairs[0][0]} ↔ {pairs[0][1]}) → Diz", "arrange"))
    out_n = sum(not f for f in fits)
    out.append(Check("volume", out_n == 0, "Baskı hacmi içinde" if out_n == 0 else
                     f"Baskı hacmi dışında: {out_n} nesne", "arrange"))
    out.append(Check("thin", thin_area == 0, f"İnce yer yok (< {thin_mm:g} mm)" if thin_area == 0 else
                     f"İnce yer: {thin_area:.1f} mm² (< {thin_mm:g} mm) → Onar", "repair"))
    if slice_report is not None and "max_area_mm2" in slice_report:
        a = float(slice_report["max_area_mm2"])
        out.append(Check("large_area", a <= large_area_mm2,
                         f"En büyük kesit {a:.0f} mm²" if a <= large_area_mm2 else
                         f"Büyük kesit: {a:.0f} mm² (katman {slice_report.get('max_layer', '?')}) → Yönlendir", "orient"))
    if slice_report is None:
        out.append(Check("jumps", None, "Ani alan artışı: dilimlemede bakılır", "slice"))
    else:
        j = slice_report.get("jumps", [])
        out.append(Check("jumps", not j, "Ani alan artışı yok" if not j else
                         f"Ani alan artışı: katman {j[0][0]} (+{len(j) - 1} daha)" if len(j) > 1 else
                         f"Ani alan artışı: katman {j[0][0]}", "slice"))
    return out


def summary(checks: list[Check]) -> tuple[str, str]:
    """Rozet: (durum, metin) — durum "ok" | "warn"."""
    bad = sum(c.ok is False for c in checks)
    if not checks:
        return "ok", "Plaka boş"
    return ("ok", "Baskıya uygun ✓") if bad == 0 else ("warn", f"{bad} uyarı ▾")
