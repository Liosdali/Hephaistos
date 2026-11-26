"""Plakaya dizme (Tango "Arrange") ve çoğaltma.

Raf (shelf) yerleşimi: nesnelerin XY sınır kutuları (+ aralık + destek tabanı payı) büyükten küçüğe
satırlara dizilir; gerekirse 90° döndürülür; sığmayanlar sonraki plakaya taşar. Sonuç plaka
ortasına hizalanır. Nesnelerin Z konumu korunur.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from trimesh import transformations as tf

from . import transform as T
from .scene import SceneObject


@dataclass
class Placement:
    obj: SceneObject
    matrix: np.ndarray
    plate: int


def _footprint(o: SceneObject) -> tuple[float, float]:
    s = T.size(o)
    return float(s[0]), float(s[1])


def arrange(objs: list[SceneObject], volume, spacing: float = 3.0, base_margin: float = 0.0,
            allow_rotate: bool = True, first_plate: int = 0) -> list[Placement]:
    W, H = float(volume[0]), float(volume[1])
    pad = spacing + 2 * base_margin
    items = []
    for o in objs:
        w, h = _footprint(o)
        rot = False
        if allow_rotate and h > H - 2 * base_margin and w <= H - 2 * base_margin:
            w, h, rot = h, w, True
        items.append([o, w + pad, h + pad, rot])
    items.sort(key=lambda it: (-it[2], -it[1]))

    plates: list[list] = [[]]
    x = y = shelf_h = 0.0
    for it in items:
        _, w, h, _ = it
        if x > 0 and x + w > W + spacing:  # yeni raf
            x, y, shelf_h = 0.0, y + shelf_h, 0.0
        if y > 0 and y + h > H + spacing:  # yeni plaka
            plates.append([])
            x = y = shelf_h = 0.0
        plates[-1].append((it, x, y))
        x += w
        shelf_h = max(shelf_h, h)

    out: list[Placement] = []
    for pi, items_on in enumerate(plates):
        if not items_on:
            continue
        used_w = max(px + it[1] for it, px, _ in items_on) - spacing
        used_h = max(py + it[2] for it, _, py in items_on) - spacing
        ox, oy = (W - used_w) / 2, (H - used_h) / 2
        for (o, w, h, rot), px, py in items_on:
            m = T.rotate(o, "z", 90) if rot else o.matrix
            tmp = SceneObject(o.name, o.mesh, m)
            lo, hi = tmp.world_bounds()
            cx = ox + px + (w - spacing) / 2
            cy = oy + py + (h - spacing) / 2
            m = tf.translation_matrix((cx - (lo[0] + hi[0]) / 2, cy - (lo[1] + hi[1]) / 2, 0)) @ m
            out.append(Placement(o, m, first_plate + pi))
    return out


def overlaps(objs: list[SceneObject], tol: float = 1e-6) -> bool:
    """XY sınır kutuları kesişen nesne çifti var mı? (aynı plakada)"""
    boxes = [(o.plate, o.world_bounds()) for o in objs]
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            (pa, a), (pb, b) = boxes[i], boxes[j]
            if pa != pb:
                continue
            if (a[0][0] < b[1][0] - tol and b[0][0] < a[1][0] - tol and
                    a[0][1] < b[1][1] - tol and b[0][1] < a[1][1] - tol):
                return True
    return False


def duplicate(o: SceneObject, count: int) -> list[SceneObject]:
    """Nesnenin `count` kopyası (aynı mesh paylaşılır, matris kopyalanır)."""
    return [SceneObject(f"{o.name} ({i + 2})", o.mesh, o.matrix.copy(), plate=o.plate,
                        supports=None if o.supports is None else o.supports.copy())
            for i in range(count)]
