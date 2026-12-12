"""Çubuk (bar) ve akıllı destek geometrisi.

Her ankraj için (yukarıdan aşağı):
  uç (tip)  : modele `penetration` kadar gömülü koni (`tip_top_width` → `tip_bottom_width`); yönü yüzey
              normaline dik (Tango "tip perpendicular to surface"), dikeyden en fazla `max_tip_angle`
  gövde     : uç altından tabana/model yüzeyine dikey iner; yol kapalıysa önce `knee`ye kadar eğik
              (30°/45°, 8 yön), sonra dikey iner (akıllı destek)
  ayak      : tabana oturan geniş koni; model-üstü destekte modele gömülen ters uç
  top       : isteğe bağlı küre temas (Tango "Ball contact")
Varsayılanlar Tango "Top part connection" değerleri + kullanıcının baskılarına kalibrasyon (DEVLOG 4.4).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import trimesh

from .points import Anchors
from .raycast import caster


@dataclass
class BarSettings:
    penetration: float = 0.2       # Tango: Distance in part
    tip_top_width: float = 0.48    # Tango: Top width
    tip_bottom_width: float = 0.8  # Tango: Bottom width
    tip_length: float = 1.5
    max_tip_angle: float = 45.0    # uç ekseninin dikeyden en büyük sapması
    perpendicular_tip: bool = True
    body_width: float = 1.25       # Tango D.va gövde kesiti medyanı 1.26 mm
    foot_width: float = 2.0
    foot_height: float = 0.6
    base_z: float = 0.0            # gövdenin indiği yükseklik (taban üstü)
    sections: int = 8
    model_clearance: float = 0.3   # gövdenin model yüzeyine en az uzaklığı
    ball_contact: bool = False
    slanted: bool = True           # yol kapalıysa eğik gövde dene
    max_knee_length: float = 15.0
    max_foot_gap: float = 1.0      # modele oturmada: sütunun en yüksek çarpması ile merkez yüzey arası en büyük fark
    bounds_xy: tuple | None = None  # (xmin, ymin, xmax, ymax) — ayak plaka içinde kalmalı
    braces: bool = False           # uzun dikey gövdeleri komşularına zikzak çaprazla bağla (Lychee bracing)
    brace_min_len: float = 10.0    # bu dikey uzunluktan kısa gövdeler bağlanmaz
    brace_max_dist: float = 10.0   # komşu gövdeler arası en büyük XY mesafe
    brace_width: float = 0.6       # çapraz çubuk çapı
    lattice: bool = False          # kafes: tüm dikey gövdeler komşularına sık bağlanır (Formware Lattice)
    lattice_min_len: float = 3.0   # kafeste bağlanacak en kısa dikey gövde
    lattice_max_dist: float = 6.0  # kafeste komşu gövdeler arası en büyük XY mesafe
    lattice_degree: int = 4        # kafeste gövde başına en çok bağlantı (ızgara)


@dataclass
class Bar:
    anchor: np.ndarray
    tip_bottom: np.ndarray
    end: np.ndarray            # gövdenin alt ucu (taban ya da model yüzeyi)
    on_model: bool             # True: alttaki modele oturur
    knee: np.ndarray | None = None  # eğik gövdenin dikeye döndüğü nokta
    normal: np.ndarray | None = None
    land_z: float | None = None     # modele oturmada: çubuk merkezinin altındaki yüzey (ters uç buraya gömülür)

    @property
    def length(self) -> float:
        return float(self.tip_bottom[2] - self.end[2])


def bar_paths(structure: "SupportStructure") -> list[tuple[np.ndarray, np.ndarray]]:
    """Her çubuğun yolu (temas noktası, çoklu çizgi uç → uç altı → dirsek → gövde sonu), dünya koordinatında.
    Elle düzenlemede tıklanan desteği temas noktasına eşlemek ve seçili desteği vurgulamak için."""
    out = []
    for b in structure.bars:
        pts = [b.anchor, b.tip_bottom] + ([b.knee] if b.knee is not None else []) + [b.end]
        out.append((np.asarray(b.anchor, float).copy(), np.asarray(pts, float)))
    return out


def local_bar_paths(structure: "SupportStructure", matrix) -> list[tuple[np.ndarray, np.ndarray]]:
    """bar_paths → nesnenin YEREL koordinatı (`matrix`: nesnenin destekli dünya matrisi). Diz ile taşınınca da
    geçerli kalsın diye arayüz yolları yerel tutar."""
    inv = np.linalg.inv(np.asarray(matrix, float))
    return [(trimesh.transform_points(a[None], inv)[0], trimesh.transform_points(line, inv))
            for a, line in bar_paths(structure)]


@dataclass
class SupportStructure:
    bars: list[Bar] = field(default_factory=list)
    skipped: int = 0
    settings: BarSettings = field(default_factory=BarSettings)
    braces: list = field(default_factory=list)      # [(p0, p1)] çapraz bağlantı çubukları

    def mesh(self) -> trimesh.Trimesh | None:
        spec = FrustumSpec()
        balls = []
        for b in self.bars:
            _bar_spec(b, self.settings, spec, balls)
        rb = self.settings.brace_width / 2
        for p0, p1 in self.braces:
            spec.add(p1, p0, rb, rb)
        parts = [spec.build(self.settings.sections)]
        if balls:
            parts.append(spheres(np.array(balls), self.settings.tip_top_width * 0.6, subdivisions=1))
        return assemble(parts)

    def contact_mesh(self) -> trimesh.Trimesh | None:
        """Yalnızca modele değen parçalar: uç konileri ve modele gömülen ayaklar. Ada doğrulaması için
        yeterli (bir model adasını alttaki katmana bağlayan, yüzeyin 1.5 mm altına inen uçtur) ve gövdeleri
        dilimlemekten kat kat ucuz."""
        s = self.settings
        spec = FrustumSpec()
        for b in self.bars:
            tip_dir = b.anchor - b.tip_bottom
            tip_dir = tip_dir / max(np.linalg.norm(tip_dir), 1e-9)
            spec.add(b.anchor + tip_dir * s.penetration, b.tip_bottom, s.tip_top_width / 2, s.tip_bottom_width / 2)
            if b.on_model:
                r = s.body_width / 2
                bottom = b.end[2] - (s.penetration + 0.5)
                if b.land_z is not None and np.isfinite(b.land_z):
                    bottom = min(bottom, b.land_z - s.penetration)
                spec.add(b.end, np.array([b.end[0], b.end[1], bottom]), r, s.tip_top_width / 2)
        return assemble([spec.build(s.sections)])

    def extend(self, other: "SupportStructure") -> None:
        self.bars += other.bars
        self.skipped += other.skipped
        self.braces += other.braces


def brace_segments(bars: list[Bar], s: BarSettings, mesh: trimesh.Trimesh | None = None,
                   min_dist: float = 5.0, max_degree: int = 2) -> list[tuple[np.ndarray, np.ndarray]]:
    """Çapraz bağlantılar: tabana inen, dikey gövdesi ≥ brace_min_len olan çubuklar en yakın komşularına
    (min_dist…brace_max_dist, çubuk başına en çok max_degree) 45° zikzakla bağlanır. Modelin içinden geçen
    parça atılır (ışın testi). Uzun çubuklar ayrılma (peel) sırasında eğilmesin/kopmasın diye.
    `s.lattice`: kafes — kısa gövdeler de, daha yakın komşular ve gövde başına daha çok bağlantıyla."""
    from scipy.spatial import cKDTree
    min_len, max_dist = s.brace_min_len, s.brace_max_dist
    if s.lattice:
        min_len, max_dist = s.lattice_min_len, s.lattice_max_dist
        min_dist, max_degree = min(min_dist, 1.5), max(max_degree, s.lattice_degree)
    cols = []
    for b in bars:
        if b.on_model:
            continue
        top = b.knee if b.knee is not None else b.tip_bottom
        if abs(top[0] - b.end[0]) > 1e-6 or abs(top[1] - b.end[1]) > 1e-6:
            continue                                   # dikey olmayan gövde
        z0 = b.end[2] + s.foot_height + 1.0
        z1 = top[2] - 1.0
        if top[2] - b.end[2] >= min_len and z1 > z0:
            cols.append((np.asarray(b.end[:2], float), z0, z1))
    # seyrelt: en uzun gövdeler önce, birbirine min_dist'ten yakın olanlar atlanır (kafes duvarı olmasın)
    cols.sort(key=lambda c: -(c[2] - c[1]))
    kept: list = []
    for c in cols:
        if all(np.linalg.norm(c[0] - k[0]) >= min_dist for k in kept):
            kept.append(c)
    cols = kept
    if len(cols) < 2:
        return []
    xy = np.array([c[0] for c in cols])
    pairs = sorted(cKDTree(xy).query_pairs(max_dist), key=lambda p: np.linalg.norm(xy[p[0]] - xy[p[1]]))
    deg = np.zeros(len(cols), int)
    segs: list[tuple[np.ndarray, np.ndarray]] = []
    for i, j in pairs:
        d = float(np.linalg.norm(xy[i] - xy[j]))
        if d < min_dist or deg[i] >= max_degree or deg[j] >= max_degree:
            continue
        lo, hi = max(cols[i][1], cols[j][1]), min(cols[i][2], cols[j][2])
        z, flip, mine = lo, False, []
        while z + d <= hi:
            a, b = (i, j) if not flip else (j, i)
            mine.append((np.array([*xy[a], z]), np.array([*xy[b], z + d])))
            z += d
            flip = not flip
        if not mine and s.lattice and hi > lo:  # zikzak sığmıyor (kısa gövde): ortadan yatay bağ, iki ucu gövdede
            zm = (lo + hi) / 2
            mine.append((np.array([*xy[i], zm]), np.array([*xy[j], zm])))
        if not mine:
            continue
        if mesh is not None and len(mesh.faces):
            from .raycast import caster
            P0 = np.array([p for p, _ in mine])
            V = np.array([q - p for p, q in mine])
            L = np.linalg.norm(V, axis=1)
            hit = caster(mesh).first_hit(P0, V, max_dist=L)
            mine = [m for m, h in zip(mine, hit) if not np.isfinite(h)]
        if mine:
            segs += mine
            deg[i] += 1
            deg[j] += 1
    return segs


# ---------------------------------------------------------------- toplu geometri (vektörel)

def _template(sections: int) -> tuple[np.ndarray, np.ndarray]:
    ang = np.linspace(0, 2 * np.pi, sections, endpoint=False)
    ring = np.c_[np.cos(ang), np.sin(ang)]
    i = np.arange(sections)
    j = (i + 1) % sections
    s = sections
    f = np.stack([np.c_[i, j, s + j], np.c_[i, s + j, s + i],
                  np.c_[np.full(s, 2 * s), j, i], np.c_[np.full(s, 2 * s + 1), s + i, s + j]], axis=1).reshape(-1, 3)
    return ring, f


def _rot_z_to(d: np.ndarray) -> np.ndarray:
    """+Z'yi d'ye döndüren (en kısa yol) dönme matrisleri (M,3,3); d ≈ +Z ise birim matris."""
    m = len(d)
    R = np.tile(np.eye(3), (m, 1, 1))
    close = np.all(np.abs(d - [0, 0, 1.0]) <= 1e-8 + 1e-5 * np.abs([0, 0, 1.0]), axis=1)
    anti = d[:, 2] < -1 + 1e-12
    R[anti] = np.diag([1.0, -1.0, -1.0])
    g = ~(close | anti)
    if g.any():
        dd = d[g]
        K = np.zeros((len(dd), 3, 3))
        # k = z × d = (−dy, dx, 0)
        K[:, 0, 2] = dd[:, 0]
        K[:, 1, 2] = dd[:, 1]
        K[:, 2, 0] = -dd[:, 0]
        K[:, 2, 1] = -dd[:, 1]
        R[g] = np.eye(3) + K + (K @ K) / (1.0 + dd[:, 2])[:, None, None]
    return R


def frustums(p_top, p_bot, r_top, r_bot, sections: int) -> tuple[np.ndarray, np.ndarray]:
    """Çok sayıda kapalı kesik koni: (köşeler, yüzler). Tek tek _frustum ile aynı topoloji ve yön."""
    p_top = np.asarray(p_top, float).reshape(-1, 3)
    p_bot = np.asarray(p_bot, float).reshape(-1, 3)
    m = len(p_top)
    ring, tf_ = _template(sections)
    if m == 0:
        return np.empty((0, 3)), np.empty((0, 3), np.int64)
    r_top = np.broadcast_to(np.asarray(r_top, float), (m,))
    r_bot = np.broadcast_to(np.asarray(r_bot, float), (m,))
    axis = p_top - p_bot
    h = np.linalg.norm(axis, axis=1)
    tiny = h < 1e-6
    axis[tiny] = [0, 0, 1e-3]
    h[tiny] = 1e-3
    d = axis / h[:, None]
    s = sections
    loc = np.zeros((m, 2 * s + 2, 3))
    loc[:, :s, :2] = ring[None] * r_bot[:, None, None]
    loc[:, s:2 * s, :2] = ring[None] * r_top[:, None, None]
    loc[:, s:2 * s, 2] = h[:, None]
    loc[:, 2 * s + 1, 2] = h
    V = np.einsum("mij,mkj->mki", _rot_z_to(d), loc) + p_bot[:, None, :]
    F = tf_[None] + (np.arange(m) * (2 * s + 2))[:, None, None]
    return V.reshape(-1, 3), F.reshape(-1, 3)


_SPHERE: dict = {}


def spheres(centers: np.ndarray, radius, subdivisions: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """Aynı şablondan çok sayıda küre (yarıçap tekil ya da küre başına)."""
    if subdivisions not in _SPHERE:
        ico = trimesh.creation.icosphere(subdivisions=subdivisions, radius=1.0)
        _SPHERE[subdivisions] = (np.asarray(ico.vertices), np.asarray(ico.faces))
    v, f = _SPHERE[subdivisions]
    c = np.asarray(centers, float).reshape(-1, 3)
    r = np.broadcast_to(np.asarray(radius, float), (len(c),))
    V = v[None] * r[:, None, None] + c[:, None, :]
    F = f[None] + (np.arange(len(c)) * len(v))[:, None, None]
    return V.reshape(-1, 3), F.reshape(-1, 3)


def assemble(parts: list[tuple[np.ndarray, np.ndarray]]) -> trimesh.Trimesh | None:
    parts = [(v, f) for v, f in parts if len(f)]
    if not parts:
        return None
    off = np.cumsum([0] + [len(v) for v, _ in parts[:-1]])
    V = np.vstack([v for v, _ in parts])
    F = np.vstack([f + o for (_, f), o in zip(parts, off)])
    return trimesh.Trimesh(V, F, process=False)


class FrustumSpec:
    """Toplanacak kesik koniler (tek seferde frustums ile kurulur)."""

    def __init__(self):
        self.top, self.bot, self.rt, self.rb = [], [], [], []

    def add(self, top, bot, rt, rb) -> None:
        self.top.append(top)
        self.bot.append(bot)
        self.rt.append(rt)
        self.rb.append(rb)

    def build(self, sections: int) -> tuple[np.ndarray, np.ndarray]:
        if not self.top:
            return np.empty((0, 3)), np.empty((0, 3), np.int64)
        return frustums(np.array(self.top), np.array(self.bot), np.array(self.rt), np.array(self.rb), sections)


def _frustum(p_top: np.ndarray, p_bot: np.ndarray, r_top: float, r_bot: float, sections: int) -> trimesh.Trimesh:
    """İki nokta arasında kapalı kesik koni."""
    v, f = frustums(p_top, p_bot, r_top, r_bot, sections)
    return trimesh.Trimesh(v, f, process=False)


def _bar_spec(b: Bar, s: BarSettings, spec: FrustumSpec, balls: list) -> None:
    tip_dir = b.anchor - b.tip_bottom
    tip_dir = tip_dir / max(np.linalg.norm(tip_dir), 1e-9)
    spec.add(b.anchor + tip_dir * s.penetration, b.tip_bottom, s.tip_top_width / 2, s.tip_bottom_width / 2)
    if s.ball_contact:
        balls.append(b.anchor)
    r = s.body_width / 2
    upper = b.knee if b.knee is not None else b.end
    if np.linalg.norm(b.tip_bottom - upper) > 1e-3:
        spec.add(b.tip_bottom, upper, r, r)
    if b.knee is not None and b.knee[2] - b.end[2] > 1e-3:
        spec.add(b.knee, b.end, r, r)
    if b.on_model:
        bottom = b.end[2] - (s.penetration + 0.5)
        if b.land_z is not None and np.isfinite(b.land_z):
            bottom = min(bottom, b.land_z - s.penetration)  # merkez yüzeye kadar in ve göm
        spec.add(b.end, np.array([b.end[0], b.end[1], bottom]), r, s.tip_top_width / 2)
    else:
        spec.add(b.end + [0, 0, s.foot_height], b.end, r, s.foot_width / 2)


def _bar_mesh(b: Bar, s: BarSettings) -> list[trimesh.Trimesh]:
    """Tek çubuğun parçaları (geriye uyumluluk; toplu kurulum SupportStructure.mesh'te)."""
    spec, balls = FrustumSpec(), []
    _bar_spec(b, s, spec, balls)
    out = [trimesh.Trimesh(*frustums(t, bo, rt, rb, s.sections), process=False)
           for t, bo, rt, rb in zip(spec.top, spec.bot, spec.rt, spec.rb)]
    if balls:
        out.insert(1, trimesh.Trimesh(*spheres(np.array(balls), s.tip_top_width * 0.6, 1), process=False))
    return out


def _tip_dirs(normals: np.ndarray, s: BarSettings) -> np.ndarray:
    """Uç ekseni (ankrajdan aşağı): yüzey normali, dikeyden en fazla max_tip_angle."""
    down = np.array([0, 0, -1.0])
    if not s.perpendicular_tip:
        return np.tile(down, (len(normals), 1))
    n = normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    cos_max = np.cos(np.radians(s.max_tip_angle))
    out = n.copy()
    bad = n @ down < cos_max
    if bad.any():
        # normali −Z'ye doğru döndürerek sınır açıya getir
        h = n[bad] - (n[bad] @ down)[:, None] * down
        hn = np.linalg.norm(h, axis=1, keepdims=True)
        h = np.divide(h, hn, out=np.tile([1.0, 0, 0], (len(h), 1)), where=hn > 1e-9)
        sin_max = np.sin(np.radians(s.max_tip_angle))
        out[bad] = cos_max * down + sin_max * h
    return out


def _first_hit(mesh: trimesh.Trimesh, origins: np.ndarray, dirs: np.ndarray, max_dist=np.inf) -> np.ndarray:
    """Her ışın için ilk çarpma mesafesi; `max_dist` içinde çarpma yoksa inf (raycast.py)."""
    return caster(mesh).first_hit(origins, dirs, max_dist)


def _column_hits(mesh: trimesh.Trimesh, pts: np.ndarray, radius: float, faces: bool = False):
    """Noktalardan aşağı inen silindir (5 ışın): (en yüksek çarpma z'si, merkez ışının çarpma z'si); yoksa −inf.

    faces=True: ayrıca merkez ışının çarptığı yüzün normal z'si (çarpma yoksa nan)."""
    pts = np.asarray(pts, float).reshape(-1, 3)
    offs = np.array([[0, 0, 0], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]]) * radius
    org = (pts[None, :, :] + offs[:, None, :]).reshape(-1, 3)
    t, f = caster(mesh).first_hit(org, np.broadcast_to([0.0, 0.0, -1.0], org.shape), return_face=True)
    z = np.where(np.isfinite(t), org[:, 2] - t, -np.inf).reshape(len(offs), len(pts))
    if not faces:
        return z.max(axis=0), z[0]
    fc = f[:len(pts)]
    nz = np.where(fc >= 0, mesh.face_normals[np.maximum(fc, 0), 2], np.nan)
    return z.max(axis=0), z[0], nz


def _column_hit_z(mesh: trimesh.Trimesh, pts: np.ndarray, radius: float) -> np.ndarray:
    """Noktalardan aşağı inen silindir (5 ışın) için en yüksek çarpma z'si (yoksa −inf)."""
    return _column_hits(mesh, pts, radius)[0]


def _can_land(top_z, hit_max, hit_center, center_nz, s: "BarSettings") -> np.ndarray:
    """Modele oturabilir mi: yeterli boy, sütun altı modelde, merkez yüzey sütun tepesine yakın
    (kenar/dik yüzeyde ters uç yüzeye ulaşamaz, havada kalan uç kendisi ada olur) ve oturulan yüz yukarı
    bakıyor (aşağı bakan yüze "oturmak", çubuğun katının içinden geçip alttan havaya çıkması demektir)."""
    with np.errstate(invalid="ignore"):
        return (np.isfinite(hit_max) & (hit_max > s.base_z) & (top_z - hit_max >= s.tip_length * 0.5)
                & np.isfinite(hit_center) & (hit_max - hit_center <= s.max_foot_gap) & (center_nz > 0.05))


def _inside_bounds(p: np.ndarray, s: BarSettings) -> bool:
    if s.bounds_xy is None:
        return True
    x0, y0, x1, y1 = s.bounds_xy
    m = s.foot_width / 2
    return x0 + m <= p[0] <= x1 - m and y0 + m <= p[1] <= y1 - m


def _slant_dirs() -> np.ndarray:
    """Eğik gövde yönleri (deneme sırası önemli: eşit uzunlukta öndeki yön seçilir)."""
    out = []
    for tilt in (30.0, 45.0, 60.0):
        t = np.radians(tilt)
        for az in np.linspace(0, 2 * np.pi, 12, endpoint=False):
            out.append([np.sin(t) * np.cos(az), np.sin(t) * np.sin(az), -np.cos(t)])
    return np.array(out)


def _slanted_options(mesh: trimesh.Trimesh, A: np.ndarray, TB: np.ndarray, s: BarSettings
                     ) -> tuple[list[Bar | None], list[Bar | None]]:
    """Eğik gövde (toplu): uç altından eğik ilerle, dikey yolu açık ilk noktada dikeye dön.

    Döner: (tabana inen en kısa eğik çubuk, modelin düz bir yerine oturan en kısa eğik çubuk) — ankraj
    başına, yoksa None. Uzunluklar küçükten büyüğe taranır (eşitlikte yön sırası); tabana inen bulunan
    ankraj sonraki uzunluklarda denenmez — ışın sayısı tek tek denemeye göre çok azalır."""
    n = len(A)
    base_out: list[Bar | None] = [None] * n
    model_out: list[Bar | None] = [None] * n
    if n == 0:
        return base_out, model_out
    clear = s.body_width / 2 + s.model_clearance
    D = _slant_dirs()
    nd = len(D)
    # her (ankraj, yön) için eğik yolun serbest mesafesi
    free = _first_hit(mesh, np.repeat(TB, nd, axis=0), np.tile(D, (n, 1)),
                      max_dist=s.max_knee_length + clear + 1.0).reshape(n, nd)
    open_ = np.ones(n, bool)
    for L in np.arange(1.0, s.max_knee_length + 1e-9, 1.0):
        idx = np.nonzero(open_)[0]
        if not len(idx):
            break
        knees = TB[idx, None, :] + L * D[None, :, :]                       # (k, nd, 3)
        cand = (L + clear < free[idx]) & (knees[..., 2] > s.base_z + s.foot_height)
        if s.bounds_xy is not None:
            x0, y0, x1, y1 = s.bounds_xy
            m = s.foot_width / 2
            cand &= ((knees[..., 0] >= x0 + m) & (knees[..., 0] <= x1 - m)
                     & (knees[..., 1] >= y0 + m) & (knees[..., 1] <= y1 - m))
        ai, di = np.nonzero(cand)
        if not len(ai):
            continue
        kz = knees[ai, di]
        hmax, hcen, hnz = _column_hits(mesh, kz, clear, faces=True)
        ok = hmax < s.base_z
        good = np.zeros(cand.shape, bool)
        good[ai[ok], di[ok]] = True
        lm = _can_land(kz[:, 2], hmax, hcen, hnz, s)
        land = np.zeros(cand.shape, bool)
        land[ai[lm], di[lm]] = True
        lz = np.full(cand.shape, np.nan)
        lc = np.full(cand.shape, np.nan)
        lz[ai, di] = hmax
        lc[ai, di] = hcen
        for r in np.nonzero(good.any(axis=1))[0]:
            i = idx[r]
            knee = knees[r, int(np.argmax(good[r]))].copy()
            base_out[i] = Bar(A[i].copy(), TB[i].copy(), np.array([knee[0], knee[1], s.base_z]), False, knee)
            open_[i] = False
        for r in np.nonzero(land.any(axis=1))[0]:
            i = idx[r]
            if model_out[i] is not None or not open_[i]:
                continue
            k = int(np.argmax(land[r]))
            knee = knees[r, k].copy()
            model_out[i] = Bar(A[i].copy(), TB[i].copy(), np.array([knee[0], knee[1], lz[r, k]]), True, knee,
                               land_z=float(lc[r, k]))
    return base_out, model_out


MIN_TIP = 0.5   # kısaltılmış ucun en az boyu (mm)


def _choose_tips(mesh: trimesh.Trimesh, P: np.ndarray, normals: np.ndarray, s: BarSettings
                 ) -> tuple[np.ndarray, np.ndarray]:
    """Uç altı noktaları: önce yüzey normali (sınırlı), engelliyse düz aşağı, o da engelliyse engelden
    0.3 mm önce biten kısa uç (≥ MIN_TIP). Hiçbiri olmuyorsa ankraj geçersiz (ok=False).

    Eskiden normal yönü engelliyken sınanmadan düz aşağı dönülüyordu; uç altı modelin içine düşüp gövde
    katının içinden geçerek alt yüzden havaya çıkıyordu (D.va bacağında 386 model-üstü çubuktan 40'ı)."""
    L = s.tip_length
    dirs = _tip_dirs(normals, s)
    down = np.tile([0.0, 0.0, -1.0], (len(P), 1))
    d1 = _first_hit(mesh, P + dirs * 0.05, dirs, max_dist=L) + 0.05
    d2 = _first_hit(mesh, P + down * 0.05, down, max_dist=L) + 0.05
    # düz aşağı yalnızca yüzeyden dışarı çıkıyorsa (aşağı bakan yüzey)
    down_out = normals[:, 2] < -1e-3
    tb = P + dirs * L
    ok = np.ones(len(P), bool)
    use_down = ~(d1 > L) & (d2 > L) & down_out
    tb[use_down] = P[use_down] + down[use_down] * L
    rest = ~(d1 > L) & ~use_down
    if rest.any():
        # en açık yönde, engelden 0.3 mm önce biten kısa uç
        alt = np.where(down_out & (d2 > d1), d2, d1)
        dd = np.where((down_out & (d2 > d1))[:, None], down, dirs)
        short = alt - 0.3
        good = rest & (short >= MIN_TIP)
        tb[good] = P[good] + dd[good] * short[good, None]
        ok[rest & ~good] = False
    return tb, ok


def build_bars(mesh: trimesh.Trimesh, anchors: Anchors, s: BarSettings | None = None) -> SupportStructure:
    """Ankrajlardan destek kurar. Tercih: dikey tabana → eğik tabana → dikey modele → eğik modele →
    kısa gövdeyle modele (son çare) → atla. Ucu her yönde modele giren ankraj atlanır."""
    s = s or BarSettings()
    st = SupportStructure(settings=s)
    if len(anchors) == 0:
        return st
    P = anchors.points
    tip_bottom, tip_ok = _choose_tips(mesh, P, anchors.normals, s)
    clear = s.body_width / 2 + s.model_clearance
    hit_z, hit_c, hit_nz = _column_hits(mesh, tip_bottom, clear, faces=True)
    can_land = _can_land(tip_bottom[:, 2], hit_z, hit_c, hit_nz, s)
    # son çare (başka yol yoksa): kısa gövde ve daha engebeli iniş kabul — atlamaktan iyidir
    relaxed = BarSettings(**{**s.__dict__, "tip_length": 0.2, "max_foot_gap": 2 * s.max_foot_gap})
    can_land_short = _can_land(tip_bottom[:, 2], hit_z, hit_c, hit_nz, relaxed)
    # tercih: dikey tabana → (eğik açıksa) eğik tabana → dikey modele → eğik modele → atla
    plan: list = []
    slant_i: list[int] = []
    for i in range(len(P)):
        a, tb = P[i], tip_bottom[i].copy()
        if not tip_ok[i]:  # her yönde uç modelin içine giriyor: buradan desteklenemez
            plan.append(None)
            continue
        if tb[2] < s.base_z + s.foot_height:  # tabana çok yakın: kısa, dik uç
            tb = np.array([a[0], a[1], max(s.base_z, a[2] - s.penetration)])
        if not np.isfinite(hit_z[i]) or hit_z[i] <= s.base_z:
            if _inside_bounds(tb, s):
                plan.append(Bar(a.copy(), tb, np.array([tb[0], tb[1], s.base_z]), False, normal=anchors.normals[i]))
                continue
        elif can_land[i] and not s.slanted:
            plan.append(Bar(a.copy(), tb, np.array([tb[0], tb[1], hit_z[i]]), True, normal=anchors.normals[i],
                            land_z=float(hit_c[i])))
            continue
        if s.slanted:
            plan.append((i, tb))
            slant_i.append(len(plan) - 1)
            continue
        plan.append(None)
    # 2. geçiş: eğik gövdeler tek seferde
    if slant_i:
        I = np.array([plan[k][0] for k in slant_i])
        TB = np.array([plan[k][1] for k in slant_i])
        base_b, model_b = _slanted_options(mesh, P[I], TB, s)
        for k, i, tb, bb, mb in zip(slant_i, I, TB, base_b, model_b):
            if bb is not None:
                bar = bb
            elif can_land[i]:
                bar = Bar(P[i].copy(), tb, np.array([tb[0], tb[1], hit_z[i]]), True, land_z=float(hit_c[i]))
            elif mb is not None:
                bar = mb
            elif can_land_short[i]:
                bar = Bar(P[i].copy(), tb, np.array([tb[0], tb[1], hit_z[i]]), True, land_z=float(hit_c[i]))
            else:
                bar = None
            if bar is not None:
                bar.normal = anchors.normals[i]
            plan[k] = bar
    for bar in plan:
        if bar is None:
            st.skipped += 1
        else:
            st.bars.append(bar)
    return st
