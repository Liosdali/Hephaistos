"""Düzlemsel kes + bağlantı pimleri (onaylı tasarım K-A; PrusaSlicer/Bambu/Lychee kesme aracı benzeri).

Model bir düzlemle ikiye ayrılır (manifold3d split_by_plane). Bağlantı "pin": iki parçanın kesik yüzüne
toleranslı yuva açılır, pimler AYRI nesne olarak üretilir (dowel — parçalarda desteksiz erkek çıkıntı olmaz).
Pim konumları kesitin içinde kenardan ≥ pim çapı uzakta, alana göre 1–4 adet, birbirinden en uzak seçilir.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import trimesh
import trimesh.transformations as tf

from .holes import _from_manifold
from .modeling import _manifold_or_repair

AXES = {"z": (0.0, 0.0, 1.0), "x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0)}


@dataclass
class CutSettings:
    axis: str = "z"
    offset: float = 0.0          # düzlemin eksen boyunca dünya konumu (mm)
    tilt_x: float = 0.0          # derece
    tilt_y: float = 0.0
    connector: str = "pin"       # none | pin (ayrı dowel) | plug (parçaya bağlı çıkıntı) | snap (yarıklı, kilitli) | dovetail (ray) | magnet (karşılıklı yuva)
    pin_d: float = 3.0
    pin_depth: float = 4.0       # her parçaya giren derinlik
    tolerance: float = 0.15      # yuva çapı = pin_d + 2·tol, derinlik + tol
    max_pins: int = 4
    lay_flat: bool = True        # kesik yüzü plakaya yatır
    pin_shape: str = "circle"    # circle | hex | square (köşeli pim dönmez)
    taper: float = 1.0           # uç yarıçapı / kesit düzlemindeki yarıçap; <1 konik
    plug_side: str = "b"         # plug/ray çıkıntısı hangi parçada: a = parts[0] (normal tarafı), b = parts[1]
    dovetail_width: float = 6.0  # rayın kesit düzlemindeki dar tabanı
    dovetail_depth: float = 3.0
    dovetail_angle: float = 15.0 # kanatların normale göre açısı (derece)
    magnet_d: float = 6.0        # mıknatıs (yuvarlak, neodim) çapı
    magnet_h: float = 2.0        # mıknatıs kalınlığı; her parçaya bir mıknatıs, yuva derinliği = h + gömme
    magnet_recess: float = 0.0   # mıknatıs yüzün bu kadar altında kalsın (yapıştırıcı / boya payı)
    manual_pins: list | None = None  # elle pim yerleri (dünya; düzleme izdüşürülür); None → otomatik
    snap_bulge: float = 0.2      # snap ok başı: uç yarıçapı r·(1+bulge)
    snap_slit: float = 0.6       # snap yarık genişliği (mm)
    path: list | None = None     # çizgi kesim: kesme düzlemindeki noktalar (dünya); None → düz kesim
    path_closed: bool = False    # kapalı şekil: içi parça 1 olur (göz, ağız gibi bölgeyi çıkarma)
    path_smooth: bool = False    # köşeleri yumuşat (eğri kesim)
    cut_gap: float = 0.0         # kesik yüzler arası boşluk (yapıştırıcı payı); bağlantılar bu kadar uzar


@dataclass
class CutResult:
    parts: list[trimesh.Trimesh]                     # [normal tarafı, karşı taraf] (dünya koordinatı)
    pins: list[trimesh.Trimesh] = field(default_factory=list)
    pin_points: list[np.ndarray] = field(default_factory=list)
    normal: np.ndarray = None
    origin: np.ndarray = None
    note: str = ""                                   # kullanıcıya bilgi (ör. ray birden çok bölgeden geçiyor)


def plane(s: CutSettings) -> tuple[np.ndarray, np.ndarray]:
    """(normal, düzlem üzerindeki nokta) — eksen normali X/Y eğimleriyle döndürülür."""
    n = np.array(AXES[s.axis], float)
    rot = tf.euler_matrix(np.radians(s.tilt_x), np.radians(s.tilt_y), 0.0)[:3, :3]
    n = rot @ n
    n /= np.linalg.norm(n)
    origin = np.array(AXES[s.axis], float) * s.offset
    return n, origin


def pin_points(mesh: trimesh.Trimesh, normal, origin, pin_d: float, max_pins: int = 4) -> list[np.ndarray]:
    """Kesit poligonlarının içinde, kenardan ≥ pin_d uzakta pim merkezleri (dünya koordinatı)."""
    sec = mesh.section(plane_origin=origin, plane_normal=normal)
    if sec is None:
        return []
    planar, to_3d = sec.to_2D()
    return [trimesh.transform_points([[p[0], p[1], 0.0]], to_3d)[0]
            for p in _pins_in_polys(planar.polygons_full, pin_d, max_pins)]


def _pins_in_polys(polys, pin_d: float, max_pins: int) -> list[np.ndarray]:
    """2B kesit poligonlarında pim merkezleri: kenardan ≥ pin_d, alana göre 1–4 adet, birbirinden en uzak."""
    out = []
    for poly in sorted(polys, key=lambda p: -p.area):
        inner = poly.buffer(-pin_d)
        if inner.is_empty:
            continue
        k = 1 if poly.area < 150 else 2 if poly.area < 600 else 3 if poly.area < 1500 else 4
        k = min(k, max_pins - len(out))
        if k <= 0:
            break
        minx, miny, maxx, maxy = inner.bounds
        g = np.mgrid[minx:maxx:24j, miny:maxy:24j].reshape(2, -1).T
        from shapely import contains_xy
        cand = g[contains_xy(inner, g[:, 0], g[:, 1])]
        if not len(cand):
            rp = inner.representative_point()
            cand = np.array([[rp.x, rp.y]])
        c = np.array([inner.centroid.x, inner.centroid.y])
        chosen = [cand[np.argmin(np.linalg.norm(cand - c, axis=1))]] if k == 1 else \
            [cand[np.argmax(np.linalg.norm(cand - c, axis=1))]]
        while len(chosen) < k:                      # en uzak nokta örneklemesi
            d = np.min(np.linalg.norm(cand[:, None] - np.array(chosen)[None], axis=2), axis=1)
            if d.max() < pin_d * 2:
                break
            chosen.append(cand[np.argmax(d)])
        out.extend(chosen)
    return out


SEGMENTS = {"circle": 32, "hex": 6, "square": 4}


def _hole_radius(r: float, tol: float, shape: str) -> float:
    """Çokgen yuvada tolerans çevrel yarıçapa tol/cos(π/n) eklenir → düz kenarda boşluk tam `tol`."""
    return r + tol / np.cos(np.pi / SEGMENTS[shape])


def check_pins(mesh: trimesh.Trimesh, normal, origin, points, margin: float) -> list[np.ndarray]:
    """Elle verilen pim noktaları: düzleme izdüşür, her biri kesit içinde ve kenardan ≥ margin uzakta olmalı."""
    sec = mesh.section(plane_origin=origin, plane_normal=normal)
    if sec is None:
        raise ValueError("Kesme düzlemi modeli kesmiyor")
    planar, to_3d = sec.to_2D()
    from shapely import Point
    from shapely.ops import unary_union
    inner = unary_union(list(planar.polygons_full)).buffer(-margin)
    inv = np.linalg.inv(to_3d)
    out = []
    for i, q in enumerate(points):
        q = np.asarray(q, float)
        q = q - np.dot(q - origin, normal) * normal
        u = trimesh.transform_points([q], inv)[0]
        if not inner.contains(Point(u[0], u[1])):
            raise ValueError(f"{i + 1}. bağlantı yeri kesitin dışında ya da kenara {margin:.2g} mm'den yakın. "
                             "Yeri içeri alın ya da Otomatiğe dönün.")
        out.append(q)
    for i in range(len(out)):
        for j in range(i):
            if np.linalg.norm(out[i] - out[j]) < 2 * margin:
                raise ValueError(f"{j + 1}. ve {i + 1}. bağlantı yeri birbirine çok yakın (yuvalar çakışır); en az "
                                 f"{2 * margin:.2g} mm arayla koyun.")
    return out


def _hole_taper(r: float, tol: float, shape: str, taper: float) -> float:
    """Konik yuvanın oranı: uçta da pim ucundan tam `tol` (düz kenara göre) geniş kalsın."""
    return (r * taper + tol / np.cos(np.pi / SEGMENTS[shape])) / _hole_radius(r, tol, shape)


def _prism(center, normal, radius: float, length: float, shape: str = "circle", taper: float = 1.0):
    """Kesit düzleminde (center) yarıçapı `radius`, iki ucunda radius·taper olan, normal boyunca simetrik pim."""
    import manifold3d as mf
    half = mf.Manifold.cylinder(length / 2, radius, radius * taper, SEGMENTS[shape])
    c = half + half.mirror((0, 0, 1))
    R = np.asarray(trimesh.geometry.align_vectors([0, 0, 1], normal), float)
    R[:3, 3] = center
    return c.transform(R[:3, :].tolist())


def _half(m, n, off: float, side: int):
    """Manifold'un düzlemin `side` (+1 normal tarafı, −1 karşı) yanındaki yarısı."""
    a, b = m.split_by_plane(n.tolist(), off)
    return a if side > 0 else b


FUSE = 0.05     # çıkıntı hedef parçaya bu kadar gömülür: eş düzlemli yüzler kaynaşmayıp ayrı kabuk kalmasın


def _check_holes(holes, man, s: CutSettings) -> None:
    """Mıknatıs yuvaları: çevresinde ve dibinde ≥ MAGNET_WALL reçine kalmalı, yuvalar birbirine girmemeli
    (dar kapalı şekilde karşılıklı yuvalar tünel olurdu)."""
    probes = [(h, pr) for h, _, pr in holes if pr is not None]
    for h, pr in probes:
        if pr.volume() - (pr ^ man).volume() > 0.01:
            raise ValueError(f"Mıknatıs yuvası ({s.magnet_d:g}×{s.magnet_h:g} mm) parçanın dışına taşıyor ya da "
                             f"duvarı {MAGNET_WALL:g} mm'den ince kalıyor. Daha ince/küçük mıknatıs seçin ya da "
                             "yuvayı kalın yere alın.")
    for i in range(len(probes)):
        for j in range(i):
            if (probes[i][0] ^ probes[j][0]).volume() > 1e-6:
                raise ValueError(f"{j + 1}. ve {i + 1}. mıknatıs yuvası çakışıyor (karşılıklı yuvalar birleşir). "
                                 "Bölgeyi genişletin ya da daha ince mıknatıs seçin.")


def _move_material(src, dst, shape, clearance_shape, solid):
    """Erkek çıkıntı: `shape ∩ solid` (kesilmemiş model; boşluk dilimi dahil) hedefe eklenir,
    kaynaktan toleranslı `clearance_shape` çıkarılır."""
    return src - clearance_shape, dst + (shape ^ solid)


def _snap_shapes(c, w, r: float, depth: float, bulge: float, slit: float, tol: float):
    """Snap çıkıntısı ve yuvası (c'den w yönüne). Gövde 0–0.6·depth, ok başı r·(1+bulge)'den uca daralır,
    ortadan yarık esneme sağlar. Yuvada ok başı kadar geniş kilit boşluğu (alt kesim) var."""
    import manifold3d as mf
    rb, z1 = r * (1 + bulge), 0.6 * depth
    shaft = mf.Manifold.cylinder(z1 + FUSE, r, r, 32).translate((0, 0, -FUSE))
    head = mf.Manifold.cylinder(depth - z1, rb, r * 0.85, 32).translate((0, 0, z1))
    cut_slit = mf.Manifold.cube((slit, 2 * rb + 1, depth)).translate((-slit / 2, -rb - 0.5, 0.35 * depth + 0.01))
    peg = (shaft + head) - cut_slit
    clr = (mf.Manifold.cylinder(z1 + FUSE, r + tol, r + tol, 32).translate((0, 0, -FUSE))
           + mf.Manifold.cylinder(depth + tol - z1, rb + tol, rb + tol, 32).translate((0, 0, z1)))
    R = np.asarray(trimesh.geometry.align_vectors([0, 0, 1], w), float)
    R[:3, 3] = c
    return peg.transform(R[:3, :].tolist()), clr.transform(R[:3, :].tolist())


def _dovetail_profile(width: float, depth: float, angle: float, grow: float = 0.0) -> list[tuple[float, float]]:
    """Ray kesiti (u, w): her kenar `grow` kadar dışa ötelenir; eğik kanatta yatay pay grow/cos(açı)."""
    t, k = np.tan(np.radians(angle)), grow / np.cos(np.radians(angle))
    x = lambda y: width / 2 + k + y * t
    top = depth + grow
    return [(-x(-FUSE), -FUSE), (x(-FUSE), -FUSE), (x(top), top), (-x(top), top)]


def _dovetail_shape(mesh, n, o, width: float, depth: float, angle: float, side: int, grow: float = 0.0):
    """Kesitin uzun ekseni boyunca, ağırlık merkezinden geçen yamuk ray; düzlemden `side` yönüne `depth` uzanır.
    (ray manifold'u, rayın kesitte geçtiği ayrı bölge sayısı) döndürür."""
    import manifold3d as mf
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    sec = mesh.section(plane_origin=o, plane_normal=n)
    if sec is None:
        raise ValueError("Kesme düzlemi modeli kesmiyor")
    planar, to_3d = sec.to_2D()
    if not len(planar.polygons_full):
        raise ValueError("Kesit kapalı bir alan oluşturmuyor (model kapalı değil). Önce modeli onarın.")
    poly = max(planar.polygons_full, key=lambda q: q.area)
    flare = depth * np.tan(np.radians(angle))
    if poly.buffer(-(width / 2 + flare + grow)).is_empty:
        raise ValueError(f"Kesit {width:g} mm kırlangıç ray için fazla dar. Ray genişliğini küçültün ya da "
                         "Bağlantı: Pim seçin.")
    rect = np.asarray(poly.minimum_rotated_rectangle.exterior.coords)[:3]
    e1, e2 = rect[1] - rect[0], rect[2] - rect[1]
    d2 = e1 if np.linalg.norm(e1) >= np.linalg.norm(e2) else e2
    L = 2 * max(np.linalg.norm(e1), np.linalg.norm(e2))
    v = to_3d[:3, :2] @ (d2 / np.linalg.norm(d2))
    w = n * side
    u = np.cross(w, v)                                  # sağ el: X=u, Y=w, Z=v
    c2 = np.array([poly.centroid.x, poly.centroid.y])
    c = trimesh.transform_points([[c2[0], c2[1], 0.0]], to_3d)[0]
    xs = mf.CrossSection([_dovetail_profile(width, depth, angle, grow)])
    rail = mf.Manifold.extrude(xs, L).translate((0, 0, -L / 2))
    M = np.eye(4)
    M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = u, w, v, c
    dn = d2 / np.linalg.norm(d2) * L
    hit = LineString([c2 - dn, c2 + dn]).intersection(unary_union(list(planar.polygons_full)))
    return rail.transform(M[:3, :].tolist()), len(getattr(hit, "geoms", [hit]))


def _lay_flat(part: trimesh.Trimesh, face_dir) -> trimesh.Trimesh:
    """Kesik yüzün dış normali `face_dir` → −Z olacak biçimde döndür, plakaya indir."""
    part = part.copy()
    part.apply_transform(trimesh.geometry.align_vectors(face_dir, [0, 0, -1]))
    part.apply_translation((0, 0, -part.bounds[0][2]))
    return part


def _connectors(mesh, s: CutSettings, n, o, off: float):
    """Bağlantı geometrisi (manifold): pim noktaları, (çıkıntı, boşluk) çiftleri, (yuva, ayrı pim) çiftleri, bilgi notu."""
    g = s.cut_gap
    pts, holes, note = [], [], ""
    if s.connector in POINT_CONNECTORS:
        if s.manual_pins:
            margin = (s.pin_d / 2 * (1 + s.snap_bulge) + s.tolerance if s.connector == "snap"
                      else _placement_d(s) if s.connector == "magnet"
                      else _hole_radius(s.pin_d / 2, s.tolerance, s.pin_shape))    # yuvanın çevrel yarıçapı
            pts = check_pins(mesh, n, o, s.manual_pins, margin)
        else:
            pts = pin_points(mesh, n, o, _placement_d(s), s.max_pins)
        if not pts:     # ör. boşaltılmış parçada kesit ince bir duvar halkası: pim sessizce atlanmasın
            raise ValueError(f"Kesit {_what(s)} için fazla ince (yuva, kesit kenarından yeterince içeride "
                             f"olmalı). {_smaller(s)} ya da Bağlantı: Yok seçin.")
    side = 1 if s.plug_side == "b" else -1          # b'nin çıkıntısı a tarafına (normal yönü) uzanır
    males = []                                      # (çıkıntı, toleranslı boşluk)
    sh = -side * g / 2                              # çıkıntı hedef parçanın yüzünden başlar
    if s.connector in POINT_CONNECTORS:
        for p in pts:
            m, h = _point_connector(s, p, n, off)
            males += m
            holes += h
    elif s.connector == "dovetail":
        args = (mesh, n, o + n * sh, s.dovetail_width, s.dovetail_depth + g, s.dovetail_angle, side)
        rail, regions = _dovetail_shape(*args)
        males.append((rail, _dovetail_shape(*args, grow=s.tolerance)[0]))
        if regions > 1:
            note = (f"Ray kesitte {regions} ayrı bölgeden geçiyor (ör. içi boş parça); her bölgede ayrı oyuk "
                    "ve çıkıntı açılır.")
    return pts, males, holes, side, note


POINT_CONNECTORS = ("pin", "plug", "snap", "magnet")


def _placement_d(s: CutSettings) -> float:
    """Yerleşim payı: bağlantı merkezi kesit kenarından en az bu kadar içeride (pin_points/kenar denetimi)."""
    if s.connector == "magnet":
        return s.magnet_d / 2 + s.tolerance + 3.6          # yuva + kutup noktaları (rp+3.3) + duvar
    return s.pin_d


MAGNET_WALL = 0.8   # mm: yuvanın dibinde ve çevresinde kalması gereken en ince reçine duvarı


def _magnet_pocket(s: CutSettings, p, n, off: float, e=None):
    """Karşılıklı mıknatıs yuvaları (iki parçaya h + gömme derinlik) + kutup işareti: parça 1'de 1, parça 2'de 2
    nokta (aynı noktalı parçadaki mıknatıslar aynı yönde takılır, karşı parça ters)."""
    import manifold3d as mf
    g, depth = s.cut_gap, s.magnet_h + s.magnet_recess
    rp = s.magnet_d / 2 + s.tolerance
    pocket = _prism(p, n, rp, 2 * depth + g)
    if e is None:                                # çizgi kesimde perde yönü verilir (yüz o yönde hep düz)
        e = np.cross(n, [0.0, 0.0, 1.0] if abs(n[2]) < 0.9 else [1.0, 0.0, 0.0])
    e = np.asarray(e, float) / np.linalg.norm(e)
    for side, count in ((1, 1), (-1, 2)):
        for k in range(count):
            c = p + n * side * g / 2 + e * (rp + 1.0 + 1.8 * k)       # 0.8 mm ara: iki nokta birleşmesin
            # yüzü FUSE kadar geçer: eş düzlemli kapak boolean'da film/kırık gövde bırakıyordu
            pocket = pocket + _half(_prism(c, n, 0.5, 1.0 + 2 * FUSE), n, off + side * g / 2 - side * FUSE, side)
    return pocket


def _point_connector(s: CutSettings, p, n, off: float, e=None):
    """Tek pim noktası için ((çıkıntı, boşluk) listesi, (yuva, ayrı pim) listesi). n: parça 1'e bakan yüz normali,
    off = n·(kesik yüz üzerindeki nokta). Düz ve çizgi kesim ortak kullanır."""
    g = s.cut_gap
    side = 1 if s.plug_side == "b" else -1
    sh = -side * g / 2
    r_hole = _hole_radius(s.pin_d / 2, s.tolerance, s.pin_shape)
    h_taper = _hole_taper(s.pin_d / 2, s.tolerance, s.pin_shape, s.taper)
    if s.connector == "plug":
        c = p + n * sh
        return [(_half(_prism(c, n, s.pin_d / 2, 2 * (s.pin_depth + g), s.pin_shape, s.taper),
                       n, off + sh - side * FUSE, side),
                 _half(_prism(c, n, r_hole, 2 * (s.pin_depth + g + s.tolerance), s.pin_shape, h_taper),
                       n, off + sh - side * FUSE, side))], []   # yuva da yüzü delip geçsin (eş düzlem kalmasın)
    if s.connector == "magnet":
        rp, depth = s.magnet_d / 2 + s.tolerance, s.magnet_h + s.magnet_recess
        probe = _prism(p, n, rp + MAGNET_WALL, 2 * (depth + MAGNET_WALL) + s.cut_gap)   # duvar payı denetimi
        return [], [(_magnet_pocket(s, p, n, off, e), None, probe)]
    if s.connector == "snap":
        return [_snap_shapes(p + n * sh, n * side, s.pin_d / 2, s.pin_depth + g, s.snap_bulge, s.snap_slit,
                             s.tolerance)], []
    return [], [(_prism(p, n, r_hole, 2 * (s.pin_depth + s.tolerance) + g, s.pin_shape, h_taper),
                 _prism(p, n, s.pin_d / 2, 2 * s.pin_depth - 0.2 + g, s.pin_shape, s.taper), None)]


def connector_preview(mesh: trimesh.Trimesh, s: CutSettings) -> list[trimesh.Trimesh]:
    """Kesmeden önce gösterilecek pim/çıkıntı/ray şekilleri (dünya koordinatı, modelle kırpılmış).
    Önizleme hata vermez: geçersiz ayarda boş liste (hata mesajı Kes'e basınca gösterilir)."""
    if s.path or s.connector == "none":          # çizgi kesimde bağlantı yok
        return []
    try:
        n, o = plane(s)
        man = _manifold_or_repair(mesh)
        _pts, males, holes, _side, _note = _connectors(mesh, s, n, o, float(np.dot(n, o)))
        out = [_from_manifold(peg ^ man) for peg, _ in males] + \
            [_from_manifold(pin if pin is not None else hole ^ man) for hole, pin, _ in holes]
        return [m for m in out if len(m.faces)]
    except ValueError:
        return []


MIN_STEP = 0.5   # mm: çizgi noktaları arasında en kısa adım (uç titremesi kesim yönünü çevirmesin)


def chaikin(pts: np.ndarray, closed: bool, iters: int = 3) -> np.ndarray:
    """Köşe kesme yumuşatması; açık çizgide uç noktalar korunur."""
    for _ in range(iters):
        p = np.vstack([pts, pts[:1]]) if closed else pts
        q = np.empty((2 * (len(p) - 1), p.shape[1]))
        q[0::2], q[1::2] = 0.75 * p[:-1] + 0.25 * p[1:], 0.25 * p[:-1] + 0.75 * p[1:]
        pts = q if closed else np.vstack([pts[:1], q, pts[-1:]])
    return pts


def _path_region(q2: np.ndarray, closed: bool, R: float):
    """Düzlem 2B çerçevesinde parça 1 bölgesi: kapalı çizginin içi ya da açık çizginin solu (uçları uzatılmış)."""
    from shapely.geometry import LineString, Polygon, Point, box
    from shapely.ops import split
    if closed:
        poly = Polygon(q2)
        if not poly.exterior.is_simple:          # papyon: buffer(0) bir yarısını sessizce atardı
            raise ValueError("Kapalı şekil kendini kesiyor. Noktaları kenarlar kesişmeyecek sırayla koyun.")
        if not poly.is_valid or poly.area < 1e-9:
            raise ValueError("Kapalı şekil alan oluşturmuyor (noktalar aynı çizgide).")
        return poly
    d0, d1 = q2[1] - q2[0], q2[-1] - q2[-2]
    ext = np.vstack([q2[0] - d0 / np.linalg.norm(d0) * 3 * R, q2, q2[-1] + d1 / np.linalg.norm(d1) * 3 * R])  # kareyi aşar
    if not LineString(ext).is_simple:            # uzatılmış uçlar dahil: yanlış bölge ve bozuk parça olurdu
        raise ValueError("Çizgi kendini kesiyor (uçlar kendiliğinden uzatılır). Çizgiyi açık ve kesişmesiz çizin.")
    pieces = list(split(box(-R, -R, R, R), LineString(ext)).geoms)
    if len(pieces) < 2:
        raise ValueError("Çizgi kesme alanını ikiye bölmüyor (kendini kesiyor olabilir).")
    left = Point(*((q2[0] + q2[1]) / 2 + np.array([-d0[1], d0[0]]) / np.linalg.norm(d0) * 1e-3))
    return next((g for g in pieces if g.contains(left)), pieces[0])


def _extrude_region(region, u, v, n, o, R: float):
    """2B bölgeyi düzlem normali boyunca ±R ekstrüde eder (dünya)."""
    import manifold3d as mf
    if region.is_empty:
        return mf.Manifold()
    polys = getattr(region, "geoms", [region])
    loops = [np.asarray(ring.coords)[:-1].tolist() for g in polys for ring in [g.exterior, *g.interiors]]
    m = mf.Manifold.extrude(mf.CrossSection(loops, mf.FillRule.EvenOdd), 2 * R).translate((0, 0, -R))
    M = np.eye(4)
    M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = u, v, n, o
    return m.transform(M[:3, :].tolist())


def _path_cut(mesh: trimesh.Trimesh, s: CutSettings) -> CutResult:
    """Çizgi / kapalı şekil kesim: düzlemdeki çizgi normal boyunca modelin tamamını geçen bir perde olur."""
    pts = np.asarray(s.path, float)
    n, o = plane(s)
    u = np.cross(n, [0.0, 0.0, 1.0] if abs(n[2]) < 0.9 else [1.0, 0.0, 0.0])
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    keep = []                                    # çift tık / titreme: öncekine MIN_STEP'ten yakın noktalar atılır
    for q in np.c_[(pts - o) @ u, (pts - o) @ v]:
        if not keep or np.linalg.norm(q - keep[-1]) > MIN_STEP:
            keep.append(q)
    if s.path_closed and len(keep) > 1 and np.linalg.norm(keep[-1] - keep[0]) <= MIN_STEP:
        keep.pop()
    need = 3 if s.path_closed else 2
    if len(keep) < need:
        raise ValueError(f"Çizgi kesim için birbirinden ayrı en az {need} nokta gerekli.")
    q2 = np.asarray(keep)
    raw = q2                                     # bağlantılar kullanıcının düz parçalarına konur
    if s.path_smooth and len(q2) >= 3:
        q2 = chaikin(q2, s.path_closed)
    man = _manifold_or_repair(mesh)
    R = 2 * (float(np.linalg.norm(mesh.extents)) + float(np.abs(q2).max()) + float(np.linalg.norm(mesh.centroid - o)))
    region = _path_region(q2, s.path_closed, R)
    g = s.cut_gap
    if g and region.buffer(-g / 2).is_empty:
        raise ValueError(f"Yüz boşluğu ({g:g} mm) kapalı şekilden büyük; boşluğu küçültün.")
    a = man ^ _extrude_region(region.buffer(-g / 2) if g else region, u, v, n, o, R)
    b = man - _extrude_region(region.buffer(g / 2) if g else region, u, v, n, o, R)
    if a.is_empty() or b.is_empty():
        raise ValueError("Çizgi modeli kesmiyor")
    pins, pts, note = [], [], ""
    if s.connector == "dovetail":
        note = "Çizgi kesimde kırlangıç ray desteklenmez; bağlantısız kesildi."
    elif s.connector in POINT_CONNECTORS:
        a, b, pins, pts = _path_connectors(mesh, man, s, a, b, raw, region, u, v, n, o, R)
    return CutResult([_from_manifold(a), _from_manifold(b)], pins, pts, n, o, note)


def _path_connectors(mesh, man, s: CutSettings, a, b, raw, region, u, v, n, o, R: float):
    """Çizgi kesimde bağlantılar: her düz parçanın perde yüzüne, yüz normaline (parça 1'e doğru) dik pimler.
    Yumuşatılmış eğride düz kalan yalnız parçanın ortası (Chaikin 3 tur → uzunluğun 1/8'i)."""
    from shapely.geometry import MultiPoint, Point
    segs = list(zip(raw[:-1], raw[1:])) + ([(raw[-1], raw[0])] if s.path_closed else [])
    frac = 1 / 8 if s.path_smooth and len(raw) >= 3 else 1.0
    side = 1 if s.plug_side == "b" else -1
    pins, pts, all_holes = [], [], []
    for s0, s1 in segs:
        L = float(np.linalg.norm(s1 - s0))
        d2 = (s1 - s0) / L
        left, mid = np.array([-d2[1], d2[0]]), (s0 + s1) / 2
        if not region.contains(Point(*(mid + left * 1e-3))):   # normal parça 1'e (bölgeye) baksın
            left = -left
        m3, d3, mid3 = u * left[0] + v * left[1], u * d2[0] + v * d2[1], o + u * mid[0] + v * mid[1]
        sec = mesh.section(plane_origin=mid3, plane_normal=m3)
        if sec is None:
            continue
        planar, T = sec.to_2D()
        # yumuşak eğride düz kısım kısa: parça ortası eğrinin üstünde ve teğet orada parça yönü; pim çevresinde
        # eğrinin sapması r²/2ρ mertebesinde (≪ tolerans) → şerit en az pim çapını alacak kadar açılır
        half = min(L / 2, max(L * frac / 2, 1.2 * _placement_d(s)))
        corners = [mid3 + d3 * t + n * h for t in (-half, half) for h in (-R, R)]
        strip = MultiPoint(trimesh.transform_points(corners, np.linalg.inv(T))[:, :2]).convex_hull
        polys = []
        for poly in planar.polygons_full:
            cut_poly = poly.intersection(strip)
            polys += [q for q in getattr(cut_poly, "geoms", [cut_poly]) if q.geom_type == "Polygon" and not q.is_empty]
        for p2 in _pins_in_polys(polys, _placement_d(s), s.max_pins):
            p3 = trimesh.transform_points([[p2[0], p2[1], 0.0]], T)[0]
            pts.append(p3)
            males, holes = _point_connector(s, p3, m3, float(np.dot(m3, mid3)), e=n)
            for peg, clr in males:
                if side > 0:
                    a, b = _move_material(a, b, peg, clr, man)
                else:
                    b, a = _move_material(b, a, peg, clr, man)
            all_holes += holes
            for hole, pin, _ in holes:
                a, b = a - hole, b - hole
                if pin is not None:
                    pins.append(_from_manifold(pin))
    if not pts:
        raise ValueError(f"Çizgi kesimde {_what(s)} için yeterince geniş düz bölüm yok (düz parçanın içinde kenardan "
                         f"yeterince uzakta olmalı). {_smaller(s)}, düz parçaları uzatın ya da Bağlantı: Yok seçin.")
    _check_holes(all_holes, man, s)
    return a, b, pins, pts


def _what(s: CutSettings) -> str:
    return f"Ø{s.magnet_d:g} mm mıknatıs" if s.connector == "magnet" else f"Ø{s.pin_d:g} mm pim"


def _smaller(s: CutSettings) -> str:
    return "Daha küçük mıknatıs seçin" if s.connector == "magnet" else "Pim Ø'ını küçültün"


def cut(mesh: trimesh.Trimesh, s: CutSettings) -> CutResult:
    """Dünya koordinatındaki mesh'i keser. Parçalardan biri boşsa (düzlem modeli kesmiyor) ValueError."""
    if s.path:
        return _path_cut(mesh, s)
    n, o = plane(s)
    man = _manifold_or_repair(mesh)
    off = float(np.dot(n, o))
    g = s.cut_gap
    pos = man.split_by_plane(n.tolist(), off + g / 2)[0]
    neg = man.split_by_plane(n.tolist(), off - g / 2)[1]
    if pos.is_empty() or neg.is_empty():
        raise ValueError("Kesme düzlemi modeli kesmiyor")
    pts, males, holes, side, note = _connectors(mesh, s, n, o, off)
    pins = []
    for peg, clr in males:
        if side > 0:
            pos, neg = _move_material(pos, neg, peg, clr, man)
        else:
            neg, pos = _move_material(neg, pos, peg, clr, man)
    _check_holes(holes, man, s)
    for hole, pin, _ in holes:
        pos, neg = pos - hole, neg - hole
        if pin is not None:
            pins.append(_from_manifold(pin))
    a, b = _from_manifold(pos), _from_manifold(neg)
    if s.lay_flat:
        # çıkıntı taşıyan parça kesik yüzü yukarı yatar (çıkıntı plakaya gömülmesin)
        male = s.connector in ("plug", "snap", "dovetail")
        up_a, up_b = male and s.plug_side == "a", male and s.plug_side == "b"
        a, b = _lay_flat(a, n if up_a else -n), _lay_flat(b, -n if up_b else n)
        laid = []
        for pin in pins:                      # pimler yatık basılır: eksen plakaya paralel
            q = pin.copy()
            q.apply_transform(trimesh.geometry.align_vectors(n, [1, 0, 0]))
            q.apply_translation((0, 0, -q.bounds[0][2]))
            laid.append(q)
        pins = laid
    return CutResult([a, b], pins, pts, n, o, note)
