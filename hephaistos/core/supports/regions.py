"""Desteksiz bölgeler (fırça ile işaretlenir): otomatik destek bu bölgelere temas noktası koymaz.

`SceneObject.no_support`: (k, 4) dizi, nesnenin YEREL koordinatında küre merkezi (x, y, z) + yarıçap; modelle
birlikte taşınır, döner, ölçeklenir. Dizi yerinde değiştirilmez (geri al eski diziyi tutar).
shortcut: küre ince duvarın arka yüzünü de kapsar; yalnız ön yüz gerekirse yüzey komşuluğuyla sınırla.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import trimesh

from .base import SupportSettings


def _scale(matrix) -> float:
    return float(abs(np.linalg.det(np.asarray(matrix, float)[:3, :3])) ** (1 / 3))


def to_world(regions, matrix) -> np.ndarray:
    if regions is None or not len(regions):
        return np.empty((0, 4))
    r = np.asarray(regions, float)
    return np.c_[trimesh.transform_points(r[:, :3], matrix), r[:, 3] * _scale(matrix)]


def to_local(spheres, matrix) -> np.ndarray:
    return to_world(spheres, np.linalg.inv(matrix))


def exclude(s: SupportSettings, regions, matrix, world: trimesh.Trimesh) -> SupportSettings:
    """Ayarların, bölgeleri hariç tutan kopyası. `world`: auto_support'a verilecek mesh (`matrix` uygulanmış);
    auto_support modeli z_lift'e kaldırdığı için bölgeler de kaldırılır."""
    w = to_world(regions, matrix)
    if not len(w):
        return s
    w[:, 2] += s.z_lift - world.bounds[0][2]
    return replace(s, anchors=replace(s.anchors, exclude_spheres=[(c[:3], c[3]) for c in w]))


def count_inside(islands, s: SupportSettings) -> int:
    """Adaların kaçı `exclude` ile hariç tutulan bölgelerde (aynı kaldırılmış koordinatta)?"""
    n = 0
    for i in islands:
        p = np.array([i.px if np.isfinite(i.px) else i.x, i.py if np.isfinite(i.py) else i.y, i.z])
        n += any(np.linalg.norm(p - c) <= r + 0.1 for c, r in (s.anchors.exclude_spheres or []))
    return n


def patch(mesh: trimesh.Trimesh, spheres, lift: float = 0.04) -> trimesh.Trimesh | None:
    """Yüzeyin kürelerin içinde kalan kısmı (boyalı görünüm): büyük üçgenler gerektiği kadar bölünür, sonuç
    titreşmesin diye yüzeyden `lift` kadar dışarı alınır. Hiç yüzey yoksa None."""
    from scipy.spatial import cKDTree
    s = np.asarray(spheres, float).reshape(-1, 4)
    if not len(s):
        return None
    trees = [(r, cKDTree(s[s[:, 3] == r, :3])) for r in np.unique(s[:, 3])]
    edge = s[:, 3].min() / 16
    tri, nrm, done = np.asarray(mesh.triangles), np.asarray(mesh.face_normals), []
    for _ in range(16):
        c = tri.mean(axis=1)
        rad = np.linalg.norm(tri - c[:, None], axis=2).max(axis=1)
        d = np.min([t.query(c)[0] - r for r, t in trees], axis=0)     # < 0: merkez küre içinde
        full = (d <= -rad) | ((d <= 0) & (rad <= edge))
        done.append(tri[full] + nrm[full][:, None] * lift)
        rest = (d < rad) & ~full & (rad > edge)
        tri, nrm = tri[rest], np.repeat(nrm[rest], 4, axis=0)
        if not len(tri):
            break
        a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
        ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
        tri = np.stack([a, ab, ca, ab, b, bc, ca, bc, c, ab, bc, ca], axis=1).reshape(-1, 3, 3)
    out = np.concatenate(done)
    return trimesh.Trimesh(out.reshape(-1, 3), np.arange(len(out) * 3).reshape(-1, 3), process=False) if len(out) else None
