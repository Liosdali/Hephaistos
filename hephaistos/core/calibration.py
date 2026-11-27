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


def describe(features: dict) -> str:
    return ("Pimler Ø " + ", ".join(f"{d:g}" for d, _ in features["pins"]) + " mm · "
            "Delikler Ø " + ", ".join(f"{d:g}" for d, _ in features["holes"]) + " mm · "
            "Duvarlar " + ", ".join(f"{t:g}" for t, _ in features["walls"]) + " mm · "
            "Çıkıntılar " + ", ".join(f"{L:g}" for L, _ in features["ledges"]) + " mm")
