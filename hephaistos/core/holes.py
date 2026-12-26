"""Delikler (Tango "Hole"/"Perforate") ve reçine tuzağı / vantuz (suction cup) tespiti.

Delikler manifold3d boolean çıkarma ile açılır: yuvarlak (silindir) ve yarık (iki silindirin dışbükey
zarfı). Otomatik drenaj: boşaltılmış modelin iç kabuğunun en alçak bölgeleri altından plaka yönüne.

Tespit (voksel): modelin DIŞINDAKİ boş vokseller 3B bağlı bileşenlere ayrılır; ızgara sınırlarına
değme durumuna göre:
  - hiçbir sınıra değmeyen     → kapalı boşluk: reçine tuzağı (baskıda vantuz da yapar)
  - yalnız üst (+Z) sınıra açık → vantuz: alt tarafı kapalı, açıklığı FEP'e bakan cep
(Plaka z=0'da; model +Z yönünde büyür, FEP her an en üst katmandadır.)
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh
from scipy import ndimage

from .hollow import occupancy


def _to_manifold(mesh: trimesh.Trimesh):
    import manifold3d as mf
    return mf.Manifold(mf.Mesh(np.asarray(mesh.vertices, np.float32), np.asarray(mesh.faces, np.uint32)))


def _from_manifold(m) -> trimesh.Trimesh:
    out = m.to_mesh()
    return trimesh.Trimesh(np.asarray(out.vert_properties)[:, :3], np.asarray(out.tri_verts), process=True)


def _tool(point, direction, diameter: float, depth: float, kind: str = "round", length: float = 0.0,
          segments: int = 32):
    """Delik takımı: `point` yüzeyde, `direction` deliğin içe doğru ekseni."""
    import manifold3d as mf
    d = np.asarray(direction, float)
    d = d / np.linalg.norm(d)
    r = diameter / 2
    cyl = mf.Manifold.cylinder(depth + 2.0, r, r, segments).translate((0, 0, -1.0))
    if kind == "slot" and length > diameter:
        cyl = mf.Manifold.batch_hull([cyl.translate((-(length - diameter) / 2, 0, 0)),
                                      cyl.translate(((length - diameter) / 2, 0, 0))])
    T = trimesh.geometry.align_vectors([0, 0, 1.0], d)
    T[:3, 3] = np.asarray(point, float)
    return cyl.transform(T[:3, :4])


def drill(mesh: trimesh.Trimesh, point, direction, diameter: float = 2.0, depth: float = 5.0,
          kind: str = "round", length: float = 0.0) -> trimesh.Trimesh:
    """Tek delik açar (boolean çıkarma)."""
    return drill_many(mesh, [dict(point=point, direction=direction, diameter=diameter, depth=depth, kind=kind,
                                  length=length)])


def drill_many(mesh: trimesh.Trimesh, holes: list[dict]) -> trimesh.Trimesh:
    """Delikleri açar. Açık mesh önce onarılır; kapalı hale gelmiyorsa ValueError (boş model dönmez)."""
    import manifold3d as mf
    from .modeling import _manifold_or_repair
    if not holes:
        return mesh.copy()
    tools = mf.Manifold.batch_boolean([_tool(**h) for h in holes], mf.OpType.Add)
    out = _from_manifold(_manifold_or_repair(mesh) - tools)
    if not len(out.faces):
        raise ValueError("Delik açılamadı: model kapalı bir hacim değil")
    return out


def auto_drain_holes(outer: trimesh.Trimesh, inner: trimesh.Trimesh, diameter: float = 2.0,
                     count: int = 2, min_separation: float = 8.0) -> list[dict]:
    """İç kabuğun en alçak noktalarının altından, dış yüzeye dikey drenaj delikleri önerir."""
    v = inner.vertices
    chosen: list[np.ndarray] = []
    for i in np.argsort(v[:, 2]):
        p = v[i]
        if all(np.linalg.norm(p[:2] - c[:2]) >= min_separation for c in chosen):
            chosen.append(p)
        if len(chosen) == count:
            break
    holes = []
    for p in chosen:
        locs, _, _ = outer.ray.intersects_location([p - [0, 0, 1e-3]], [[0, 0, -1.0]], multiple_hits=False)
        if not len(locs):
            continue
        surf = locs[0]
        holes.append(dict(point=surf, direction=(0, 0, 1.0), diameter=diameter, depth=float(p[2] - surf[2]) + 0.5))
    return holes


def drain_every_cavity(outer: trimesh.Trimesh, inner: trimesh.Trimesh, diameter: float = 2.0,
                       min_volume: float = 5.0) -> list[dict]:
    """Dolgulu boşaltmada her ayrı boşluk ağına (gyroid'in iki labirenti, bal peteğinin her hücresi) en
    alçak noktasından plakaya dikey bir drenaj deliği önerir."""
    holes = []
    for cav in inner.split(only_watertight=False, repair=False):
        if abs(cav.volume) < min_volume:
            continue
        p = cav.vertices[np.argmin(cav.vertices[:, 2])]
        locs, _, _ = outer.ray.intersects_location([p - [0, 0, 1e-3]], [[0, 0, -1.0]], multiple_hits=True)
        if not len(locs):
            continue
        below = locs[locs[:, 2] < p[2]]
        if not len(below):
            continue
        surf = below[np.argmin(below[:, 2])]  # en alttaki dış yüzey (aradaki duvarları da deler)
        holes.append(dict(point=surf, direction=(0, 0, 1.0), diameter=diameter, depth=float(p[2] - surf[2]) + 0.5))
    return holes


@dataclass
class TrapRegion:
    kind: str            # "tuzak" (kapalı) | "vantuz" (FEP'e açık cep)
    volume: float        # mm³
    lowest: np.ndarray   # bölgenin en alçak noktası (delik için öneri)
    bbox: np.ndarray


def find_traps(mesh: trimesh.Trimesh, voxel: float = 0.3, min_volume: float = 1.0) -> list[TrapRegion]:
    """Katman bazlı: her katmanda model tarafından çevrelenmiş 2B delikler → 3B bileşenler.

    Altı tamamen katı olan bileşen baskı sırasında FEP'e açık bir cep oluşturur (vantuz); üstü de
    tamamen katıysa kapalı reçine tuzağıdır. Altı açık (plakaya/dışa akan) bileşenler zararsızdır.
    """
    grid, origin = occupancy(mesh, voxel, pad=2)
    holes2d = np.zeros_like(grid)
    for k in range(grid.shape[0]):
        if grid[k].any():
            holes2d[k] = ndimage.binary_fill_holes(grid[k]) & ~grid[k]
    lab, n = ndimage.label(holes2d)
    out = []
    for i, sl in enumerate(ndimage.find_objects(lab), start=1):
        if sl is None:
            continue
        z0 = sl[0].start
        sub = lab[max(z0 - 1, 0):sl[0].stop + 1, sl[1], sl[2]]
        g = grid[max(z0 - 1, 0):sl[0].stop + 1, sl[1], sl[2]]
        reg = sub == i
        under = np.zeros_like(reg)
        under[:-1] = reg[1:]   # bir üstü bölge olan hücreler = bölgenin hemen altı (zemin)
        floor = under & ~reg
        over = np.zeros_like(reg)
        over[1:] = reg[:-1]    # bir altı bölge olan hücreler = bölgenin hemen üstü (tavan)
        ceil = over & ~reg
        if not g[floor].all():  # altı açık → akar, sorun değil
            continue
        vol = float(reg.sum()) * voxel ** 3
        if vol < min_volume:
            continue
        sealed = bool(g[ceil].all()) and ceil.any()
        zz, yy, xx = np.nonzero(reg)
        k = int(np.argmin(zz))
        zoff = max(z0 - 1, 0)
        lowest = origin + (np.array([xx[k] + sl[2].start, yy[k] + sl[1].start, zz[k] + zoff]) + 0.5) * voxel
        bbox = np.array([origin + np.array([sl[2].start, sl[1].start, sl[0].start]) * voxel,
                         origin + np.array([sl[2].stop, sl[1].stop, sl[0].stop]) * voxel])
        out.append(TrapRegion("tuzak" if sealed else "vantuz", vol, lowest, bbox))
    return sorted(out, key=lambda r: -r.volume)
