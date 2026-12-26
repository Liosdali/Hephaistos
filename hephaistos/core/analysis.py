"""Mesh sağlık raporu (Tango 'Quality Check' karşılığı)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
import trimesh
from numba import njit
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


def thin_faces(mesh: trimesh.Trimesh, min_mm: float = 0.4) -> tuple[np.ndarray, np.ndarray]:
    """İnce duvar analizi (PreForm min. detay / Netfabb duvar kalınlığı benzeri): her üçgenin merkezinden
    içe (−normal) ışın; karşı yüzeye mesafe = yerel kalınlık. Döner: (ince maske, kalınlık mm; ölçülemeyen inf).
    Hızlı numba ışın motoru (supports.raycast) kullanılır; ışın en çok 4×eşik uzağa bakar."""
    from .supports.raycast import caster
    n = len(mesh.faces)
    if n == 0:
        return np.zeros(0, bool), np.zeros(0)
    eps = 1e-3
    nrm = mesh.face_normals
    origins = mesh.triangles_center - nrm * eps
    d = caster(mesh).first_hit(origins, -nrm, max_dist=4.0 * min_mm) + eps
    return d < min_mm, d


def overhang_mask(mesh: trimesh.Trimesh, critical_angle: float = 45.0, ignore_below: float = 0.05) -> np.ndarray:
    """Destek isteyen üçgenler. Plakaya (z≈0) oturan alt yüzler hariç; havadaki model tamamen sayılır."""
    sev = overhang_severity(mesh, critical_angle) > 0
    zmax = mesh.triangles[:, :, 2].max(axis=1)
    return sev & (zmax > ignore_below)


@dataclass
class Island:
    layer: int
    z: float
    x: float          # ağırlık merkezi (halka gibi adalarda boşluğa düşebilir)
    y: float
    area_mm2: float
    px: float = float("nan")   # adanın üzerinde, merkeze en yakın piksel merkezi (ankraj için güvenli nokta)
    py: float = float("nan")


@njit(cache=True, nogil=True)
def _row_count(seg, a, b, oy, sy, height):
    n = 0
    for s in range(a, b):
        y0 = (seg[s, 1] - oy) * sy
        y1 = (seg[s, 3] - oy) * sy
        lo = min(y0, y1)
        hi = max(y0, y1)
        r0 = max(0, int(math.ceil(lo - 0.5)))
        r1 = min(height - 1, int(math.ceil(hi - 0.5)) - 1)
        if r1 >= r0:
            n += r1 - r0 + 1
    return n


@njit(cache=True, nogil=True)
def _emit(seg, a, b, ox, oy, sx, sy, height, width, rows, xs, dirs, key, k):
    for s in range(a, b):
        x0 = (seg[s, 0] - ox) * sx
        y0 = (seg[s, 1] - oy) * sy
        x1 = (seg[s, 2] - ox) * sx
        y1 = (seg[s, 3] - oy) * sy
        if y0 == y1:
            continue
        lo = min(y0, y1)
        hi = max(y0, y1)
        r0 = max(0, int(math.ceil(lo - 0.5)))
        r1 = min(height - 1, int(math.ceil(hi - 0.5)) - 1)
        d = 1 if y1 > y0 else -1
        for r in range(r0, r1 + 1):
            t = (r + 0.5 - y0) / (y1 - y0)
            x = x0 + t * (x1 - x0)
            rows[k] = r
            xs[k] = x
            dirs[k] = d
            # satır, sonra x (görüntü dışındaki x değerleri kırpılır: dolguyu etkilemez)
            key[k] = r * (width + 4.0) + min(max(x, -1.0), width + 2.0)
            k += 1
    return k


@njit(cache=True, nogil=True)
def _raster_into(segA, a0, a1, segB, b0, b1, ox, oy, sx, sy, out):
    """İki parça kümesinin (ör. model + destek) birleşik kesiti; slicer.rasterize ile aynı kural (piksel
    merkezi, sıfır olmayan sarım, kararlı sıralama). Çıktı 0/1, GIL'siz. Kümeler birleştirilmiş diziyle
    aynı sırada okunur (önce A, sonra B), yani sonuç tek dizideki ile bit düzeyinde aynıdır."""
    height, width = out.shape
    out[:] = 0
    n = _row_count(segA, a0, a1, oy, sy, height) + _row_count(segB, b0, b1, oy, sy, height)
    if n == 0:
        return False
    key = np.empty(n, np.float64)
    xs = np.empty(n, np.float64)
    rows = np.empty(n, np.int64)
    dirs = np.empty(n, np.int8)
    k = _emit(segA, a0, a1, ox, oy, sx, sy, height, width, rows, xs, dirs, key, 0)
    k = _emit(segB, b0, b1, ox, oy, sx, sy, height, width, rows, xs, dirs, key, k)
    order = np.argsort(key[:k], kind="mergesort")
    filled = False
    i = 0
    while i < k:
        r = rows[order[i]]
        wind = 0
        start = 0.0
        while i < k and rows[order[i]] == r:
            j = order[i]
            prev = wind
            wind += dirs[j]
            if prev == 0 and wind != 0:
                start = xs[j]
            elif prev != 0 and wind == 0:
                c0 = max(0, int(math.ceil(start - 0.5)))
                c1 = min(width, int(math.ceil(xs[j] - 0.5)))
                for c in range(c0, c1):
                    out[r, c] = 1
                    filled = True
            i += 1
    return filled


@njit(cache=True, nogil=True)
def _islands_layers(segA, stA, segB, stB, layers, anchored, ox, oy, sx, sy, width, height, cell2, min_area):
    """Verilen (artan) katmanlarda adalar: satır başına (katman, merkez sütun, merkez satır, piksel, temsil
    sütun, temsil satır).

    Ada = bu katmanda alttaki katmanla hiç örtüşmeyen 8-bağlı bölge. Taşkın yalnızca "yeni" piksellerden
    (bu katmanda dolu, alttakinde boş) başlar ve bölge alttaki katmana değdiği anda bırakılır; iş, katman
    alanıyla değil büyüyen kenar pikselleriyle orantılıdır. Ziyaret edilmiş bir piksele ulaşan taşkın da
    bırakılır: o piksel ancak bırakılmış (alta değen) bir taşkına aittir, çünkü tamamlanan taşkın
    bileşenin tamamını kapsar.

    anchored: B kümesi tabana inen desteklerin modele değen vekilleridir (uç konileri); B pikseli içeren
    bileşen desteklidir sayılır (koninin havadaki alt ucu sahte ada olmasın)."""
    cur = np.zeros((height, width), np.uint8)
    prev = np.zeros((height, width), np.uint8)
    curB = np.zeros((height, width), np.uint8)
    stamp = np.zeros((height, width), np.int32)
    qy = np.empty(height * width, np.int32)
    qx = np.empty(height * width, np.int32)
    res = np.empty((64, 6), np.float64)
    nres = 0
    flood = 0
    last = -10
    for li in range(layers.shape[0]):
        L = layers[li]
        if L <= 0:
            continue
        if last == L - 1:
            tmp = prev
            prev = cur
            cur = tmp
        else:
            _raster_into(segA, stA[L - 1], stA[L], segB, stB[L - 1], stB[L], ox, oy, sx, sy, prev)
        last = L
        if not _raster_into(segA, stA[L], stA[L + 1], segB, stB[L], stB[L + 1], ox, oy, sx, sy, cur):
            continue
        if anchored:
            _raster_into(segB, stB[L], stB[L + 1], segB, 0, 0, ox, oy, sx, sy, curB)
        base = flood
        for y in range(height):
            for x in range(width):
                if cur[y, x] == 0 or prev[y, x] != 0 or stamp[y, x] > base or curB[y, x] != 0:
                    continue
                flood += 1
                head = 0
                tail = 1
                qy[0] = y
                qx[0] = x
                stamp[y, x] = flood
                touches = False
                while head < tail and not touches:
                    cy = qy[head]
                    cx = qx[head]
                    head += 1
                    for dy in range(-1, 2):
                        ny = cy + dy
                        if ny < 0 or ny >= height:
                            continue
                        for dx in range(-1, 2):
                            nx = cx + dx
                            if nx < 0 or nx >= width or cur[ny, nx] == 0:
                                continue
                            if (prev[ny, nx] != 0 or curB[ny, nx] != 0
                                    or (stamp[ny, nx] > base and stamp[ny, nx] != flood)):
                                touches = True
                                break
                            if stamp[ny, nx] == flood:
                                continue
                            stamp[ny, nx] = flood
                            qy[tail] = ny
                            qx[tail] = nx
                            tail += 1
                        if touches:
                            break
                if touches or tail * cell2 < min_area:
                    continue
                sxm = 0.0
                sym = 0.0
                for q in range(tail):
                    sxm += qx[q]
                    sym += qy[q]
                mx = sxm / tail
                my = sym / tail
                best = 0
                bd = 1e300
                for q in range(tail):
                    d = (qx[q] - mx) ** 2 + (qy[q] - my) ** 2
                    if d < bd:
                        bd = d
                        best = q
                if nres == res.shape[0]:
                    bigger = np.empty((res.shape[0] * 2, 6), np.float64)
                    bigger[:nres] = res[:nres]
                    res = bigger
                res[nres, 0] = L
                res[nres, 1] = mx
                res[nres, 2] = my
                res[nres, 3] = tail
                res[nres, 4] = qx[best]
                res[nres, 5] = qy[best]
                nres += 1
    return res[:nres]


def island_slices(mesh: trimesh.Trimesh, layer_height: float = 0.05, only_layers=None):
    """Ada tespiti için dünya koordinatında dilim (find_islands_in'e verilir; değişmeyen model bir kez
    dilimlenip doğrulama turlarında yeniden kullanılır). `only_layers`: yalnızca bu katmanları ve altlarını
    kesen üçgenler dilimlenir."""
    from .slicing.slicer import slice_triangles
    tri, normals = mesh.triangles, mesh.face_normals
    if only_layers is not None:
        layers = np.unique(np.asarray(list(only_layers), np.int64))
        need = np.unique(np.concatenate([layers, layers - 1])).astype(float)
        z0 = 0.5 * layer_height
        zs = tri[:, :, 2]
        i0 = np.ceil((zs.min(axis=1) - z0) / layer_height) - 1     # ±1: slicer._count ile aynı yuvarlama payı
        i1 = np.floor((zs.max(axis=1) - z0) / layer_height) + 1
        sel = np.searchsorted(need, i1, side="right") > np.searchsorted(need, i0, side="left")
        tri, normals = tri[sel], normals[sel]
    top = float(mesh.bounds[1][2]) if len(mesh.faces) else 0.0
    return slice_triangles(tri, normals, layer_height, top)


_SLICES: dict = {}


def island_slices_cached(mesh: trimesh.Trimesh, layer_height: float = 0.05):
    """island_slices + içerik anahtarlı tek girişlik önbellek: elle düzenlemede model değişmez, her
    tıklamada yeniden dilimlenmez (yalnızca son model tutulur — bellek)."""
    from .supports.raycast import mesh_key
    key = (mesh_key(mesh), layer_height)
    sr = _SLICES.get(key)
    if sr is None:
        _SLICES.clear()
        sr = _SLICES[key] = island_slices(mesh, layer_height)
    return sr


def _merge_slices(slices, n: int) -> tuple[np.ndarray, np.ndarray]:
    """Parça dilimlerini tek katman dizisinde birleştir (parça sırası korunur)."""
    from .slicing.slicer import _bucket
    counts = np.zeros(n, np.int64)
    lays, segs = [], []
    for sr in slices:
        k = min(sr.n_layers, n)
        counts[:k] += np.diff(sr.starts)[:k]
        keep = sr.layer_index < n
        lays.append(sr.layer_index[keep].astype(np.int32))
        segs.append(sr.segments[keep])
    starts = np.zeros(n + 1, np.int64)
    np.cumsum(counts, out=starts[1:])
    layer = np.concatenate(lays) if lays else np.empty(0, np.int32)
    seg = np.concatenate(segs) if segs else np.empty((0, 4))
    if len(layer):
        layer, seg = _bucket(layer, np.ascontiguousarray(seg), starts)
    return np.ascontiguousarray(seg), starts


def find_islands_in(slices, lo, hi, layer_height: float = 0.05, cell_mm: float = 0.1,
                    min_area_mm2: float = 0.01, only_layers=None, threads: int | None = None,
                    anchored: bool = False) -> list[Island]:
    """Önceden dilimlenmiş parçalardan (island_slices) adalar; lo/hi: tüm parçaların sınır kutusu.

    anchored: ikinci küme (slices[1]) tabana inen desteklerin modele değen vekilleri — o kümeden piksel
    içeren bileşen desteklidir sayılır (bkz. SupportStructure.contact_mesh)."""
    assert not anchored or len(slices) == 2
    import os
    from concurrent.futures import ThreadPoolExecutor

    from .slicing.slicer import n_layers_for
    n = n_layers_for(float(hi[2]), layer_height)
    if only_layers is None:
        layers = np.arange(1, n, dtype=np.int64)
    else:
        layers = np.unique(np.asarray([int(x) for x in only_layers if 1 <= int(x) < n], np.int64))
    if not len(layers):
        return []
    def padded(sr):
        st = np.asarray(sr.starts, np.int64)
        if len(st) >= n + 1:
            return np.ascontiguousarray(sr.segments), st[:n + 1].copy()
        return np.ascontiguousarray(sr.segments), np.concatenate([st, np.full(n + 1 - len(st), st[-1], np.int64)])

    segA, stA = padded(slices[0])
    if len(slices) > 2:
        segB, stB = _merge_slices(slices[1:], n)
    elif len(slices) == 2:
        segB, stB = padded(slices[1])
    else:
        segB, stB = np.empty((0, 4)), np.zeros(n + 1, np.int64)
    w = int(np.ceil((hi[0] - lo[0]) / cell_mm)) + 3
    h = int(np.ceil((hi[1] - lo[1]) / cell_mm)) + 3
    ox, oy = float(lo[0] - cell_mm), float(lo[1] - cell_mm)
    rest = (ox, oy, 1.0 / cell_mm, 1.0 / cell_mm, w, h, cell_mm * cell_mm, float(min_area_mm2))
    workers = threads or (os.cpu_count() or 4)
    # iş parçacığı başına ~15 bayt/piksel tampon (3 bitmap + damga + kuyruk): büyük plakada belleği aşma
    workers = max(1, min(workers, int(1.2e9 // max(1, 15 * w * h))))
    # katman grupları: bitişik katmanlar aynı grupta (alttaki katman yeniden rasterize edilmesin)
    k = max(1, min(workers * 3, len(layers) // 40 or 1))
    chunks = [c for c in np.array_split(layers, k) if len(c)]
    if len(chunks) == 1:
        rows = [_islands_layers(segA, stA, segB, stB, chunks[0], anchored, *rest)]
    else:
        with ThreadPoolExecutor(min(workers, len(chunks))) as ex:
            rows = list(ex.map(lambda c: _islands_layers(segA, stA, segB, stB, c, anchored, *rest), chunks))
    rows = np.concatenate(rows) if rows else np.empty((0, 6))
    z0 = 0.5 * layer_height
    return [Island(int(r[0]), float(z0 + int(r[0]) * layer_height), float(r[1] * cell_mm + ox),
                   float(r[2] * cell_mm + oy), float(r[3] * cell_mm * cell_mm), float((r[4] + 0.5) * cell_mm + ox),
                   float((r[5] + 0.5) * cell_mm + oy))
            for r in rows]


def find_islands(mesh: trimesh.Trimesh, layer_height: float = 0.05, cell_mm: float = 0.1,
                 min_area_mm2: float = 0.01, only_layers=None, threads: int | None = None) -> list[Island]:
    """Katman bazlı ada tespiti: bir katmandaki bağlı bölge, alttaki katmanla hiç örtüşmüyorsa adadır.

    Hız için kaba ızgarada (cell_mm) rasterize edilir. İlk katman (plakaya oturan) ada sayılmaz.
    `only_layers`: yalnızca bu katmanlara bak (destek eklendikten sonra eski adaları yeniden sınamak için;
    yalnızca o katman düzlemlerini kesen üçgenler dilimlenir). Katman grupları iş parçacıklarında çalışır.
    """
    if len(mesh.faces) == 0:
        return []
    lo, hi = mesh.bounds
    sr = island_slices(mesh, layer_height, only_layers)
    return find_islands_in([sr], lo, hi, layer_height, cell_mm, min_area_mm2, only_layers, threads)
