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


def _edge_stats(mesh: trimesh.Trimesh) -> tuple[int, int, int]:
    edges = mesh.edges_sorted
    if len(edges) == 0:
        return 0, 0, 0
    _, counts = np.unique(edges, axis=0, return_counts=True)
    boundary = int((counts == 1).sum())
    nonmanifold = int((counts > 2).sum())
    holes = 0
    if boundary:
        b_edges = grouping.group_rows(edges, require_count=1)
        loops = trimesh.graph.connected_components(edges[b_edges], min_len=1)
        holes = len(loops)
    return boundary, nonmanifold, holes


def check(mesh: trimesh.Trimesh) -> Health:
    m = mesh
    degenerate = int((~m.nondegenerate_faces(height=1e-9)).sum()) if len(m.faces) else 0
    dup = 0
    if len(m.faces):
        _, inv = np.unique(np.sort(m.faces, axis=1), axis=0, return_inverse=True)
        dup = int(len(m.faces) - len(np.unique(inv)))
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
