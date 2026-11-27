"""Mesh sağlık raporu (Tango 'Quality Check' karşılığı)."""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import trimesh
from trimesh import grouping


@dataclass
class Health:
    vertices: int
    faces: int
    bodies: int
    watertight: bool
    winding_consistent: bool
    inverted: bool              # hacim negatif → normaller içe bakıyor
    boundary_edges: int         # açık kenar (delik) sayısı
    holes: int                  # açık kenar döngüleri
    non_manifold_edges: int     # 2'den fazla üçgenin paylaştığı kenarlar
    degenerate_faces: int
    duplicate_faces: int
    volume: float               # mm³ (kapalı değilse yaklaşık)
    area: float

    @property
    def ok(self) -> bool:
        return (self.watertight and self.winding_consistent and not self.inverted and self.non_manifold_edges == 0
                and self.degenerate_faces == 0 and self.duplicate_faces == 0)

    def problems(self) -> list[str]:
        out = []
        if self.holes:
            out.append(f"{self.holes} delik ({self.boundary_edges} açık kenar)")
        if self.non_manifold_edges:
            out.append(f"{self.non_manifold_edges} manifold olmayan kenar")
        if not self.winding_consistent:
            out.append("tutarsız yüz yönleri")
        if self.inverted:
            out.append("ters normaller (içe bakıyor)")
        if self.degenerate_faces:
            out.append(f"{self.degenerate_faces} dejenere üçgen")
        if self.duplicate_faces:
            out.append(f"{self.duplicate_faces} tekrarlı üçgen")
        return out

    def as_dict(self) -> dict:
        return asdict(self) | {"ok": self.ok, "problems": self.problems()}


def edge_keys(edges_sorted: np.ndarray, n_vertices: int) -> np.ndarray:
    """Sıralı kenarları tek int64 anahtara paketler (np.unique(axis=0)'dan ~10× hızlı)."""
    e = edges_sorted.astype(np.int64)
    return e[:, 0] * np.int64(n_vertices) + e[:, 1]


def _edge_stats(mesh: trimesh.Trimesh) -> tuple[int, int, int]:
    edges = mesh.edges_sorted
    if len(edges) == 0:
        return 0, 0, 0
    keys = edge_keys(edges, len(mesh.vertices))
    uniq, inv, counts = np.unique(keys, return_inverse=True, return_counts=True)
    boundary = int((counts == 1).sum())
    nonmanifold = int((counts > 2).sum())
    holes = 0
    if boundary:
        b_edges = edges[counts[inv] == 1]
        holes = len(trimesh.graph.connected_components(b_edges, min_len=1))
    return boundary, nonmanifold, holes


def nonmanifold_faces(mesh: trimesh.Trimesh) -> np.ndarray:
    """Manifold olmayan kenarlara (>2 üçgen) değen üçgen indeksleri."""
    edges = mesh.edges_sorted
    keys = edge_keys(edges, len(mesh.vertices))
    _, inv, counts = np.unique(keys, return_inverse=True, return_counts=True)
    bad = counts[inv] > 2
    return np.unique(mesh.edges_face[bad])


def check(mesh: trimesh.Trimesh) -> Health:
    m = mesh
    degenerate = int((~m.nondegenerate_faces(height=1e-9)).sum()) if len(m.faces) else 0
    dup = 0
    if len(m.faces):
        f = np.sort(m.faces, axis=1).astype(np.int64)
        nv = np.int64(max(len(m.vertices), 1))
        if nv < 2 ** 21:
            k = (f[:, 0] * nv + f[:, 1]) * nv + f[:, 2]
            dup = int(len(k) - len(np.unique(k)))
        else:
            dup = int(len(f) - len(np.unique(f, axis=0)))
    boundary, nonmanifold, holes = _edge_stats(m)
    try:
        bodies = int(m.body_count)
    except Exception:
        bodies = 1
    vol = float(m.volume) if len(m.faces) else 0.0
    return Health(
        vertices=len(m.vertices), faces=len(m.faces), bodies=bodies,
        watertight=bool(m.is_watertight), winding_consistent=bool(m.is_winding_consistent),
        inverted=bool(m.is_watertight and vol < 0), boundary_edges=boundary, holes=holes,
        non_manifold_edges=nonmanifold, degenerate_faces=degenerate, duplicate_faces=dup,
        volume=abs(vol), area=float(m.area),
    )


# ---------------------------------------------------------------- overhang ve adalar

def overhang_severity(mesh: trimesh.Trimesh, critical_angle: float = 45.0) -> np.ndarray:
    """Üçgen başına overhang şiddeti 0..1 (0: destek gerekmez, 1: tam yatay aşağı bakan).

    Kritik açı Tango ile aynı anlamda: yataydan ölçülen eğim bu açının altında kalan aşağı bakan
    yüzeyler desteklenmelidir → n·(−z) > cos(kritik açı).
    """
    down = -mesh.face_normals[:, 2]
    c = np.cos(np.radians(critical_angle))
    return np.clip((down - c) / (1.0 - c), 0.0, 1.0)


def overhang_mask(mesh: trimesh.Trimesh, critical_angle: float = 45.0, ignore_below: float = 0.05) -> np.ndarray:
    """Destek isteyen üçgenler. Plakaya (z≈0) oturan alt yüzler hariç; havadaki model tamamen sayılır."""
    sev = overhang_severity(mesh, critical_angle) > 0
    zmax = mesh.triangles[:, :, 2].max(axis=1)
    return sev & (zmax > ignore_below)


@dataclass
class Island:
    layer: int
    z: float
    x: float
    y: float
    area_mm2: float


def find_islands(mesh: trimesh.Trimesh, layer_height: float = 0.05, cell_mm: float = 0.1,
                 min_area_mm2: float = 0.01) -> list[Island]:
    """Katman bazlı ada tespiti: bir katmandaki bağlı bölge, alttaki katmanla hiç örtüşmüyorsa adadır.

    Hız için kaba ızgarada (cell_mm) rasterize edilir. İlk katman (plakaya oturan) ada sayılmaz.
    """
    import cv2

    from .slicing.slicer import rasterize, slice_mesh

    lo, hi = mesh.bounds
    m = mesh.copy()
    m.apply_translation((-lo[0] + cell_mm, -lo[1] + cell_mm, 0))
    w = int(np.ceil((hi[0] - lo[0]) / cell_mm)) + 3
    h = int(np.ceil((hi[1] - lo[1]) / cell_mm)) + 3
    sr = slice_mesh(m, layer_height, top=hi[2])
    prev = None
    out: list[Island] = []
    buf = np.zeros((h, w), np.uint8)
    for i in range(sr.n_layers):
        cur = rasterize(sr.layer_segments(i), (w, h), (cell_mm, cell_mm), out=buf).copy()
        if prev is not None and cur.any():
            n, labels, stats, cents = cv2.connectedComponentsWithStats((cur > 0).astype(np.uint8), connectivity=8)
            touching = np.unique(labels[(prev > 0) & (cur > 0)])
            for lab in range(1, n):
                if lab in touching:
                    continue
                area = stats[lab, cv2.CC_STAT_AREA] * cell_mm * cell_mm
                if area < min_area_mm2:
                    continue
                cx, cy = cents[lab]
                out.append(Island(i, float(sr.z[i]),
                                  float(cx * cell_mm + lo[0] - cell_mm), float(cy * cell_mm + lo[1] - cell_mm), float(area)))
        prev = cur
    return out
