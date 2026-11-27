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
    infill: str | None = None       # None | "gyroid" (açık hücre, akar) | "honeycomb" (kapalı dikey hücreler)
    infill_spacing: float = 6.0     # hücre boyu (mm)
    infill_thickness: float = 0.8   # duvar/çubuk kalınlığı (mm)
    honeycomb_windows: bool = True  # bal peteği duvarlarında 45° elmas pencereler (hücreler birbirine açılır)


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
    if s.infill:
        cavity &= ~infill_mask(cavity.shape, origin, vox, s)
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


def infill_mask(shape, origin, vox: float, s: HollowSettings) -> np.ndarray:
    """Dolgu katısı (True) — boşluktan çıkarılır.

    gyroid: |sin x cos y + sin y cos z + sin z cos x| < t — kendini taşır, hücreler birbirine açık (drenaj).
    honeycomb: dikey altıgen prizma duvarları (üçgen kafes Voronoi kenarları) — hücreler kapalıdır.
    """
    nz, ny, nx = shape
    x = origin[0] + (np.arange(nx) + 0.5) * vox
    y = origin[1] + (np.arange(ny) + 0.5) * vox
    z = origin[2] + (np.arange(nz) + 0.5) * vox
    L = s.infill_spacing
    if s.infill == "gyroid":
        k = 2 * np.pi / L
        X, Y, Z = np.meshgrid(x * k, y * k, z * k, indexing="xy")  # (ny, nx, nz)
        f = np.sin(X) * np.cos(Y) + np.sin(Y) * np.cos(Z) + np.sin(Z) * np.cos(X)
        # |∇f| ≈ k·√1.5 ortalama → kalınlık eşiği
        t = s.infill_thickness / 2 * k * 1.2
        return np.transpose(np.abs(f) < t, (2, 0, 1))
    if s.infill == "honeycomb":
        X, Y = np.meshgrid(x, y, indexing="xy")
        a = L  # merkezler arası
        h = a * np.sqrt(3) / 2
        best = np.full(X.shape, np.inf)
        second = np.full(X.shape, np.inf)
        for oy, ox in ((0.0, 0.0), (h, a / 2)):
            jy = np.round((Y - oy) / (2 * h))
            ix = np.round((X - ox) / a)
            for dj in (-1, 0, 1):
                for di in (-1, 0, 1):
                    cx = (ix + di) * a + ox
                    cy = (jy + dj) * 2 * h + oy
                    d = np.hypot(X - cx, Y - cy)
                    second = np.where(d < best, best, np.minimum(second, d))
                    best = np.minimum(best, d)
        wall2d = (second - best) < s.infill_thickness
        wall = np.broadcast_to(wall2d, (nz, ny, nx)).copy()
        if s.honeycomb_windows:
            # duvar orta noktaları = komşu merkezlerin orta noktaları (üçgen kafesin yarım vektörleri)
            dmid = np.full(X.shape, np.inf)
            for oy, ox in ((0.0, 0.0), (h, a / 2)):
                jy = np.round((Y - oy) / (2 * h))
                ix = np.round((X - ox) / a)
                for dj in (-1, 0, 1):
                    for di in (-1, 0, 1):
                        cx = (ix + di) * a + ox
                        cy = (jy + dj) * 2 * h + oy
                        for vx, vy in ((a / 2, 0.0), (a / 4, h / 2), (-a / 4, h / 2)):
                            dmid = np.minimum(dmid, np.hypot(X - cx - vx, Y - cy - vy))
            W = a * 0.55          # pencere köşegeni
            P = a * 1.2           # pencereler arası dikey adım
            dz = np.abs(((z - z.min()) % P) - P / 2)  # (nz,)
            window = (dz[:, None, None] + dmid[None, :, :]) < W / 2
            wall &= ~window
        return wall
    raise ValueError(f"bilinmeyen dolgu: {s.infill}")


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
