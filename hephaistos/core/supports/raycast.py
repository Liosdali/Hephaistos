"""Destek üretimi için hızlı ışın/parça kesişimi (numba, düzgün 3B ızgara + DDA geçişi).

trimesh'in saf Python ışın arka ucu her ışını modelin tamamı boyunca uzatıp rtree'den binlerce aday
üçgen çeker; 350 bin üçgenli bir parçada otomatik destek 5 dakikayı buluyordu ve arayüz donuyordu.
Burada:
  - üçgenler, sınır kutularının değdiği ızgara hücrelerine yazılır (CSR dizileri, numba ile kurulur);
  - her ışın hücreden hücreye ilerler (Amanatides–Woo DDA), hücredeki üçgenler Möller–Trumbore ile
    test edilir; bulunan çarpma mevcut hücrenin çıkışından önceyse durulur (erken çıkış);
  - çok sayıda ışın parçalara bölünüp iş parçacıklarında çalışır (çekirdek `nogil`). numba'nın kendi
    paralel katmanı kullanılmaz: başka bir iş parçacığı aynı anda paralel çekirdek çağırırsa
    "workqueue" katmanı süreci sonlandırabiliyor.
Bağımlılık eklemez (numpy + numba, dilimleyici zaten kullanıyor). Izgara mesh başına önbelleğe alınır.
"""
from __future__ import annotations

import math
import os

import numpy as np
import trimesh
from numba import njit

_EPS_UV = 1e-9
_EPS_T = 1e-9
_PAR_MIN = 4000        # bundan az ışında iş parçacığı açma yükü kazançtan büyük
MAX_CELLS = 4_000_000


@njit(cache=True, nogil=True)
def _cell_range(lo, h, dims, a, b, c, pad):
    i0 = np.empty(3, np.int64)
    i1 = np.empty(3, np.int64)
    for k in range(3):
        mn = min(a[k], b[k], c[k]) - pad
        mx = max(a[k], b[k], c[k]) + pad
        i0[k] = min(max(int(math.floor((mn - lo[k]) / h)), 0), dims[k] - 1)
        i1[k] = min(max(int(math.floor((mx - lo[k]) / h)), 0), dims[k] - 1)
    return i0, i1


@njit(cache=True, nogil=True)
def _build(tri, lo, h, dims):
    """Üçgen → hücre CSR dizileri (iki geçiş: say, doldur)."""
    nc = dims[0] * dims[1] * dims[2]
    counts = np.zeros(nc + 1, np.int64)
    pad = h * 1e-6
    for f in range(tri.shape[0]):
        i0, i1 = _cell_range(lo, h, dims, tri[f, 0], tri[f, 1], tri[f, 2], pad)
        for x in range(i0[0], i1[0] + 1):
            for y in range(i0[1], i1[1] + 1):
                for z in range(i0[2], i1[2] + 1):
                    counts[(x * dims[1] + y) * dims[2] + z + 1] += 1
    for i in range(nc):
        counts[i + 1] += counts[i]
    items = np.empty(counts[nc], np.int32)
    pos = counts[:-1].copy()
    for f in range(tri.shape[0]):
        i0, i1 = _cell_range(lo, h, dims, tri[f, 0], tri[f, 1], tri[f, 2], pad)
        for x in range(i0[0], i1[0] + 1):
            for y in range(i0[1], i1[1] + 1):
                for z in range(i0[2], i1[2] + 1):
                    c = (x * dims[1] + y) * dims[2] + z
                    items[pos[c]] = f
                    pos[c] += 1
    return counts, items


@njit(cache=True, nogil=True)
def _mt(v0, e1, e2, f, ox, oy, oz, dx, dy, dz):
    """Möller–Trumbore: ışın parametresi t (çarpmıyorsa inf)."""
    ax, ay, az = e1[f, 0], e1[f, 1], e1[f, 2]
    bx, by, bz = e2[f, 0], e2[f, 1], e2[f, 2]
    px = dy * bz - dz * by
    py = dz * bx - dx * bz
    pz = dx * by - dy * bx
    det = ax * px + ay * py + az * pz
    if abs(det) <= 1e-14:
        return np.inf
    inv = 1.0 / det
    tx, ty, tz = ox - v0[f, 0], oy - v0[f, 1], oz - v0[f, 2]
    u = (tx * px + ty * py + tz * pz) * inv
    if u < -_EPS_UV or u > 1.0 + _EPS_UV:
        return np.inf
    qx = ty * az - tz * ay
    qy = tz * ax - tx * az
    qz = tx * ay - ty * ax
    v = (dx * qx + dy * qy + dz * qz) * inv
    if v < -_EPS_UV or u + v > 1.0 + _EPS_UV:
        return np.inf
    t = (bx * qx + by * qy + bz * qz) * inv
    if t <= _EPS_T:
        return np.inf
    return t


@njit(cache=True, nogil=True)
def _cast(v0, e1, e2, counts, items, lo, hi, h, dims, O, D, tmax, out, out_f):
    """Işın başına ilk çarpma mesafesi (tmax içinde yoksa inf) ve çarpılan üçgen (yoksa -1)."""
    for r in range(O.shape[0]):
        ox, oy, oz = O[r, 0], O[r, 1], O[r, 2]
        dx, dy, dz = D[r, 0], D[r, 1], D[r, 2]
        # ızgara kutusuyla kesişim (slab)
        t0, t1 = 0.0, tmax[r]
        o3 = (ox, oy, oz)
        d3 = (dx, dy, dz)
        miss = False
        for k in range(3):
            if abs(d3[k]) < 1e-300:
                if o3[k] < lo[k] or o3[k] > hi[k]:
                    miss = True
            else:
                ta = (lo[k] - o3[k]) / d3[k]
                tb = (hi[k] - o3[k]) / d3[k]
                if ta > tb:
                    ta, tb = tb, ta
                t0 = max(t0, ta)
                t1 = min(t1, tb)
        best = np.inf
        bf = -1
        if miss or t0 > t1:
            out[r] = best
            out_f[r] = -1
            continue
        # başlangıç hücresi
        cell = np.empty(3, np.int64)
        step = np.empty(3, np.int64)
        tnext = np.empty(3, np.float64)
        tdel = np.empty(3, np.float64)
        for k in range(3):
            p = o3[k] + d3[k] * t0
            c = int(math.floor((p - lo[k]) / h))
            c = min(max(c, 0), dims[k] - 1)
            cell[k] = c
            if d3[k] > 0:
                step[k] = 1
                tnext[k] = (lo[k] + (c + 1) * h - o3[k]) / d3[k]
                tdel[k] = h / d3[k]
            elif d3[k] < 0:
                step[k] = -1
                tnext[k] = (lo[k] + c * h - o3[k]) / d3[k]
                tdel[k] = -h / d3[k]
            else:
                step[k] = 0
                tnext[k] = np.inf
                tdel[k] = np.inf
        while True:
            c = (cell[0] * dims[1] + cell[1]) * dims[2] + cell[2]
            for j in range(counts[c], counts[c + 1]):
                t = _mt(v0, e1, e2, items[j], ox, oy, oz, dx, dy, dz)
                if t < best:
                    best = t
                    bf = items[j]
            k = 0
            if tnext[1] < tnext[k]:
                k = 1
            if tnext[2] < tnext[k]:
                k = 2
            t_exit = tnext[k]
            if best <= t_exit or t_exit > t1:
                break
            cell[k] += step[k]
            if cell[k] < 0 or cell[k] >= dims[k]:
                break
            tnext[k] += tdel[k]
        if best <= tmax[r]:
            out[r] = best
            out_f[r] = bf
        else:
            out[r] = np.inf
            out_f[r] = -1
    return out


class Caster:
    def __init__(self, mesh: trimesh.Trimesh):
        tri = np.ascontiguousarray(mesh.triangles, dtype=np.float64)
        self.empty = len(tri) == 0
        if self.empty:
            return
        self.v0 = np.ascontiguousarray(tri[:, 0])
        self.e1 = np.ascontiguousarray(tri[:, 1] - tri[:, 0])
        self.e2 = np.ascontiguousarray(tri[:, 2] - tri[:, 0])
        flat = tri.reshape(-1, 3)
        ext = flat.max(axis=0) - flat.min(axis=0)
        pad = max(float(ext.max()) * 1e-6, 1e-6)
        self.lo = flat.min(axis=0) - pad
        self.hi = flat.max(axis=0) + pad
        size = self.hi - self.lo
        # hücre başına ~birkaç üçgen; ince/yassı modelde boyut 0'a düşmesin
        vol = float(np.prod(np.maximum(size, 1e-3)))
        h = (vol / max(len(tri), 1) * 0.5) ** (1 / 3)
        h = max(h, float(size.max()) / 512)
        while np.prod(np.ceil(size / h)) > MAX_CELLS:
            h *= 1.25
        self.h = h
        self.dims = np.maximum(1, np.ceil(size / h)).astype(np.int64)
        self.counts, self.items = _build(tri, self.lo, h, self.dims)

    def first_hit(self, origins, dirs, max_dist=np.inf, return_face: bool = False):
        """Işın başına ilk çarpma mesafesi; `max_dist` içinde çarpma yoksa inf.

        return_face: (mesafe, çarpılan üçgen indeksi; yoksa -1) döner."""
        o = np.ascontiguousarray(np.asarray(origins, float).reshape(-1, 3))
        d = np.asarray(dirs, float).reshape(-1, 3)
        n = len(o)
        out = np.full(n, np.inf)
        out_f = np.full(n, -1, np.int64)
        if n == 0 or self.empty:
            return (out, out_f) if return_face else out
        d = np.ascontiguousarray(d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-300))
        L = np.ascontiguousarray(np.broadcast_to(np.asarray(max_dist, float), (n,)), dtype=np.float64)
        args = (self.v0, self.e1, self.e2, self.counts, self.items, self.lo, self.hi, self.h, self.dims)
        workers = os.cpu_count() or 4
        if n < _PAR_MIN or workers == 1:
            _cast(*args, o, d, L, out, out_f)
            return (out, out_f) if return_face else out
        from concurrent.futures import ThreadPoolExecutor
        b = np.linspace(0, n, workers * 2 + 1).astype(np.int64)
        with ThreadPoolExecutor(workers) as ex:
            list(ex.map(lambda k: _cast(*args, o[b[k]:b[k + 1]], d[b[k]:b[k + 1]], L[b[k]:b[k + 1]],
                                        out[b[k]:b[k + 1]], out_f[b[k]:b[k + 1]]), range(len(b) - 1)))
        return (out, out_f) if return_face else out

    def closest_point(self, p, tri: np.ndarray) -> tuple[np.ndarray, int]:
        """Noktaya en yakın yüzey noktası ve üçgeni (tri: mesh.triangles). Noktanın hücresinden başlayıp
        bulunan en yakın mesafeyi kapsayana kadar komşu hücrelere genişler."""
        from trimesh.triangles import closest_point as tri_closest
        p = np.asarray(p, float).reshape(3)
        c = np.clip(np.floor((p - self.lo) / self.h).astype(np.int64), 0, self.dims - 1)
        k = 1
        while True:
            lo = np.maximum(c - k, 0)
            hi = np.minimum(c + k, self.dims - 1)
            xs, ys, zs = (np.arange(lo[i], hi[i] + 1) for i in range(3))
            cells = ((xs[:, None, None] * self.dims[1] + ys[None, :, None]) * self.dims[2] + zs[None, None, :]).ravel()
            cand = np.unique(np.concatenate([self.items[self.counts[q]:self.counts[q + 1]] for q in cells]
                                            + [np.empty(0, np.int32)]))
            covers_all = bool(np.all(lo == 0) and np.all(hi == self.dims - 1))
            if len(cand):
                q = tri_closest(tri[cand], np.tile(p, (len(cand), 1)))
                d = np.linalg.norm(q - p, axis=1)
                j = int(np.argmin(d))
                # k hücrelik komşuluk en az (k − 1)·h + (hücre içi pay) yarıçapını kapsar
                if d[j] <= (k - 1) * self.h + 1e-12 or covers_all:
                    return q[j], int(cand[j])
                k = max(k + 1, int(np.ceil(d[j] / self.h)) + 1)
            elif covers_all:
                raise ValueError("boş mesh")
            else:
                k *= 2

    def down_hit_z(self, pts) -> np.ndarray:
        """Noktadan düz aşağı inen ışının ilk çarptığı z (yoksa −inf)."""
        p = np.asarray(pts, float).reshape(-1, 3)
        t = self.first_hit(p, np.broadcast_to([0.0, 0.0, -1.0], p.shape))
        return np.where(np.isfinite(t), p[:, 2] - t, -np.inf)


def mesh_key(mesh: trimesh.Trimesh) -> tuple:
    """İçerik anahtarı: aynı veriyle yeniden üretilen mesh nesneleri (ör. SceneObject.world_mesh() her
    çağrıda yeni nesne döner) önbelleği paylaşır; veri değişince anahtar değişir."""
    return (mesh.vertices.shape, mesh.faces.shape, hash(mesh.vertices), hash(mesh.faces))


class _LRU:
    def __init__(self, size: int):
        self.size, self.d = size, {}

    def get(self, key, make):
        v = self.d.pop(key, None)
        if v is None:
            v = make()
            while len(self.d) >= self.size:
                self.d.pop(next(iter(self.d)))
        self.d[key] = v   # en yeni sona
        return v


_CACHE = _LRU(4)


def caster(mesh: trimesh.Trimesh) -> Caster:
    """Mesh içeriği başına önbellekli Caster."""
    return _CACHE.get(mesh_key(mesh), lambda: Caster(mesh))
