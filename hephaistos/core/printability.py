"""Baskı uygunluk denetimi (onaylı tasarım U-A; PreForm "Live Printability Check" benzeri).

Dağınık denetimleri tek listede toplar: desteksiz nesne, kalan desteksiz ada, reçine tuzağı/vantuz, baskı
hacmi, ince duvar, ani alan artışı (dilim varsa). Her denetim: ok True (sorun yok) / False (uyarı) /
None (bilinmiyor — ör. dilimlenmeden alan artışı). `tool`: satıra tıklayınca açılacak araç.
Arka plan iş parçacığında çalışabilir (sahneye dokunmaz; nesne listesi + kopya veriler alır).
"""
from __future__ import annotations

from dataclasses import dataclass

TRAP_VOXEL = 0.8     # hızlı denetim için kaba ızgara (Delik panelindeki ayrıntılı arama 0.3 mm)


@dataclass
class Check:
    key: str
    ok: bool | None
    text: str
    tool: str = ""


def run_checks(objs, fits: list[bool], islands: int | None, slice_report: dict | None,
               thin_mm: float = 0.4, cancel=None, unverified: int = 0) -> list[Check]:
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
    out_n = sum(not f for f in fits)
    out.append(Check("volume", out_n == 0, "Baskı hacmi içinde" if out_n == 0 else
                     f"Baskı hacmi dışında: {out_n} nesne", "arrange"))
    out.append(Check("thin", thin_area == 0, f"İnce yer yok (< {thin_mm:g} mm)" if thin_area == 0 else
                     f"İnce yer: {thin_area:.1f} mm² (< {thin_mm:g} mm) → Onar", "repair"))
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
