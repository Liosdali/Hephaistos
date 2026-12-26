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
from ..analysis import find_islands_in, island_slices
from .points import AnchorSettings, Anchors, apply_exclusions, generate_anchors, project_islands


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
    feet_connect: str = "none"    # tabansızken ayak bağlantısı: none | minimal (en kısa ağ) | grid (üçgen ağ)
    feet_max_len: float = 12.0    # bundan uzun ayak rayı atılır (mm)


FEET_CONNECT = ("none", "minimal", "grid")


def feet_connectors(feet_xy: np.ndarray, s: BaseSettings, z: float) -> list[tuple[np.ndarray, np.ndarray]]:
    """Tabansız destekte ayakları plaka seviyesinde raylarla bağlar (Formware FeetConnector Minimal/Grid).

    grid: Delaunay üçgenleme kenarları; minimal: onların en kısa yayılan ağacı. `feet_max_len`'den uzun
    kenarlar atılır (ağ ormana bölünebilir). Döner: [(p0, p1)] — z yüksekliğinde yatay raylar.
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import minimum_spanning_tree
    from scipy.spatial import Delaunay, QhullError
    xy = np.unique(np.asarray(feet_xy, float).reshape(-1, 2), axis=0)
    if s.kind != "none" or s.feet_connect == "none" or len(xy) < 2:
        return []
    try:
        tri = Delaunay(xy).simplices
        e = np.sort(np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [0, 2]]]), axis=1)
        e = np.unique(e, axis=0)
    except (QhullError, ValueError):       # 2 nokta ya da hepsi aynı doğruda: sıralı zincir
        order = np.lexsort((xy[:, 1], xy[:, 0]))
        e = np.c_[order[:-1], order[1:]]
    L = np.linalg.norm(xy[e[:, 0]] - xy[e[:, 1]], axis=1)
    e, L = e[L <= s.feet_max_len], L[L <= s.feet_max_len]
    if s.feet_connect == "minimal" and len(e):
        g = minimum_spanning_tree(coo_matrix((L, (e[:, 0], e[:, 1])), shape=(len(xy), len(xy)))).tocoo()
        e = np.c_[g.row, g.col]
    return [(np.array([*xy[i], z]), np.array([*xy[j], z])) for i, j in e]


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
    islands: list | None = None     # doğrulamadan sonra kalan desteksiz adalar (doğrulanmadıysa None)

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
    verify = user_anchors is None and s.verify_rounds > 0
    cell = s.anchors.island_cell_mm
    # model değişmez: bir kez dilimlenir; ankraj adaları ve tüm doğrulama turları bu dilimi paylaşır
    m_slices = island_slices(m) if (verify or (user_anchors is None and s.anchors.islands)) else None
    if user_anchors is not None:
        anchors = user_anchors
    else:
        isl0 = find_islands_in([m_slices], *m.bounds, cell_mm=cell) if s.anchors.islands else None
        anchors = generate_anchors(m, s.anchors, islands=isl0)
    st = build_bars(m, anchors, bar_s)
    # taban henüz eklenmediği için destek ayakları (model altında) sahte ada görünür → yok say
    model_floor = float(m.bounds[0][2]) - 1e-3

    def check(sup_mesh, layers=None, anchored=False) -> list:
        parts = [m_slices]
        lo, hi = m.bounds.copy()
        if sup_mesh is not None and len(sup_mesh.faces):
            parts.append(island_slices(sup_mesh, only_layers=layers))
            lo, hi = np.minimum(lo, sup_mesh.bounds[0]), np.maximum(hi, sup_mesh.bounds[1])
        isl = find_islands_in(parts, lo, hi, cell_mm=cell, min_area_mm2=s.verify_min_area, only_layers=layers,
                              anchored=anchored and len(parts) == 2)
        return sorted((i for i in isl if i.z >= model_floor), key=lambda i: i.z)

    # turlar: yalnızca modele değen uç/ayak konileri (gövdeleri dilimlemekten kat kat ucuz); son rapor tam
    isl = check(st.contact_mesh(), anchored=True) if verify else None
    for _ in range(s.verify_rounds if verify else 0):  # doğrulama: destekli modelde kalan adalara yeni ankraj
        if not isl:
            break
        P, N = project_islands(m, isl)
        ok = ~np.isnan(P[:, 0])
        P, N = P[ok], N[ok]
        if len(P) and len(anchors):
            from scipy.spatial import cKDTree
            d, _ = cKDTree(anchors.points).query(P)
            P, N = P[d > 0.3], N[d > 0.3]
        if not len(P):
            break
        extra = apply_exclusions(m, Anchors(P, N, np.full(len(P), 1)), s.anchors)
        if not len(extra):
            break
        st.extend(build_bars(m, extra, bar_s))
        anchors = Anchors(np.vstack([anchors.points, extra.points]), np.vstack([anchors.normals, extra.normals]),
                          np.concatenate([anchors.kinds, extra.kinds]))
        # destek eklemek yeni ada doğurmaz (çubuklar tabana/modele bağlı, bileşenler yalnız birleşir):
        # yalnızca kalan adaların katmanlarını yeniden sına
        isl = check(st.contact_mesh(), layers=sorted({i.layer for i in isl}), anchored=True)
    tree = None
    if s.style == "tree":
        from .tree import build_tree
        tree, st = build_tree(m, st)
        feet = [f[0][:2] for f in tree.feet] + [b.end[:2] for b in st.bars if not b.on_model]
    else:
        feet = [b.end[:2] for b in st.bars if not b.on_model]
    if bar_s.braces or bar_s.lattice:  # çapraz bağlantı / kafes (ağaçta kalan düz çubuklar arasında da)
        from .geometry import brace_segments
        st.braces = brace_segments(st.bars, bar_s, m)
    feet = np.array(feet).reshape(-1, 2)
    st.braces = st.braces + feet_connectors(feet, s.base, z=bar_s.brace_width / 2)  # ray plakaya oturur
    outline = base_outline(feet, s.base)
    res = SupportResult(lift, anchors, st, base_mesh(outline, s.base), outline, tree)
    if verify:
        # rapor: basılacak son geometrinin (ağaç/taban dahil) tam doğrulaması — panel ayrıca hesaplamaz
        res.islands = check(res.mesh())
    return m, res


def verify_support(model: trimesh.Trimesh, supports: trimesh.Trimesh | None, min_area_mm2: float = 0.05,
                   cell_mm: float = 0.1) -> list:
    """Destekli modelde (aynı dünya koordinatında) hâlâ desteksiz başlayan adalar.

    Taban/ayak altı (model tabanının altı) sayılmaz. Döner: analysis.Island listesi (z artan)."""
    from ..analysis import island_slices_cached
    parts = [island_slices_cached(model)]
    lo, hi = model.bounds.copy()
    if supports is not None and len(supports.faces):
        parts.append(island_slices(supports))
        lo, hi = np.minimum(lo, supports.bounds[0]), np.maximum(hi, supports.bounds[1])
    floor = float(model.bounds[0][2]) - 1e-3
    isl = [i for i in find_islands_in(parts, lo, hi, cell_mm=cell_mm, min_area_mm2=min_area_mm2) if i.z >= floor]
    return sorted(isl, key=lambda i: i.z)
