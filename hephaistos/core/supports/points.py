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
KIND_CREASE = 4   # 3 = KIND_MANUAL (aşağıda)
KIND_NAMES = {KIND_MINIMUM: "minimum", KIND_ISLAND: "ada", KIND_OVERHANG: "overhang", KIND_CREASE: "kıvrım"}


@dataclass
class Anchors:
    points: np.ndarray   # (N,3) model yüzeyinde
    normals: np.ndarray  # (N,3) yüzey normali (dışa)
    kinds: np.ndarray    # (N,) KIND_*

    def __len__(self) -> int:
        return len(self.points)

    def count(self, kind: int) -> int:
        return int((self.kinds == kind).sum())


def transform_anchors(a: Anchors, m: np.ndarray) -> Anchors:
    """Temas noktalarını 4×4 matrisle dönüştürür (normaller döndürme kısmıyla, birim uzunlukta)."""
    pts = trimesh.transform_points(a.points, m) if len(a.points) else a.points.copy()
    n = a.normals @ m[:3, :3].T
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    return Anchors(pts, n, a.kinds.copy())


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
    exclude_faces: np.ndarray | None = None   # bool maske ya da indeks listesi: desteksiz bölge (Tango "mark unsupported area")
    exclude_spheres: list = None              # [(merkez xyz, yarıçap)] fırça ile işaretlenmiş bölgeler
    creases: bool = True          # aşağı bakan keskin sırtlar (bıçak kenarı): yüzleri dik olsa da desteklenir
    crease_angle: float = 60.0    # iki yüz normali arası en az açı (°)
    critical_flat_angle: float = 20.0   # yataydan bu açıdan az eğik aşağı yüzey "kritik" (neredeyse düz tavan)
    critical_spacing_factor: float = 1.0  # kritik yüzeyde aralık çarpanı (<1 → daha sık); 1 = ayrım yok


def crease_points(mesh: trimesh.Trimesh, s: AnchorSettings) -> tuple[np.ndarray, np.ndarray]:
    """Aşağı bakan keskin sırt kenarları boyunca örnek noktalar ve normalleri (iki yüz normalinin ortası).

    Dışbükey, yüz normalleri arası ≥ crease_angle, normallerin ortası aşağı (z < −0.5) olan kenarlar.
    Yan yüzler dik (çıkıntı sayılmayan) olsa da sırt kendisi bir çıkıntı çizgisidir. Formware SupportProfile.Crease.
    """
    if not len(mesh.face_adjacency):
        return np.empty((0, 3)), np.empty((0, 3))
    adj = mesh.face_adjacency
    bis = mesh.face_normals[adj[:, 0]] + mesh.face_normals[adj[:, 1]]
    bis /= np.maximum(np.linalg.norm(bis, axis=1, keepdims=True), 1e-12)
    e = mesh.face_adjacency_edges
    a, b = mesh.vertices[e[:, 0]], mesh.vertices[e[:, 1]]
    ok = (mesh.face_adjacency_convex & (mesh.face_adjacency_angles >= np.radians(s.crease_angle))
          & (bis[:, 2] < -0.5) & (np.minimum(a[:, 2], b[:, 2]) > s.plate_clearance))
    if not ok.any():
        return np.empty((0, 3)), np.empty((0, 3))
    a, b, bis = a[ok], b[ok], bis[ok]
    k = np.maximum(1, np.ceil(np.linalg.norm(b - a, axis=1) / (s.min_spacing / 2)).astype(int))
    rep = np.repeat(np.arange(len(a)), k)
    t = (np.concatenate([np.arange(n) for n in k]) + 0.5) / k[rep]
    return a[rep] + (b - a)[rep] * t[:, None], bis[rep]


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


def _project_up(mesh: trimesh.Trimesh, pts: np.ndarray, below: float = 0.5,
                max_dist: float = np.inf) -> tuple[np.ndarray, np.ndarray]:
    """Noktanın `below` altından yukarı ışın at; `max_dist` içinde ilk çarptığı yüzey noktası ve normali
    (çarpma yoksa nan)."""
    from .raycast import caster
    pts = np.asarray(pts, float).reshape(-1, 3)
    origins = pts - np.array([0, 0, below])
    up = np.broadcast_to([0.0, 0.0, 1.0], origins.shape)
    t, f = caster(mesh).first_hit(origins, up, max_dist, return_face=True)
    P = np.full((len(origins), 3), np.nan)
    N = np.full((len(origins), 3), np.nan)
    ok = f >= 0
    P[ok] = origins[ok] + up[ok] * t[ok, None]
    N[ok] = mesh.face_normals[f[ok]]
    return P, N


def project_islands(mesh: trimesh.Trimesh, islands, layer_height: float = 0.05) -> tuple[np.ndarray, np.ndarray]:
    """Adaları modelin alt yüzeyine oturt: adanın üzerindeki temsil noktasından, katman ile altındaki
    katman arasında yukarı ışın (adanın başladığı yüzey tam bu aralıktadır). Ağırlık merkezi halka/hilal
    biçimli adalarda boşluğa düşüp ışının yanlış yüzeye (ya da hiçbir yere) çarpmasına yol açıyordu.
    Bulunamayanlar için eski yönteme (merkezden, 0.5 mm alttan sınırsız) dönülür. Döner: (P, N) nan'lı."""
    if not islands:
        return np.empty((0, 3)), np.empty((0, 3))
    rep = np.array([[i.px if np.isfinite(i.px) else i.x, i.py if np.isfinite(i.py) else i.y, i.z] for i in islands])
    margin = 1e-3
    P, N = _project_up(mesh, rep, below=layer_height + margin, max_dist=layer_height + 2 * margin)
    bad = np.isnan(P[:, 0])
    if bad.any():
        cen = np.array([[i.x, i.y, i.z] for i in islands])[bad]
        P[bad], N[bad] = _project_up(mesh, cen)
    return P, N


def _greedy(points: np.ndarray, taken: list[np.ndarray], spacing) -> np.ndarray:
    """Sırayla gez; seçilmişlere `spacing`'den yakın olanları at. Seçilen indeksleri döner.
    `spacing` sayı ya da nokta başına dizi (aday kendi aralığıyla sınanır)."""
    sp = np.broadcast_to(np.asarray(spacing, float), (len(points),))
    base = np.vstack(taken) if taken else np.empty((0, 3))
    tree = cKDTree(base) if len(base) else None
    chosen: list[int] = []
    acc = np.empty((0, 3))
    for i, p in enumerate(points):
        if tree is not None and tree.query_ball_point(p, sp[i], return_length=True):
            continue
        if len(acc) and np.min(np.einsum("ij,ij->i", acc - p, acc - p)) < sp[i] * sp[i]:
            continue
        acc = np.vstack([acc, p])
        chosen.append(i)
    return np.asarray(chosen, int)


def generate_anchors(mesh: trimesh.Trimesh, s: AnchorSettings | None = None, islands=None) -> Anchors:
    """islands: önceden bulunmuş adalar (auto_support modeli bir kez dilimleyip paylaşır)."""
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
        isl = find_islands(mesh, cell_mm=s.island_cell_mm) if islands is None else islands
        if isl:
            P, N = project_islands(mesh, isl)
            ok = ~np.isnan(P[:, 0])
            P, N = P[ok], N[ok]
            if len(P):
                keep = _greedy(P, pts, s.min_spacing)
                pts.append(P[keep])
                nrms.append(N[keep])
                kinds.append(np.full(len(keep), KIND_ISLAND))

    if s.creases:
        P, N = crease_points(mesh, s)
        if len(P):
            order = np.argsort(P[:, 2], kind="stable")
            keep = _greedy(P[order], pts, s.spacing)
            pts.append(P[order][keep])
            nrms.append(N[order][keep])
            kinds.append(np.full(len(keep), KIND_CREASE))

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
        spacing = s.spacing
        if s.critical_spacing_factor != 1.0:  # neredeyse düz aşağı yüzey (tavan) → farklı sıklık
            flat = -N[:, 2] > np.cos(np.radians(s.critical_flat_angle))
            spacing = np.where(flat, s.spacing * s.critical_spacing_factor, s.spacing)
        keep = _greedy(P, pts, spacing)
        pts.append(P[keep])
        nrms.append(N[keep])
        kinds.append(np.full(len(keep), KIND_OVERHANG))

    if not pts:
        return Anchors(np.empty((0, 3)), np.empty((0, 3)), np.empty(0, int))
    out = Anchors(np.vstack(pts), np.vstack(nrms), np.concatenate(kinds).astype(int))
    return apply_exclusions(mesh, out, s)


def _excluded_mask(mesh: trimesh.Trimesh, a: Anchors, s: AnchorSettings) -> np.ndarray:
    bad = np.zeros(len(a), bool)
    if s.exclude_faces is not None and len(a):
        ex = np.asarray(s.exclude_faces)
        face_mask = ex if ex.dtype == bool else np.isin(np.arange(len(mesh.faces)), ex)
        if face_mask.any():
            # işaretli yüzeylere çok yakın (kenar/köşe dahil) noktalar dışlanır
            sub = mesh.submesh([np.nonzero(face_mask)[0]], append=True)
            _, dist, _ = trimesh.proximity.closest_point(sub, a.points)
            bad |= dist < 1e-2
    for c, r in (s.exclude_spheres or []):
        bad |= np.linalg.norm(a.points - np.asarray(c, float), axis=1) <= r
    return bad


def apply_exclusions(mesh: trimesh.Trimesh, a: Anchors, s: AnchorSettings) -> Anchors:
    """Desteksiz işaretli bölgelerdeki ankrajları çıkarır."""
    if s.exclude_faces is None and not s.exclude_spheres:
        return a
    keep = ~_excluded_mask(mesh, a, s)
    return Anchors(a.points[keep], a.normals[keep], a.kinds[keep])


# ---------------------------------------------------------------- elle düzenleme (Tango "Edit Support")

KIND_MANUAL = 3
KIND_NAMES[KIND_MANUAL] = "elle"


def _snap(mesh: trimesh.Trimesh, p) -> tuple[np.ndarray, np.ndarray]:
    """En yakın yüzey noktası + normali (ışın ızgarası paylaşılır; her tıklamada rtree kurulmaz)."""
    from .raycast import caster
    q, f = caster(mesh).closest_point(p, mesh.triangles)
    return q, mesh.face_normals[f]


def add_anchor(mesh: trimesh.Trimesh, a: Anchors, point) -> Anchors:
    """Noktayı en yakın yüzeye oturtup ekler."""
    p, n = _snap(mesh, point)
    return Anchors(np.vstack([a.points, p]), np.vstack([a.normals, n]), np.append(a.kinds, KIND_MANUAL))


ARRAY_CLICKS = {"line": 2, "arc": 3, "circle": 3}


def array_points(shape: str, clicks, spacing: float) -> np.ndarray:
    """Dizi halinde ankraj (Formware ArrayPlaceSupportDirection): tıklanan noktalardan `spacing` aralıklı noktalar.

    line: 2 tık arası doğru (uçlar dahil) · arc: başlangıç → ara → bitiş 3 tıktan geçen yay ·
    circle: çevre üzerindeki 3 tıktan geçen tam çember. Noktalar uzayda; eklerken en yakın yüzeye oturtulur
    (add_anchor). Aynı doğrudaki 3 tıkta yay/çember yerine baştan sona doğru kullanılır.
    """
    P = np.asarray(clicks, float).reshape(-1, 3)
    if len(P) != ARRAY_CLICKS[shape]:
        raise ValueError(f"{shape} için {ARRAY_CLICKS[shape]} nokta gerekir")
    spacing = max(float(spacing), 1e-3)

    def line(a, b):
        n = max(1, int(round(np.linalg.norm(b - a) / spacing)))
        return a + (b - a) * np.linspace(0, 1, n + 1)[:, None]

    if shape == "line":
        return line(P[0], P[1])
    a, b, c = P
    ab, ac = b - a, c - a
    nrm = np.cross(ab, ac)
    nn = float(nrm @ nrm)
    if nn < 1e-12:
        return line(a, c)
    center = a + (np.cross(nrm, ab) * (ac @ ac) + np.cross(ac, nrm) * (ab @ ab)) / (2 * nn)
    r = float(np.linalg.norm(a - center))
    u = (a - center) / r
    v = np.cross(nrm / np.sqrt(nn), u)

    def ang(p):
        return float(np.arctan2((p - center) @ v, (p - center) @ u)) % (2 * np.pi)

    if shape == "circle":
        n = max(3, int(round(2 * np.pi * r / spacing)))
        t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    else:  # yay: a'dan (θ=0) b'den geçerek c'ye
        tb, tc = ang(b), ang(c)
        sweep = tc if tb < tc else tc - 2 * np.pi
        n = max(1, int(round(abs(sweep) * r / spacing)))
        t = np.linspace(0, sweep, n + 1)
    return center + r * (np.cos(t)[:, None] * u + np.sin(t)[:, None] * v)


def remove_near(a: Anchors, point, radius: float = 1.0) -> Anchors:
    keep = np.linalg.norm(a.points - np.asarray(point, float), axis=1) > radius
    return Anchors(a.points[keep], a.normals[keep], a.kinds[keep])


def remove_in_box(a: Anchors, lo, hi) -> Anchors:
    """CTRL + pencere ile toplu silme (dünya koordinatında eksen hizalı kutu)."""
    inside = np.all((a.points >= np.asarray(lo, float)) & (a.points <= np.asarray(hi, float)), axis=1)
    return Anchors(a.points[~inside], a.normals[~inside], a.kinds[~inside])


def move_anchor(mesh: trimesh.Trimesh, a: Anchors, index: int, point) -> Anchors:
    p, n = _snap(mesh, point)
    P, N, K = a.points.copy(), a.normals.copy(), a.kinds.copy()
    P[index], N[index], K[index] = p, n, KIND_MANUAL
    return Anchors(P, N, K)
