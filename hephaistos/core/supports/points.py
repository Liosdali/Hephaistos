"""Destek ankraj noktaları (Tango "anchor") üretimi.

Kaynaklar, öncelik sırasıyla:
  1. Yerel minimumlar: tüm komşularından alçak köşeler (damla ucu, çene, parmak ucu) her zaman desteklenir
  2. Adalar: katman bazlı, alttaki katmana bağlanmayan bölgeler (analysis.find_islands)
  3. Overhang yüzeyleri: kritik açıdan yatık aşağı bakan yüzeylerde alanla orantılı örnekleme,
     alttan yukarı sıralı açgözlü (Poisson-disk benzeri) seyreltme, ankraj mesafesi kadar aralık
Kritik açı 45°; ankraj mesafesi 2.0 mm (D.va projesindeki 3810 Tango temasına göre kalibre, DEVLOG 4.4).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh
from scipy.spatial import cKDTree

from ..analysis import find_islands, overhang_mask, overhang_severity

KIND_MINIMUM, KIND_ISLAND, KIND_OVERHANG = 0, 1, 2
KIND_NAMES = {KIND_MINIMUM: "minimum", KIND_ISLAND: "ada", KIND_OVERHANG: "overhang"}


@dataclass
class Anchors:
    points: np.ndarray   # (N,3) model yüzeyinde
    normals: np.ndarray  # (N,3) yüzey normali (dışa)
    kinds: np.ndarray    # (N,) KIND_*

    def __len__(self) -> int:
        return len(self.points)

    def count(self, kind: int) -> int:
        return int((self.kinds == kind).sum())


@dataclass
class AnchorSettings:
    critical_angle: float = 45.0
    spacing: float = 2.0          # ankraj mesafesi (mm) — kullanıcının başarılı Tango baskılarına kalibre (DEVLOG 4.4)
    min_spacing: float = 1.0      # öncelikli noktalar (minimum/ada) arası en az mesafe
    plate_clearance: float = 0.3  # bu yükseklikten alçak yüzeyler plakaya oturur, desteklenmez
    samples_per_mm2: float = 4.0
    islands: bool = True
    island_cell_mm: float = 0.1
    seed: int = 0


def local_minima(mesh: trimesh.Trimesh, clearance: float) -> np.ndarray:
    """Tüm komşularından alçak köşe indeksleri (plakaya oturanlar hariç)."""
    z = mesh.vertices[:, 2]
    edges = mesh.edges_unique
    not_min = np.zeros(len(z), bool)
    a, b = edges[:, 0], edges[:, 1]
    za, zb = z[a], z[b]
    # bir komşusu daha alçak (eşitlikte indeksi küçük) olan köşe minimum değildir
    not_min[a[(zb < za) | ((zb == za) & (b < a))]] = True
    not_min[b[(za < zb) | ((za == zb) & (a < b))]] = True
    cand = np.nonzero(~not_min & (z > clearance))[0]
    vn = mesh.vertex_normals[cand]
    return cand[vn[:, 2] < -0.3]  # yalnızca aşağı bakan bölgeler


def _project_up(mesh: trimesh.Trimesh, pts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Noktanın biraz altından yukarı ışın at; ilk çarptığı yüzey noktası ve normali."""
    origins = pts - np.array([0, 0, 0.5])
    dirs = np.tile([0.0, 0.0, 1.0], (len(origins), 1))
    locs, ray_idx, tri_idx = mesh.ray.intersects_location(origins, dirs, multiple_hits=False)
    P = np.full((len(origins), 3), np.nan)
    N = np.full((len(origins), 3), np.nan)
    P[ray_idx] = locs
    N[ray_idx] = mesh.face_normals[tri_idx]
    return P, N


def _greedy(points: np.ndarray, taken: list[np.ndarray], spacing: float) -> np.ndarray:
    """Sırayla gez; seçilmişlere `spacing`'den yakın olanları at. Seçilen indeksleri döner."""
    base = np.vstack(taken) if taken else np.empty((0, 3))
    tree = cKDTree(base) if len(base) else None
    chosen: list[int] = []
    acc = np.empty((0, 3))
    for i, p in enumerate(points):
        if tree is not None and tree.query_ball_point(p, spacing, return_length=True):
            continue
        if len(acc) and np.min(np.einsum("ij,ij->i", acc - p, acc - p)) < spacing * spacing:
            continue
        acc = np.vstack([acc, p])
        chosen.append(i)
    return np.asarray(chosen, int)


def generate_anchors(mesh: trimesh.Trimesh, s: AnchorSettings | None = None) -> Anchors:
    s = s or AnchorSettings()
    pts, nrms, kinds = [], [], []

    mins = local_minima(mesh, s.plate_clearance)
    if len(mins):
        P = mesh.vertices[mins]
        order = np.argsort(P[:, 2])
        keep = _greedy(P[order], [], s.min_spacing)
        sel = mins[order][keep]
        pts.append(mesh.vertices[sel])
        nrms.append(mesh.vertex_normals[sel])
        kinds.append(np.full(len(sel), KIND_MINIMUM))

    if s.islands:
        isl = find_islands(mesh, cell_mm=s.island_cell_mm)
        if isl:
            P, N = _project_up(mesh, np.array([[i.x, i.y, i.z] for i in isl]))
            ok = ~np.isnan(P[:, 0])
            P, N = P[ok], N[ok]
            if len(P):
                keep = _greedy(P, pts, s.min_spacing)
                pts.append(P[keep])
                nrms.append(N[keep])
                kinds.append(np.full(len(keep), KIND_ISLAND))

    mask = overhang_mask(mesh, s.critical_angle, s.plate_clearance)
    if mask.any():
        faces = np.nonzero(mask)[0]
        area = mesh.area_faces[faces]
        n = max(1, int(area.sum() * s.samples_per_mm2))
        rng = np.random.default_rng(s.seed)
        pick = rng.choice(faces, size=n, p=area / area.sum())
        tri = mesh.triangles[pick]
        r1, r2 = rng.random(n), rng.random(n)
        sq = np.sqrt(r1)
        P = (1 - sq)[:, None] * tri[:, 0] + (sq * (1 - r2))[:, None] * tri[:, 1] + (sq * r2)[:, None] * tri[:, 2]
        N = mesh.face_normals[pick]
        sev = overhang_severity(mesh, s.critical_angle)[pick]
        order = np.lexsort((-sev, np.round(P[:, 2], 1)))  # alçaktan yukarı, eşitte daha yatay önce
        P, N = P[order], N[order]
        keep = _greedy(P, pts, s.spacing)
        pts.append(P[keep])
        nrms.append(N[keep])
        kinds.append(np.full(len(keep), KIND_OVERHANG))

    if not pts:
        return Anchors(np.empty((0, 3)), np.empty((0, 3)), np.empty(0, int))
    return Anchors(np.vstack(pts), np.vstack(nrms), np.concatenate(kinds).astype(int))
