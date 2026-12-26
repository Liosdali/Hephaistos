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


def _footprint_mask(mesh, m: np.ndarray, cell: float, pad: float) -> tuple[np.ndarray, np.ndarray]:
    """Mesh'in `m` ile dönüştürülmüş XY izi (üçgenlerin izdüşümü), `pad` mm genişletilmiş. Döner: (maske, sol-alt xy)."""
    import cv2
    v = _xform(mesh.vertices, m)[:, :2]
    origin = v.min(axis=0) - pad - cell
    size = np.ceil((v.max(axis=0) - origin + pad + cell) / cell).astype(int) + 1
    mask = np.zeros((size[1], size[0]), np.uint8)
    faces = mesh.faces
    nz = (mesh.face_normals @ m[:3, :3].T)[:, 2] if len(faces) else np.zeros(0)
    if (nz < 0).any():        # kapalı mesh: izdüşüm = aşağı bakan üçgenlerin izdüşümü (yarı iş)
        faces = faces[nz < 0]
    tri = np.round((v[faces] - origin) / cell).astype(np.int32)
    cv2.fillPoly(mask, tri, 1)
    r = int(np.ceil(pad / cell))
    if r:
        mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    return mask, origin


def _xform(pts, m):
    return pts @ m[:3, :3].T + m[:3, 3]


def nest(objs: list[SceneObject], volume, spacing: float = 3.0, base_margin: float = 0.0,
         allow_rotate: bool = True, first_plate: int = 0, cell: float = 1.0) -> list[Placement]:
    """Gerçek şekle göre yerleştirme (Formware NestAlgoritm.Irregular): her nesnenin üçgen izdüşümü `cell` mm
    ızgarada, aralığın yarısı + taban payı kadar genişletilir; büyükten küçüğe, 0/90/180/270° (desteksizler)
    denenerek plakada sol-alttan ilk boş yere (matchTemplate ile çakışma sayısı 0) konur; sığmayan yeni plakaya.
    Böylece halkanın deliğine ya da L'nin boş köşesine küçük parça girer. Her plaka sonunda ortalanır."""
    import cv2
    W, H = float(volume[0]), float(volume[1])
    half = spacing / 2
    gw, gh = int(np.floor((W + spacing) / cell)), int(np.floor((H + spacing) / cell))
    pad = half + base_margin
    order = sorted(objs, key=lambda o: -float(np.prod(T.size(o)[:2])))
    plates: list[np.ndarray] = []
    placed: list[list] = []                          # plaka başına [(nesne, matris, (r0, c0, r1, c1))]
    for o in order:
        angles = (0, 90, 180, 270) if allow_rotate and o.supports is None else (0,)
        opts = []
        for a in angles:
            m = T.rotate(o, "z", a) if a else o.matrix
            mask, origin = _footprint_mask(o.mesh, m, cell, pad)
            if mask.shape[0] <= gh and mask.shape[1] <= gw:
                opts.append((m, mask, origin))
        if not opts:                                 # plakadan büyük: tek başına yeni plakaya (raf dizmedeki gibi)
            plates.append(np.zeros((gh, gw), np.uint8))
            placed.append([(o, o.matrix, None)])
            continue
        best = None
        for pi in range(len(plates) + 1):
            occ = plates[pi] if pi < len(plates) else np.zeros((gh, gw), np.uint8)
            for m, mask, origin in opts:
                res = cv2.matchTemplate(occ.astype(np.float32), mask.astype(np.float32), cv2.TM_CCORR)
                free = np.argwhere(res < 0.5)        # satır = y (önce), sütun = x
                if len(free):
                    r, c = free[0]
                    key = (r + mask.shape[0], c)     # en alçak üst kenar, sonra en sol
                    if best is None or key < best[0]:
                        best = (key, pi, m, mask, origin, r, c)
            if best is not None:
                break
        _, pi, m, mask, origin, r, c = best
        if pi == len(plates):
            plates.append(np.zeros((gh, gw), np.uint8))
            placed.append([])
        plates[pi][r:r + mask.shape[0], c:c + mask.shape[1]] |= mask
        x, y = -half + c * cell, -half + r * cell
        placed[pi].append((o, tf.translation_matrix((x - origin[0], y - origin[1], 0)) @ m,
                           (r, c, r + mask.shape[0], c + mask.shape[1])))
    out: list[Placement] = []
    for pi, items in enumerate(placed):
        boxes = [b for _, _, b in items if b is not None]
        if boxes:                                    # kullanılan bölgeyi plaka ortasına kaydır
            r0, c0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
            r1, c1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
            dx = (gw - (c1 - c0)) / 2 * cell - c0 * cell
            dy = (gh - (r1 - r0)) / 2 * cell - r0 * cell
            shift = tf.translation_matrix((dx, dy, 0))
        for o, m, b in items:
            if b is None:                            # büyük nesne: plaka ortasına
                lo, hi = SceneObject(o.name, o.mesh, m).world_bounds()
                m = tf.translation_matrix((W / 2 - (lo[0] + hi[0]) / 2, H / 2 - (lo[1] + hi[1]) / 2, 0)) @ m
            else:
                m = shift @ m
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
              spacing: float = 3.0, base_margin: float = 2.5, nest_shapes: bool = False
              ) -> tuple[list[Placement], int]:
    """Yeni modelleri mevcutları oynatmadan yerleştir (docs/superpowers/specs/2026-11-28-coklu-plaka-y2-design.md).

    Etkin plaka boşsa yeni modeller `arrange` (nest_shapes: gerçek şekle göre `nest`) ile ortalanır. Doluysa önce etkin plakanın, sonra diğer dolu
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
        pl = (nest if nest_shapes else arrange)(left, volume, spacing=spacing, base_margin=base_margin)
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
    """Nesnenin `count` kopyası (aynı mesh paylaşılır = bağlı kopya, matris kopyalanır). Temas noktaları (yerel)
    da taşınır: kopyanın desteği düzenlenebilir kalır."""
    return [SceneObject(f"{o.name} ({i + 2})", o.mesh, o.matrix.copy(), plate=o.plate,
                        supports=None if o.supports is None else o.supports.copy(), anchors=o.anchors,
                        no_support=o.no_support)
            for i in range(count)]


def linked_copies(o: SceneObject, objs: list[SceneObject], tol: float = 1e-6) -> list[tuple[SceneObject, np.ndarray]]:
    """Bağlı kopyalar (Formware FLinkedCopy): aynı mesh'i paylaşan, aynı dönüş/ölçekteki diğer nesneler ve
    o'dan onlara götüren XY ötelemesi (kopya o'nun Z kaldırmasını alır, taban plakada kalır). Döndürülmüş ya da
    ölçeklenmiş ya da kilitli kopya bağlı sayılmaz."""
    out = []
    for x in objs:
        if x is o or x.mesh is not o.mesh or x.locked:
            continue
        if np.allclose(x.matrix[:3, :3], o.matrix[:3, :3], atol=tol):
            d = x.matrix[:3, 3] - o.matrix[:3, 3]
            out.append((x, tf.translation_matrix((d[0], d[1], 0.0))))
    return out
