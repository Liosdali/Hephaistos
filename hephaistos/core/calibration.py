"""Reçine pozlama kalibrasyon parçası (özgün tasarım).

Yeni reçine profilleri "başlangıç değeri" olduğu için, kullanıcı pozlamayı bu parçayı basıp ayarlar:
  - Pim dizisi (Ø 0.3…1.2 mm): en ince sağlam basılan pim → az pozlama sınırı (kopuyorsa pozlama düşük)
  - Delik dizisi (Ø 0.4…2.0 mm, tabandan): en küçük açık kalan delik → fazla pozlama sınırı (kapanıyorsa yüksek)
  - İnce duvarlar (0.2…1.0 mm): en ince ayakta kalan duvar
  - Kademeli çıkıntı (1…5 mm, desteksiz): sarkma/çökme gözlemi
Ölçüler `features` sözlüğünde döner; arayüz/kılavuz bunları etiketler. Taban plakaya oturur (z = 0).
"""
from __future__ import annotations

import trimesh

from .holes import _from_manifold

PINS = (0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2)
HOLES = (0.4, 0.6, 0.8, 1.0, 1.4, 2.0)
WALLS = (0.2, 0.3, 0.4, 0.6, 0.8, 1.0)
LEDGES = (1.0, 2.0, 3.0, 4.0, 5.0)


def calibration_part(base=(40.0, 24.0, 2.0), feature_height: float = 5.0) -> tuple[trimesh.Trimesh, dict]:
    """Kalibrasyon parçasını üretir. Döner: (su geçirmez mesh, özellik konumları)."""
    import manifold3d as mf

    bx, by, bz = base
    body = mf.Manifold.cube((bx, by, bz))
    features: dict = {"pins": [], "holes": [], "walls": [], "ledges": []}
    x = 3.0  # 1. sıra: pimler (y = 4)
    for d in PINS:
        body = body + mf.Manifold.cylinder(feature_height, d / 2, d / 2, 24).translate((x, 4.0, bz))
        features["pins"].append((d, (x, 4.0)))
        x += 5.0
    x = 3.5  # 2. sıra: tabandan geçen delikler (y = 10)
    for d in HOLES:
        body = body - mf.Manifold.cylinder(bz + 2, d / 2, d / 2, 32).translate((x, 10.0, -1))
        features["holes"].append((d, (x, 10.0)))
        x += 6.0
    x = 3.0  # 3. sıra: ince duvarlar (y = 15..19)
    for t in WALLS:
        body = body + mf.Manifold.cube((t, 4.0, feature_height)).translate((x, 15.0, bz))
        features["walls"].append((t, (x, 15.0)))
        x += 5.5
    col_x, col_y = bx - 4.0, 2.0  # sağ kenarda sütun + desteksiz basamaklar
    body = body + mf.Manifold.cube((2.0, 2.0, feature_height + 4)).translate((col_x, col_y, bz))
    for k, length in enumerate(LEDGES):
        z = bz + 1.5 + k * 1.2
        body = body + mf.Manifold.cube((2.0, length, 0.6)).translate((col_x, col_y + 2.0, z))
        features["ledges"].append((length, z))
    return _from_manifold(body), features


LADDER_HOLES = (0.6, 0.8, 1.0, 1.5)      # her bantta y ekseni boyunca yatay delikler (aşırı pozlamada kapanır)
LADDER_FINS = (0.2, 0.3, 0.4, 0.6)       # blok yan yüzüne bitişik ince kanatlar (az pozlamada kopar/incelir)
LADDER_BLOCK = (10.0, 8.0)               # kumpasla ölçülecek blok (X genişlik, Y derinlik)


def default_ladder_exposures(resin, k: int = 6) -> list[float]:
    """Reçinenin önerilen aralığını (yoksa pozlama ±%20) %20 genişleterek k adım; BÜYÜKTEN küçüğe (alttan üste).
    Az pozlanan bant kopsa bile altındakiler kalır ve kopma noktası alt sınırı gösterir."""
    rng = resin.get("exposure_range_s") if hasattr(resin, "get") else None
    e = float(resin["exposure_s"])
    lo, hi = (float(rng[0]), float(rng[1])) if rng else (e * 0.8, e * 1.2)
    lo, hi = lo * 0.8, hi * 1.2
    step = (hi - lo) / max(1, k - 1)
    vals = [round((lo + i * step) * 20) / 20 for i in range(k)]   # 0.05 s adım
    return sorted({max(0.3, v) for v in vals}, reverse=True)


def exposure_ladder(exposures: list[float], band_mm: float = 3.0, base_mm: float = 2.0
                    ) -> tuple[trimesh.Trimesh, list[tuple[float, float, float]]]:
    """Pozlama merdiveni (özgün tasarım): taban + her biri `band_mm` yüksekliğinde bantlardan oluşan kule.
    Her bant: blok (genişlik ölçümü), yatay delikler, bitişik ince kanatlar; bant sınırlarında 0.3 mm oluk,
    sol yüzde bant numarası kadar küçük çıkıntı. Döner: (mesh, [(z0, z1, pozlama), …]) — z0/z1 bant sınırları."""
    import manifold3d as mf

    k = len(exposures)
    if not 1 <= k <= 8:
        raise ValueError("1–8 bant olmalı")
    bw, bd = LADDER_BLOCK
    x0, y0 = 3.0, 4.0
    height = k * band_mm
    body = mf.Manifold.cube((20.0, 16.0, base_mm))
    body = body + mf.Manifold.cube((bw, bd, height)).translate((x0, y0, base_mm))
    for j, t in enumerate(LADDER_FINS):                       # sağ yüzde kanatlar (tam boy, bloğa bitişik)
        body = body + mf.Manifold.cube((2.5, t, height)).translate((x0 + bw, y0 + 1.0 + 2.0 * j, base_mm))
    bands = []
    for b, e in enumerate(exposures):
        z0 = base_mm + b * band_mm
        zc = z0 + band_mm / 2
        for d, x in zip(LADDER_HOLES, (1.5, 3.8, 6.2, 8.4)):  # y boyunca delikler, bant ortasında
            hole = mf.Manifold.cylinder(bd + 2, d / 2, d / 2, 24).rotate((-90, 0, 0)).translate((x0 + x, y0 - 1, zc))
            body = body - hole
        for n in range(b + 1):                                 # sol yüzde bant numarası kadar çıkıntı
            body = body + mf.Manifold.cube((0.5, 0.5, 0.8)).translate((x0 - 0.5, y0 + 0.6 + 0.95 * n, zc - 0.4))
        if b:                                                  # bant sınırında oluk (bloğu çevreler)
            ring = (mf.Manifold.cube((bw + 0.6, bd + 0.6, 0.3)).translate((x0 - 0.3, y0 - 0.3, z0 - 0.15))
                    - mf.Manifold.cube((bw - 0.6, bd - 0.6, 0.3)).translate((x0 + 0.3, y0 + 0.3, z0 - 0.15)))
            body = body - ring
        bands.append((z0, z0 + band_mm, float(e)))
    return _from_manifold(body), bands


def export_ladder(path, printer, resin, exposures: list[float] | None = None, progress=None, band_mm: float = 3.0):
    """Merdiveni plakanın ortasına koyup bant pozlamalı .goo yazar. Döner: (GooFile, bantlar)."""
    from .slicing.export_goo import export_goo
    exposures = exposures or default_ladder_exposures(resin)
    mesh, bands = exposure_ladder(exposures, band_mm=band_mm)
    W, H, _ = printer.build_volume
    lo, hi = mesh.bounds
    mesh.apply_translation((W / 2 - (lo[0] + hi[0]) / 2, H / 2 - (lo[1] + hi[1]) / 2, -lo[2]))
    nb_mm = (resin["bottom_layers"] + resin.get("transition_layers", 0)) * resin["layer_thickness_mm"]
    if bands[0][0] < nb_mm:
        raise ValueError(f"taban ({bands[0][0]:g} mm) alt+geçiş katmanlarından ({nb_mm:g} mm) ince")
    g = export_goo(mesh, path, printer, resin, progress=progress, exposure_bands=bands)
    return g, bands


def describe_ladder(bands) -> str:
    return " · ".join(f"bant {i + 1} ({z0:g}–{z1:g} mm): {e:g} s" for i, (z0, z1, e) in enumerate(bands))


def describe(features: dict) -> str:
    return ("Pimler Ø " + ", ".join(f"{d:g}" for d, _ in features["pins"]) + " mm · "
            "Delikler Ø " + ", ".join(f"{d:g}" for d, _ in features["holes"]) + " mm · "
            "Duvarlar " + ", ".join(f"{t:g}" for t, _ in features["walls"]) + " mm · "
            "Çıkıntılar " + ", ".join(f"{L:g}" for L, _ in features["ledges"]) + " mm")
