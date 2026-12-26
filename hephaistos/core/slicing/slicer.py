"""Mesh → katman kesitleri → piksel bitmap.

Kesit: her üçgen, kapsadığı katman düzlemleriyle kesilir (numba). Kesit doğru parçaları üçgen normaline
göre yönlendirilir (iç bölge solda), böylece doldurma "sıfır olmayan sarım" kuralıyla yapılabilir:
üst üste binen parçalar/destekler birleşir, delikler (iç kabuklar) boş kalır.

Piksel eşlemesi (referans .goo dosyalarıyla doğrulandı, DEVLOG 0.4):
    sütun = x / piksel_x,  satır = y / piksel_y   (aynasız; Y aynasını yazıcı uygular)
Piksel merkezi örneklenir: (sütun + 0.5, satır + 0.5).
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass

import numpy as np
import trimesh
from numba import njit


@njit(cache=True, nogil=True)
def _count(tri, z0, lh, nlayers):
    total = 0
    for f in range(tri.shape[0]):
        zmin = min(tri[f, 0, 2], tri[f, 1, 2], tri[f, 2, 2])
        zmax = max(tri[f, 0, 2], tri[f, 1, 2], tri[f, 2, 2])
        i0 = max(0, int(math.ceil((zmin - z0) / lh)) - 1)   # ±1: yuvarlama payı, kesmeyen düzlem _slice'ta elenir
        i1 = min(nlayers - 1, int(math.floor((zmax - z0) / lh)) + 1)
        if i1 >= i0:
            total += i1 - i0 + 1
    return total


@njit(cache=True, nogil=True)
def _slice(tri, normals, z0, lh, nlayers, out_layer, out_seg):
    k = 0
    for f in range(tri.shape[0]):
        zmin = min(tri[f, 0, 2], tri[f, 1, 2], tri[f, 2, 2])
        zmax = max(tri[f, 0, 2], tri[f, 1, 2], tri[f, 2, 2])
        i0 = max(0, int(math.ceil((zmin - z0) / lh)) - 1)   # _count ile aynı aralık
        i1 = min(nlayers - 1, int(math.floor((zmax - z0) / lh)) + 1)
        # kesit yönü: z × n = (-ny, nx)
        dx = -normals[f, 1]
        dy = normals[f, 0]
        for i in range(i0, i1 + 1):
            z = z0 + i * lh
            npts = 0
            px0 = 0.0
            py0 = 0.0
            px1 = 0.0
            py1 = 0.0
            for e in range(3):
                a = tri[f, e]
                b = tri[f, (e + 1) % 3]
                if (a[2] < z) != (b[2] < z):
                    # Paylaşılan kenar iki üçgende ters sırayla gelir; kesişimi uç sırasından bağımsız
                    # hesapla ki komşu parçaların uçları bit düzeyinde aynı olsun (kontur boşluğu olmasın).
                    if (a[2] > b[2]) or (a[2] == b[2] and (a[0] > b[0] or (a[0] == b[0] and a[1] > b[1]))):
                        a, b = b, a
                    t = (z - a[2]) / (b[2] - a[2])
                    x = a[0] + t * (b[0] - a[0])
                    y = a[1] + t * (b[1] - a[1])
                    if npts == 0:
                        px0 = x
                        py0 = y
                    else:
                        px1 = x
                        py1 = y
                    npts += 1
            if npts != 2:
                continue
            if (px1 - px0) * dx + (py1 - py0) * dy < 0:
                px0, px1 = px1, px0
                py0, py1 = py1, py0
            out_layer[k] = i
            out_seg[k, 0] = px0
            out_seg[k, 1] = py0
            out_seg[k, 2] = px1
            out_seg[k, 3] = py1
            k += 1
    return k


@njit(cache=True, nogil=True)
def _crossings(seg, sx, sy, height):
    """Parçaların piksel satır merkezlerini kestiği noktalar: (satır, x_piksel, yön)."""
    n = 0
    for s in range(seg.shape[0]):
        y0 = seg[s, 1] * sy
        y1 = seg[s, 3] * sy
        lo = min(y0, y1)
        hi = max(y0, y1)
        r0 = max(0, int(math.ceil(lo - 0.5)))
        r1 = min(height - 1, int(math.ceil(hi - 0.5)) - 1)
        if r1 >= r0:
            n += r1 - r0 + 1
    rows = np.empty(n, np.int32)
    xs = np.empty(n, np.float64)
    dirs = np.empty(n, np.int8)
    k = 0
    for s in range(seg.shape[0]):
        x0 = seg[s, 0] * sx
        y0 = seg[s, 1] * sy
        x1 = seg[s, 2] * sx
        y1 = seg[s, 3] * sy
        if y0 == y1:
            continue
        lo = min(y0, y1)
        hi = max(y0, y1)
        r0 = max(0, int(math.ceil(lo - 0.5)))
        r1 = min(height - 1, int(math.ceil(hi - 0.5)) - 1)
        d = 1 if y1 > y0 else -1
        for r in range(r0, r1 + 1):
            yc = r + 0.5
            t = (yc - y0) / (y1 - y0)
            rows[k] = r
            xs[k] = x0 + t * (x1 - x0)
            dirs[k] = d
            k += 1
    return rows[:k], xs[:k], dirs[:k]


@njit(cache=True, nogil=True)
def _fill(rows, xs, dirs, order, out):
    width = out.shape[1]
    n = order.shape[0]
    i = 0
    while i < n:
        r = rows[order[i]]
        wind = 0
        start = 0.0
        while i < n and rows[order[i]] == r:
            j = order[i]
            prev = wind
            wind += dirs[j]
            if prev == 0 and wind != 0:
                start = xs[j]
            elif prev != 0 and wind == 0:
                c0 = max(0, int(math.ceil(start - 0.5)))
                c1 = min(width, int(math.ceil(xs[j] - 0.5)))
                for c in range(c0, c1):
                    out[r, c] = 255
            i += 1


@dataclass
class SliceResult:
    layer_height: float
    z: np.ndarray            # her katmanın kesit yüksekliği (mm)
    layer_index: np.ndarray  # her parçanın katmanı (sıralı)
    segments: np.ndarray     # (M, 4) x0 y0 x1 y1 mm
    starts: np.ndarray       # katman başına segments başlangıç indisi (n+1)

    @property
    def n_layers(self) -> int:
        return len(self.z)

    def layer_segments(self, i: int) -> np.ndarray:
        return self.segments[self.starts[i]:self.starts[i + 1]]


def slice_mesh(mesh: trimesh.Trimesh, layer_height: float, plane_offset: float = 0.5,
               top: float | None = None, threads: int | None = None) -> SliceResult:
    """Mesh'i katmanlara böler. Katman i, z = (i + plane_offset) × layer_height düzleminde kesilir.

    Katman sayısı: kesit düzlemi modelin tepesinin altında kalan katmanlar (Tango ile aynı;
    Meka-D.va_3.goo: tepe 38.456 mm → 769 katman). plane_offset=0.5 Tango ile IoU ≥ 0.9996 verir.
    """
    top = float(mesh.bounds[1][2]) if top is None else top
    return slice_triangles(mesh.triangles, mesh.face_normals, layer_height, top, plane_offset, threads)


def n_layers_for(top: float, layer_height: float, plane_offset: float = 0.5) -> int:
    return max(0, int(math.ceil(top / layer_height - plane_offset - 1e-9)))


def slice_triangles(triangles: np.ndarray, normals: np.ndarray, layer_height: float, top: float,
                    plane_offset: float = 0.5, threads: int | None = None) -> SliceResult:
    """slice_mesh'in üçgen dizisi sürümü (mesh nesnesi kurmadan; alt küme/öteleme için)."""
    n = n_layers_for(top, layer_height, plane_offset)
    z0 = plane_offset * layer_height
    tri = np.ascontiguousarray(triangles, dtype=np.float64).reshape(-1, 3, 3)
    normals = np.ascontiguousarray(normals, dtype=np.float64).reshape(-1, 3)
    layer, seg = _slice_parallel(tri, normals, z0, layer_height, n, threads)
    starts = np.zeros(n + 1, np.int64)
    if len(layer):
        np.cumsum(np.bincount(layer, minlength=n), out=starts[1:])
        layer, seg = _bucket(layer, seg, starts)
    return SliceResult(layer_height, z0 + np.arange(n) * layer_height, layer, seg, starts)


def _slice_parallel(tri, normals, z0, lh, n, threads):
    """Üçgenleri parçalara bölüp `_slice`'ı (nogil) iş parçacıklarında çalıştırır; sonuç parça sırasıyla
    birleştirilir, yani tek iş parçacıklı sürümle aynı parça sırası (yüz sırası) korunur."""
    from concurrent.futures import ThreadPoolExecutor
    nf = len(tri)
    parts = max(1, min(threads or (os.cpu_count() or 4), nf // 20000 or 1))
    bounds = np.linspace(0, nf, parts + 1).astype(np.int64)

    def run(c):
        t, nr = tri[bounds[c]:bounds[c + 1]], normals[bounds[c]:bounds[c + 1]]
        total = _count(t, z0, lh, n)
        lay = np.empty(total, np.int32)
        sg = np.empty((total, 4), np.float64)
        k = _slice(t, nr, z0, lh, n, lay, sg)
        return lay[:k], sg[:k]

    if parts == 1:
        return run(0)
    with ThreadPoolExecutor(parts) as ex:
        res = list(ex.map(run, range(parts)))
    return np.concatenate([r[0] for r in res]), np.concatenate([r[1] for r in res])


@njit(cache=True, nogil=True)
def _bucket(layer, seg, starts):
    """Kararlı sayma sıralaması (katmana göre) — argsort'tan ~3× hızlı, aynı sıra."""
    pos = starts[:-1].copy()
    out_l = np.empty_like(layer)
    out_s = np.empty_like(seg)
    for j in range(layer.shape[0]):
        L = layer[j]
        p = pos[L]
        out_l[p] = L
        out_s[p, 0] = seg[j, 0]
        out_s[p, 1] = seg[j, 1]
        out_s[p, 2] = seg[j, 2]
        out_s[p, 3] = seg[j, 3]
        pos[L] = p + 1
    return out_l, out_s


def rasterize(segments: np.ndarray, resolution: tuple[int, int], pixel_mm: tuple[float, float],
              out: np.ndarray | None = None) -> np.ndarray:
    """Yönlü kesit parçalarını (mm) (yükseklik, genişlik) uint8 bitmap'e doldurur."""
    width, height = resolution
    if out is None:
        out = np.zeros((height, width), np.uint8)
    else:
        out[:] = 0
    if len(segments) == 0:
        return out
    rows, xs, dirs = _crossings(np.ascontiguousarray(segments), 1.0 / pixel_mm[0], 1.0 / pixel_mm[1], height)
    if len(rows) == 0:
        return out
    order = np.lexsort((xs, rows)).astype(np.int64)
    _fill(rows, xs, dirs, order, out)
    return out


def rasterize_supersampled(segments: np.ndarray, resolution: tuple[int, int], pixel_mm: tuple[float, float],
                           level: int = 2) -> np.ndarray:
    """Kenar yumuşatma: level×level alt örnekleme, ortalama → 0..255 gri."""
    if level <= 1:
        return rasterize(segments, resolution, pixel_mm)
    w, h = resolution
    big = rasterize(segments, (w * level, h * level), (pixel_mm[0] / level, pixel_mm[1] / level))
    return big.reshape(h, level, w, level).mean(axis=(1, 3)).round().astype(np.uint8)
