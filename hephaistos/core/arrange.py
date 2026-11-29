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


def _occupied_rect(o: SceneObject, margin: float) -> tuple[float, float, float, float]:
    """Nesnenin (destekleri dahil) XY izi, her yanda `margin` taban payıyla."""
    lo, hi = o.world_bounds()
    if o.supports is not None and len(o.supports.vertices):
        lo = np.minimum(lo, o.supports.bounds[0])
        hi = np.maximum(hi, o.supports.bounds[1])
    return float(lo[0] - margin), float(lo[1] - margin), float(hi[0] + margin), float(hi[1] + margin)


def _find_spot(o: SceneObject, rects: list, W: float, H: float, spacing: float, margin: float,
               step: float = 2.0):
    """Plakadaki ilk boş yer (önden-soldan tarama). Döner: (matris, kaplanan dikdörtgen) ya da None.
    Sığmazsa ve desteği yoksa 90° çevrilerek denenir."""
    options = [o.matrix]
    if o.supports is None:
        options.append(T.rotate(o, "z", 90))
    R = np.array(rects, float).reshape(-1, 4)
    for m in options:
        lo, hi = SceneObject(o.name, o.mesh, m).world_bounds()
        fw, fh = hi[0] - lo[0] + 2 * margin, hi[1] - lo[1] + 2 * margin
        if fw > W + 1e-9 or fh > H + 1e-9:
            continue
        xs = np.arange(0.0, W - fw + 1e-9, step)
        ys = np.arange(0.0, H - fh + 1e-9, step)
        cx, cy = np.meshgrid(xs, ys)          # satır satır: önce y, sonra x
        cx, cy = cx.ravel(), cy.ravel()
        free = np.ones(len(cx), bool)
        for x0, y0, x1, y1 in R:
            free &= ~((cx < x1 + spacing) & (x0 < cx + fw + spacing) & (cy < y1 + spacing) & (y0 < cy + fh + spacing))
        hit = np.nonzero(free)[0]
        if len(hit):
            x, y = cx[hit[0]], cy[hit[0]]
            shift = tf.translation_matrix((x + margin - lo[0], y + margin - lo[1], 0))
            return shift @ m, (x, y, x + fw, y + fh)
    return None


def place_new(new: list[SceneObject], existing: list[SceneObject], plate_count: int, active: int, volume,
              spacing: float = 3.0, base_margin: float = 2.5) -> tuple[list[Placement], int]:
    """Yeni modelleri mevcutları oynatmadan yerleştir (docs/superpowers/specs/2026-11-28-coklu-plaka-y2-design.md).

    Etkin plaka boşsa yeni modeller `arrange` ile ortalanır. Doluysa önce etkin plakanın, sonra diğer dolu
    plakaların boş yerleri; kalanlar boş ve yeni plakalara `arrange` ile. Döner: (yerleşimler, plaka sayısı)."""
    W, H = float(volume[0]), float(volume[1])
    count = max(1, plate_count)
    order = [(active + k) % count for k in range(count)]
    occ: dict[int, list] = {}
    for o in existing:
        occ.setdefault(o.plate, []).append(_occupied_rect(o, base_margin))
    out: list[Placement] = []
    left = sorted(new, key=lambda o: -np.prod(T.size(o)[:2]))
    if occ.get(active):
        rest = []
        for o in left:
            for p in (q for q in order if occ.get(q)):
                spot = _find_spot(o, occ[p], W, H, spacing, base_margin)
                if spot is not None:
                    out.append(Placement(o, spot[0], p))
                    occ[p].append(spot[1])
                    break
            else:
                rest.append(o)
        left = rest
    if left:
        pl = arrange(left, volume, spacing=spacing, base_margin=base_margin)
        k = max(p.plate for p in pl) + 1
        empties = [p for p in order if not occ.get(p)]
        targets = empties[:k] + list(range(count, count + max(0, k - len(empties))))
        for p in pl:
            p.plate = targets[p.plate]
        out += pl
        count = max(count, max(targets) + 1)
    return out, count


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
