"""İçi boşaltma (Tango "Hollow").

1. Model, voksel çözünürlüğünde katman katman rasterize edilir (sıfır olmayan sarım → sağlam doluluk).
2. Öklid uzaklık dönüşümü: her iç vokselin yüzeye uzaklığı.
3. Boşluk = uzaklık > duvar kalınlığı. "Kendini destekleyen" seçeneğinde boşluğun her katmanı bir
   alttakinin 1 voksel aşındırılmışıyla kesiştirilir → tavanlar 45° eğimli, iç ada oluşmaz.
4. Boşluğun yüzeyi marching cubes ile çıkarılır, ters çevrilir (normaller boşluğa bakar) ve dış kabukla
   birleştirilir. Dilimleyicinin sıfır olmayan sarım kuralı iç kabuğu boşluk olarak doğru doldurur.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh
from scipy import ndimage

from .slicing.slicer import rasterize, slice_mesh


@dataclass
class HollowSettings:
    wall: float = 2.0               # duvar kalınlığı (mm)
    voxel: float | None = None      # None: en uzun kenar / max_voxels
    max_voxels: int = 260
    self_supporting: bool = False   # Tango "self-supported hollow"
    smooth_iterations: int = 5
    min_cavity_mm3: float = 1.0     # bundan küçük boşluk bölgeleri atlanır


@dataclass
class HollowResult:
    mesh: trimesh.Trimesh
    inner: trimesh.Trimesh | None
    cavity_volume: float
    voxel: float


def occupancy(mesh: trimesh.Trimesh, voxel: float, pad: int = 2) -> tuple[np.ndarray, np.ndarray]:
    """(nz, ny, nx) bool doluluk ızgarası ve ızgara orijini (vokselin köşesi)."""
    lo, hi = mesh.bounds
    origin = lo - pad * voxel
    m = mesh.copy()
    m.apply_translation(-origin)
    n = np.ceil((hi - lo) / voxel).astype(int) + 2 * pad
    nx, ny, nz = int(n[0]), int(n[1]), int(n[2])
    sr = slice_mesh(m, voxel, plane_offset=0.5, top=nz * voxel)
    grid = np.zeros((nz, ny, nx), bool)
    buf = np.zeros((ny, nx), np.uint8)
    for k in range(min(nz, sr.n_layers)):
        grid[k] = rasterize(sr.layer_segments(k), (nx, ny), (voxel, voxel), out=buf) > 0
    return grid, origin


def hollow(mesh: trimesh.Trimesh, s: HollowSettings | None = None) -> HollowResult:
    from skimage import measure

    s = s or HollowSettings()
    vox = s.voxel or float(np.max(mesh.extents)) / s.max_voxels
    vox = max(vox, 0.05)
    grid, origin = occupancy(mesh, vox)
    dist = ndimage.distance_transform_edt(grid) * vox
    cavity = dist > s.wall
    if s.self_supporting:
        cavity = self_supporting_cavity(cavity)
    lab, n = ndimage.label(cavity)
    if n:
        sizes = ndimage.sum(cavity, lab, range(1, n + 1)) * vox ** 3
        cavity &= np.isin(lab, np.nonzero(sizes >= s.min_cavity_mm3)[0] + 1)
    cav_vol = float(cavity.sum()) * vox ** 3
    if cav_vol <= 0:
        return HollowResult(mesh.copy(), None, 0.0, vox)
    field = np.pad(cavity.astype(np.float32), 1)
    field = ndimage.gaussian_filter(field, 0.6)
    verts, faces, _, _ = measure.marching_cubes(field, level=0.5, spacing=(vox, vox, vox))
    # (z,y,x) → (x,y,z); pad (1 voksel) ve voksel merkezi düzeltmesi
    verts = verts[:, ::-1] - vox + origin + vox / 2
    inner = trimesh.Trimesh(verts, faces, process=True)
    if s.smooth_iterations:
        trimesh.smoothing.filter_taubin(inner, iterations=s.smooth_iterations)
    if inner.volume > 0:  # boşluk katısı dışa bakıyor → içe çevir
        inner.invert()
    return HollowResult(trimesh.util.concatenate([mesh, inner]), inner, cav_vol, vox)


def self_supporting_cavity(cavity: np.ndarray) -> np.ndarray:
    """Boşluğu yalnızca daraltarak tavan sarkmalarını (overhang) kaldırır.

    Koşul (katman k-1 → k): erode(boşluk[k-1]) ⊆ boşluk[k] — alt katmandaki boşluğun iç kısmı yukarıda da
    boşluk olmalı; yoksa üstteki katı, alttaki katıya 1 vokselden uzak kalır (sarkma). Yukarıdan aşağı:
    boşluk[k-1] ∩ (dilate(boşluk[k]) ∪ kenar halkası(boşluk[k-1])). Düz tavanın altında boşluk duvarlardan
    içe doğru 45° ilerler; dikey duvarlı boşluklar korunur.
    """
    st = ndimage.generate_binary_structure(2, 1)
    out = cavity.copy()
    for k in range(out.shape[0] - 1, 0, -1):
        below = out[k - 1]
        if not below.any():
            continue
        ring = below & ~ndimage.binary_erosion(below, st)
        out[k - 1] = below & (ndimage.binary_dilation(out[k], st) | ring)
    return out


def wall_thickness_ok(outer: trimesh.Trimesh, inner: trimesh.Trimesh, wall: float, tol: float = 0.5) -> float:
    """İç kabuk köşelerinin dış yüzeye en küçük uzaklığı (doğrulama için)."""
    pts = inner.vertices[:: max(1, len(inner.vertices) // 2000)]
    _, d, _ = trimesh.proximity.closest_point(outer, pts)
    return float(d.min())
