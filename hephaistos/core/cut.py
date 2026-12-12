"""Düzlemsel kes + bağlantı pimleri (onaylı tasarım K-A; PrusaSlicer/Bambu/Lychee kesme aracı benzeri).

Model bir düzlemle ikiye ayrılır (manifold3d split_by_plane). Bağlantı "pin": iki parçanın kesik yüzüne
toleranslı yuva açılır, pimler AYRI nesne olarak üretilir (dowel — parçalarda desteksiz erkek çıkıntı olmaz).
Pim konumları kesitin içinde kenardan ≥ pim çapı uzakta, alana göre 1–4 adet, birbirinden en uzak seçilir.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import trimesh
import trimesh.transformations as tf

from .holes import _from_manifold
from .modeling import _manifold_or_repair

AXES = {"z": (0.0, 0.0, 1.0), "x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0)}


@dataclass
class CutSettings:
    axis: str = "z"
    offset: float = 0.0          # düzlemin eksen boyunca dünya konumu (mm)
    tilt_x: float = 0.0          # derece
    tilt_y: float = 0.0
    connector: str = "pin"       # none | pin
    pin_d: float = 3.0
    pin_depth: float = 4.0       # her parçaya giren derinlik
    tolerance: float = 0.15      # yuva çapı = pin_d + 2·tol, derinlik + tol
    max_pins: int = 4
    lay_flat: bool = True        # kesik yüzü plakaya yatır
    pin_shape: str = "circle"    # circle | hex | square (köşeli pim dönmez)
    taper: float = 1.0           # uç yarıçapı / kesit düzlemindeki yarıçap; <1 konik


@dataclass
class CutResult:
    parts: list[trimesh.Trimesh]                     # [normal tarafı, karşı taraf] (dünya koordinatı)
    pins: list[trimesh.Trimesh] = field(default_factory=list)
    pin_points: list[np.ndarray] = field(default_factory=list)
    normal: np.ndarray = None
    origin: np.ndarray = None


def plane(s: CutSettings) -> tuple[np.ndarray, np.ndarray]:
    """(normal, düzlem üzerindeki nokta) — eksen normali X/Y eğimleriyle döndürülür."""
    n = np.array(AXES[s.axis], float)
    rot = tf.euler_matrix(np.radians(s.tilt_x), np.radians(s.tilt_y), 0.0)[:3, :3]
    n = rot @ n
    n /= np.linalg.norm(n)
    origin = np.array(AXES[s.axis], float) * s.offset
    return n, origin


def pin_points(mesh: trimesh.Trimesh, normal, origin, pin_d: float, max_pins: int = 4) -> list[np.ndarray]:
    """Kesit poligonlarının içinde, kenardan ≥ pin_d uzakta pim merkezleri (dünya koordinatı)."""
    sec = mesh.section(plane_origin=origin, plane_normal=normal)
    if sec is None:
        return []
    planar, to_3d = sec.to_2D()
    out = []
    for poly in sorted(planar.polygons_full, key=lambda p: -p.area):
        inner = poly.buffer(-pin_d)
        if inner.is_empty:
            continue
        k = 1 if poly.area < 150 else 2 if poly.area < 600 else 3 if poly.area < 1500 else 4
        k = min(k, max_pins - len(out))
        if k <= 0:
            break
        minx, miny, maxx, maxy = inner.bounds
        g = np.mgrid[minx:maxx:24j, miny:maxy:24j].reshape(2, -1).T
        from shapely import contains_xy
        cand = g[contains_xy(inner, g[:, 0], g[:, 1])]
        if not len(cand):
            rp = inner.representative_point()
            cand = np.array([[rp.x, rp.y]])
        c = np.array([inner.centroid.x, inner.centroid.y])
        chosen = [cand[np.argmin(np.linalg.norm(cand - c, axis=1))]] if k == 1 else \
            [cand[np.argmax(np.linalg.norm(cand - c, axis=1))]]
        while len(chosen) < k:                      # en uzak nokta örneklemesi
            d = np.min(np.linalg.norm(cand[:, None] - np.array(chosen)[None], axis=2), axis=1)
            if d.max() < pin_d * 2:
                break
            chosen.append(cand[np.argmax(d)])
        for p in chosen:
            out.append(trimesh.transform_points([[p[0], p[1], 0.0]], to_3d)[0])
    return out


SEGMENTS = {"circle": 32, "hex": 6, "square": 4}


def _hole_radius(r: float, tol: float, shape: str) -> float:
    """Çokgen yuvada tolerans çevrel yarıçapa tol/cos(π/n) eklenir → düz kenarda boşluk tam `tol`."""
    return r + tol / np.cos(np.pi / SEGMENTS[shape])


def _prism(center, normal, radius: float, length: float, shape: str = "circle", taper: float = 1.0):
    """Kesit düzleminde (center) yarıçapı `radius`, iki ucunda radius·taper olan, normal boyunca simetrik pim."""
    import manifold3d as mf
    half = mf.Manifold.cylinder(length / 2, radius, radius * taper, SEGMENTS[shape])
    c = half + half.mirror((0, 0, 1))
    R = np.asarray(trimesh.geometry.align_vectors([0, 0, 1], normal), float)
    R[:3, 3] = center
    return c.transform(R[:3, :].tolist())


def _lay_flat(part: trimesh.Trimesh, face_dir) -> trimesh.Trimesh:
    """Kesik yüzün dış normali `face_dir` → −Z olacak biçimde döndür, plakaya indir."""
    part = part.copy()
    part.apply_transform(trimesh.geometry.align_vectors(face_dir, [0, 0, -1]))
    part.apply_translation((0, 0, -part.bounds[0][2]))
    return part


def cut(mesh: trimesh.Trimesh, s: CutSettings) -> CutResult:
    """Dünya koordinatındaki mesh'i keser. Parçalardan biri boşsa (düzlem modeli kesmiyor) ValueError."""
    n, o = plane(s)
    man = _manifold_or_repair(mesh)
    off = float(np.dot(n, o))
    pos, neg = man.split_by_plane(n.tolist(), off)
    if pos.is_empty() or neg.is_empty():
        raise ValueError("Kesme düzlemi modeli kesmiyor")
    pts, pins = [], []
    if s.connector == "pin":
        pts = pin_points(mesh, n, o, s.pin_d, s.max_pins)
        if not pts:     # ör. boşaltılmış parçada kesit ince bir duvar halkası: pim sessizce atlanmasın
            raise ValueError(f"Kesit Ø{s.pin_d:g} mm pim için fazla ince (yuva, kesit kenarından en az pim çapı "
                             "kadar içeride olmalı). Pim Ø'ını küçültün ya da Bağlantı: Yok seçin.")
        r_hole = _hole_radius(s.pin_d / 2, s.tolerance, s.pin_shape)
        for p in pts:
            hole = _prism(p, n, r_hole, 2 * (s.pin_depth + s.tolerance), s.pin_shape, s.taper)
            pos, neg = pos - hole, neg - hole
            pins.append(_from_manifold(_prism(p, n, s.pin_d / 2, 2 * s.pin_depth - 0.2, s.pin_shape, s.taper)))
    a, b = _from_manifold(pos), _from_manifold(neg)
    if s.lay_flat:
        a, b = _lay_flat(a, -n), _lay_flat(b, n)
        laid = []
        for pin in pins:                      # pimler yatık basılır: eksen plakaya paralel
            q = pin.copy()
            q.apply_transform(trimesh.geometry.align_vectors(n, [1, 0, 0]))
            q.apply_translation((0, 0, -q.bounds[0][2]))
            laid.append(q)
        pins = laid
    return CutResult([a, b], pins, pts, n, o)
