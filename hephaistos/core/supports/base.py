"""Taban plakası (raft) ve otomatik destek hattı.

Taban tipleri (Tango "Base" sekmesi):
  - "projected": destek ayaklarının çevresinden (tampon) oluşan izdüşüm alanı — Tango'nun D.va
    plakalarındaki yuvarlatılmış çokgenler
  - "convex": tüm ayakları saran dışbükey taban
  - "none": taban yok, ayaklar doğrudan plakaya
Tabanda delikler (perforasyon) isteğe bağlıdır; reçinenin akmasını ve tabanın sökülmesini kolaylaştırır.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import trimesh
from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.ops import unary_union

from .geometry import BarSettings, SupportStructure, build_bars
from ..analysis import find_islands
from .points import AnchorSettings, Anchors, _project_up, generate_anchors


@dataclass
class BaseSettings:
    kind: str = "projected"       # projected | convex | none
    thickness: float = 0.5        # Tango D.va tabanı ≈ 0.5 mm
    margin: float = 2.5           # ayak çevresine tampon (mm)
    chamfer: float = 0.2          # üst kenar pahı (sökmeyi kolaylaştırır)
    perforate: bool = True
    hole_diameter: float = 1.2
    hole_spacing: float = 3.0
    hole_keepout: float = 1.6     # ayak merkezine en yakın delik mesafesi


@dataclass
class SupportSettings:
    z_lift: float = 5.0           # kullanıcının Tango projelerinde model alt z = 5.0 mm
    anchors: AnchorSettings = field(default_factory=AnchorSettings)
    bars: BarSettings = field(default_factory=BarSettings)
    base: BaseSettings = field(default_factory=BaseSettings)
    style: str = "bar"               # bar | tree
    verify_rounds: int = 3           # kalan adaları yeniden destekleme turu
    verify_min_area: float = 0.05    # bundan küçük adalar (mm²) baskıda tolere edilir (Tango plakalarında ≤0.46)


def base_outline(feet_xy: np.ndarray, s: BaseSettings) -> Polygon | MultiPolygon | None:
    if s.kind == "none" or len(feet_xy) == 0:
        return None
    pts = [Point(*p) for p in feet_xy]
    if s.kind == "convex":
        shape = unary_union(pts).convex_hull.buffer(s.margin, quad_segs=8)
    else:
        shape = unary_union([p.buffer(s.margin, quad_segs=8) for p in pts])
        shape = shape.buffer(s.margin * 0.6, quad_segs=8).buffer(-s.margin * 0.6, quad_segs=8)  # boşlukları kapat
    if s.perforate:
        minx, miny, maxx, maxy = shape.bounds
        xs = np.arange(minx + s.hole_spacing / 2, maxx, s.hole_spacing)
        ys = np.arange(miny + s.hole_spacing / 2, maxy, s.hole_spacing)
        g = np.stack(np.meshgrid(xs, ys), -1).reshape(-1, 2)
        if len(g):
            d = np.min(np.linalg.norm(g[:, None, :] - feet_xy[None, :, :], axis=2), axis=1)
            inner = shape.buffer(-(s.hole_diameter / 2 + 0.8))
            holes = [Point(*p).buffer(s.hole_diameter / 2, quad_segs=6) for p, dd in zip(g, d)
                     if dd > s.hole_keepout and inner.contains(Point(*p))]
            if holes:
                shape = shape.difference(unary_union(holes))
    return shape


def base_mesh(outline, s: BaseSettings) -> trimesh.Trimesh | None:
    if outline is None or outline.is_empty:
        return None
    polys = list(outline.geoms) if isinstance(outline, MultiPolygon) else [outline]
    parts = []
    for poly in polys:
        if poly.area < 1e-3:
            continue
        lower_h = max(s.thickness - s.chamfer, s.thickness * 0.5)
        parts.append(trimesh.creation.extrude_polygon(poly, lower_h))
        if s.thickness - lower_h > 1e-6:
            top = poly.buffer(-(s.thickness - lower_h))  # 45° pah
            if not top.is_empty:
                for tp in (list(top.geoms) if isinstance(top, MultiPolygon) else [top]):
                    m = trimesh.creation.extrude_polygon(tp, s.thickness - lower_h)
                    m.apply_translation((0, 0, lower_h))
                    parts.append(m)
    return trimesh.util.concatenate(parts) if parts else None


@dataclass
class SupportResult:
    lift: float                     # modelin Z'de kaldırıldığı miktar
    anchors: Anchors
    structure: SupportStructure
    base: trimesh.Trimesh | None
    outline: object = None
    tree: object = None

    def mesh(self) -> trimesh.Trimesh | None:
        sup = [self.structure.mesh()] if self.tree is None else [self.tree.mesh(), self.structure.mesh()]
        parts = [m for m in (*sup, self.base) if m is not None]
        return trimesh.util.concatenate(parts) if parts else None


def auto_support(mesh: trimesh.Trimesh, s: SupportSettings | None = None,
                 anchors: Anchors | None = None) -> tuple[trimesh.Trimesh, SupportResult]:
    """Modeli Z'de kaldırır, ankraj → çubuk → taban üretir. Döner: (kaldırılmış model, destek sonucu).

    `anchors` verilirse (elle düzenlenmiş, kaldırılmış model koordinatında) üretim atlanır ve
    doğrulama turu çalışmaz — kullanıcının kararına dokunulmaz.
    """
    user_anchors = anchors
    s = s or SupportSettings()
    m = mesh.copy()
    lift = s.z_lift - m.bounds[0][2]
    m.apply_translation((0, 0, lift))
    bar_s = s.bars
    base_z = s.base.thickness if s.base.kind != "none" else 0.0
    bar_s = BarSettings(**{**bar_s.__dict__, "base_z": base_z})
    anchors = user_anchors if user_anchors is not None else generate_anchors(m, s.anchors)
    st = build_bars(m, anchors, bar_s)
    rounds = 0
    for _ in range(0 if user_anchors is not None else s.verify_rounds):  # doğrulama: destekli modelde kalan adalara yeni ankraj
        sup = st.mesh()
        comb = trimesh.util.concatenate([m, sup]) if sup is not None else m
        isl = find_islands(comb, cell_mm=s.anchors.island_cell_mm, min_area_mm2=s.verify_min_area)
        # taban henüz eklenmediği için destek ayakları (model altında) sahte ada görünür → yok say
        model_floor = float(m.bounds[0][2]) - 1e-3
        isl = [i for i in isl if i.z >= model_floor]
        if not isl:
            break
        P, N = _project_up(m, np.array([[i.x, i.y, i.z] for i in isl]))
        ok = ~np.isnan(P[:, 0])
        if not ok.any():
            break
        P, N = P[ok], N[ok]
        from scipy.spatial import cKDTree
        d, _ = cKDTree(anchors.points).query(P) if len(anchors) else (np.full(len(P), np.inf), None)
        P, N = P[d > 0.3], N[d > 0.3]
        if not len(P):
            break
        extra = Anchors(P, N, np.full(len(P), 1))
        st.extend(build_bars(m, extra, bar_s))
        anchors = Anchors(np.vstack([anchors.points, P]), np.vstack([anchors.normals, N]),
                          np.concatenate([anchors.kinds, extra.kinds]))
        rounds += 1
    tree = None
    if s.style == "tree":
        from .tree import build_tree
        tree, st = build_tree(m, st)
        feet = [f[0][:2] for f in tree.feet] + [b.end[:2] for b in st.bars if not b.on_model]
    else:
        feet = [b.end[:2] for b in st.bars if not b.on_model]
    feet = np.array(feet).reshape(-1, 2)
    outline = base_outline(feet, s.base)
    return m, SupportResult(lift, anchors, st, base_mesh(outline, s.base), outline, tree)


def verify_support(model: trimesh.Trimesh, supports: trimesh.Trimesh | None, min_area_mm2: float = 0.05,
                   cell_mm: float = 0.1) -> list:
    """Destekli modelde (aynı dünya koordinatında) hâlâ desteksiz başlayan adalar.

    Taban/ayak altı (model tabanının altı) sayılmaz. Döner: analysis.Island listesi (z artan)."""
    from ..analysis import find_islands
    comb = trimesh.util.concatenate([model, supports]) if supports is not None else model
    floor = float(model.bounds[0][2]) - 1e-3
    isl = [i for i in find_islands(comb, cell_mm=cell_mm, min_area_mm2=min_area_mm2) if i.z >= floor]
    return sorted(isl, key=lambda i: i.z)
