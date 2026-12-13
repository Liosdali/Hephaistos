"""Reçine pozlama kalibrasyon parçası (özgün tasarım).

Yeni reçine profilleri "başlangıç değeri" olduğu için, kullanıcı pozlamayı bu parçayı basıp ayarlar:
  - Pim dizisi (Ø 0.3…1.2 mm): en ince sağlam basılan pim → az pozlama sınırı (kopuyorsa pozlama düşük)
  - Delik dizisi (Ø 0.4…2.0 mm, tabandan): en küçük açık kalan delik → fazla pozlama sınırı (kapanıyorsa yüksek)
  - İnce duvarlar (0.2…1.0 mm): en ince ayakta kalan duvar
  - Kademeli çıkıntı (1…5 mm, desteksiz): sarkma/çökme gözlemi
Ölçüler `features` sözlüğünde döner; arayüz/kılavuz bunları etiketler. Taban plakaya oturur (z = 0).
"""
from __future__ import annotations

import trimesh

from .holes import _from_manifold

PINS = (0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.2)
HOLES = (0.4, 0.6, 0.8, 1.0, 1.4, 2.0)
WALLS = (0.2, 0.3, 0.4, 0.6, 0.8, 1.0)
LEDGES = (1.0, 2.0, 3.0, 4.0, 5.0)


def calibration_part(base=(40.0, 24.0, 2.0), feature_height: float = 5.0) -> tuple[trimesh.Trimesh, dict]:
    """Kalibrasyon parçasını üretir. Döner: (su geçirmez mesh, özellik konumları)."""
    import manifold3d as mf

    bx, by, bz = base
    body = mf.Manifold.cube((bx, by, bz))
    features: dict = {"pins": [], "holes": [], "walls": [], "ledges": []}
    x = 3.0  # 1. sıra: pimler (y = 4)
    for d in PINS:
        body = body + mf.Manifold.cylinder(feature_height, d / 2, d / 2, 24).translate((x, 4.0, bz))
        features["pins"].append((d, (x, 4.0)))
        x += 5.0
    x = 3.5  # 2. sıra: tabandan geçen delikler (y = 10)
    for d in HOLES:
        body = body - mf.Manifold.cylinder(bz + 2, d / 2, d / 2, 32).translate((x, 10.0, -1))
        features["holes"].append((d, (x, 10.0)))
        x += 6.0
    x = 3.0  # 3. sıra: ince duvarlar (y = 15..19)
    for t in WALLS:
        body = body + mf.Manifold.cube((t, 4.0, feature_height)).translate((x, 15.0, bz))
        features["walls"].append((t, (x, 15.0)))
        x += 5.5
    col_x, col_y = bx - 4.0, 2.0  # sağ kenarda sütun + desteksiz basamaklar
    body = body + mf.Manifold.cube((2.0, 2.0, feature_height + 4)).translate((col_x, col_y, bz))
    for k, length in enumerate(LEDGES):
        z = bz + 1.5 + k * 1.2
        body = body + mf.Manifold.cube((2.0, length, 0.6)).translate((col_x, col_y + 2.0, z))
        features["ledges"].append((length, z))
    return _from_manifold(body), features


LADDER_HOLES = (0.6, 0.8, 1.0, 1.5)      # her bantta y ekseni boyunca yatay delikler (aşırı pozlamada kapanır)
LADDER_FINS = (0.2, 0.3, 0.4, 0.6)       # blok yan yüzüne bitişik ince kanatlar (az pozlamada kopar/incelir)
LADDER_BLOCK = (10.0, 8.0)               # kumpasla ölçülecek blok (X genişlik, Y derinlik)


def default_ladder_exposures(resin, k: int = 6) -> list[float]:
    """Reçinenin önerilen aralığını (yoksa pozlama ±%20) %20 genişleterek k adım; BÜYÜKTEN küçüğe (alttan üste).
    Az pozlanan bant kopsa bile altındakiler kalır ve kopma noktası alt sınırı gösterir."""
    rng = resin.get("exposure_range_s") if hasattr(resin, "get") else None
    e = float(resin["exposure_s"])
    lo, hi = (float(rng[0]), float(rng[1])) if rng else (e * 0.8, e * 1.2)
    lo, hi = lo * 0.8, hi * 1.2
    step = (hi - lo) / max(1, k - 1)
    vals = [round((lo + i * step) * 20) / 20 for i in range(k)]   # 0.05 s adım
    return sorted({max(0.3, v) for v in vals}, reverse=True)


def exposure_ladder(exposures: list[float], band_mm: float = 3.0, base_mm: float = 2.0
                    ) -> tuple[trimesh.Trimesh, list[tuple[float, float, float]]]:
    """Pozlama merdiveni (özgün tasarım): taban + her biri `band_mm` yüksekliğinde bantlardan oluşan kule.
    Her bant: blok (genişlik ölçümü), yatay delikler, bitişik ince kanatlar; bant sınırlarında 0.3 mm oluk,
    sol yüzde bant numarası kadar küçük çıkıntı. Döner: (mesh, [(z0, z1, pozlama), …]) — z0/z1 bant sınırları."""
    import manifold3d as mf

    k = len(exposures)
    if not 1 <= k <= 8:
        raise ValueError("1–8 bant olmalı")
    bw, bd = LADDER_BLOCK
    x0, y0 = 3.0, 4.0
    height = k * band_mm
    body = mf.Manifold.cube((20.0, 16.0, base_mm))
    body = body + mf.Manifold.cube((bw, bd, height)).translate((x0, y0, base_mm))
    for j, t in enumerate(LADDER_FINS):                       # sağ yüzde kanatlar (tam boy, bloğa bitişik)
        body = body + mf.Manifold.cube((2.5, t, height)).translate((x0 + bw, y0 + 1.0 + 2.0 * j, base_mm))
    bands = []
    for b, e in enumerate(exposures):
        z0 = base_mm + b * band_mm
        zc = z0 + band_mm / 2
        for d, x in zip(LADDER_HOLES, (1.5, 3.8, 6.2, 8.4)):  # y boyunca delikler, bant ortasında
            hole = mf.Manifold.cylinder(bd + 2, d / 2, d / 2, 24).rotate((-90, 0, 0)).translate((x0 + x, y0 - 1, zc))
            body = body - hole
        for n in range(b + 1):                                 # sol yüzde bant numarası kadar çıkıntı
            body = body + mf.Manifold.cube((0.5, 0.5, 0.8)).translate((x0 - 0.5, y0 + 0.6 + 0.95 * n, zc - 0.4))
        if b:                                                  # bant sınırında oluk (bloğu çevreler)
            ring = (mf.Manifold.cube((bw + 0.6, bd + 0.6, 0.3)).translate((x0 - 0.3, y0 - 0.3, z0 - 0.15))
                    - mf.Manifold.cube((bw - 0.6, bd - 0.6, 0.3)).translate((x0 + 0.3, y0 + 0.3, z0 - 0.15)))
            body = body - ring
        bands.append((z0, z0 + band_mm, float(e)))
    return _from_manifold(body), bands


def export_ladder(path, printer, resin, exposures: list[float] | None = None, progress=None, band_mm: float = 3.0):
    """Merdiveni plakanın ortasına koyup bant pozlamalı .goo yazar. Döner: (GooFile, bantlar)."""
    from .slicing.export_goo import export_goo
    exposures = exposures or default_ladder_exposures(resin)
    mesh, bands = exposure_ladder(exposures, band_mm=band_mm)
    W, H, _ = printer.build_volume
    lo, hi = mesh.bounds
    mesh.apply_translation((W / 2 - (lo[0] + hi[0]) / 2, H / 2 - (lo[1] + hi[1]) / 2, -lo[2]))
    nb_mm = (resin["bottom_layers"] + resin.get("transition_layers", 0)) * resin["layer_thickness_mm"]
    if bands[0][0] < nb_mm:
        raise ValueError(f"taban ({bands[0][0]:g} mm) alt+geçiş katmanlarından ({nb_mm:g} mm) ince")
    g = export_goo(mesh, path, printer, resin, progress=progress, exposure_bands=bands)
    return g, bands


def describe_ladder(bands) -> str:
    return " · ".join(f"bant {i + 1} ({z0:g}–{z1:g} mm): {e:g} s" for i, (z0, z1, e) in enumerate(bands))


def describe(features: dict) -> str:
    return ("Pimler Ø " + ", ".join(f"{d:g}" for d, _ in features["pins"]) + " mm · "
            "Delikler Ø " + ", ".join(f"{d:g}" for d, _ in features["holes"]) + " mm · "
            "Duvarlar " + ", ".join(f"{t:g}" for t, _ in features["walls"]) + " mm · "
            "Çıkıntılar " + ", ".join(f"{L:g}" for L, _ in features["ledges"]) + " mm")


# ---------------------------------------------------------------- ölçü kalibrasyonu (özgün tasarım)
# Yöntem (UVtools "XYZ Accuracy" fikri, AmeraLabs'ın "pozlamayı değil telafiyi ayarla" önerisi): aynı özelliği
# İKİ boyutta basınca orantılı büzülme (ölçek) ile sabit kenar sapması (fazla kürlenme) ayrılır:
#   ölçülen = s·tasarım + 2·sapma  →  iki denklemden s ve sapma.
DIM_BLOCKS = {"A": (10.0, 10.0, 4.0), "B": (25.0, 20.0, 17.0)}   # (kenar, yükseklik, kare delik kenarı) mm
DIM_BRIDGE = (1.0, 8.0, 5.0)                                       # (köprü kalınlığı, açıklık, köprü altı z) mm
COMPENSATION_KEYS = ("xy_compensation", "shrinkage_pct", "z_bleed", "elephant_foot", "pixel_dimming")


def dimension_test() -> tuple[trimesh.Trimesh, dict]:
    """Ölçü testi: A ve B kare blokları (ortada kare delik) + 3 köprü. Tümü plakaya doğrudan oturur (desteksiz,
    tabansız): fil ayağı B'nin alt kenarında ölçülür, diğer ölçüler blok ortasından alınır."""
    import manifold3d as mf
    parts = []
    x = 0.0
    for name in ("A", "B"):
        side, h, hole = DIM_BLOCKS[name]
        blk = mf.Manifold.cube((side, side, h)) - mf.Manifold.cube((hole, hole, h + 2)).translate(
            ((side - hole) / 2, (side - hole) / 2, -1))
        parts.append(blk.translate((x, 0, 0)))
        x += side + 6.0
    t, gap, z = DIM_BRIDGE
    y = 0.0
    for k in range(3):                         # 3 köprü: ölçüm ortalaması
        for px in (x, x + 3.0 + gap):
            parts.append(mf.Manifold.cube((3.0, 5.0, z + t)).translate((px, y, 0)))
        parts.append(mf.Manifold.cube((gap + 6.0, 5.0, t)).translate((x, y, z)))
        y += 8.0
    body = parts[0]
    for q in parts[1:]:
        body = body + q
    feats = {"blocks": DIM_BLOCKS, "bridge": DIM_BRIDGE}
    return _from_manifold(body), feats


def uncompensated(resin):
    """Telafileri (XY, büzülme, Z sızma, fil ayağı, karartma) kapalı kopya: ölçüm ham davranışı göstersin."""
    from . import profiles
    return profiles.Resin({k: v for k, v in resin.data.items() if k not in COMPENSATION_KEYS})


def export_dimension_test(path, printer, resin, progress=None, compensated: bool = False):
    """Ölçü testini plaka ortasına koyup .goo yazar. Varsayılan telafisiz (kalibrasyon için); `compensated=True`
    profildeki telafilerle (doğrulama baskısı). Katman başına ayar kullanmaz."""
    from .slicing.export_goo import export_goo
    mesh, feats = dimension_test()
    W, H, _ = printer.build_volume
    lo, hi = mesh.bounds
    mesh.apply_translation((W / 2 - (lo[0] + hi[0]) / 2, H / 2 - (lo[1] + hi[1]) / 2, -lo[2]))
    g = export_goo(mesh, path, printer, resin if compensated else uncompensated(resin), progress=progress)
    return g, feats


CONNECTOR_COUPONS = (     # (bağlantı, pim şekli, tolerans) — sıra = yan yüzdeki çentik sayısı
    ("pin", "circle", 0.15), ("plug", "circle", 0.10), ("plug", "circle", 0.15), ("plug", "circle", 0.20),
    ("plug", "hex", 0.15), ("dovetail", "circle", 0.15), ("snap", "circle", 0.15),
    ("magnet", "circle", 0.10),
)


def notch_xs(w: float, count: int) -> list[float]:
    """Kupon numara çentiklerinin x merkezleri (−Y yüzünde): 1.6 mm aralık, bloğun içinde kalır."""
    return [-w / 2 + 1.6 + 1.6 * k for k in range(count)]


def connector_fit_test(gap: float = 4.0) -> tuple[trimesh.Trimesh, list[dict]]:
    """Kes bağlantılarının oturma testi: her kupon küçük bir blok, z ortasından kesilip yatırılır.
    Parçalar yıkamada karışmasın diye bloğun −Y yüzünde kupon numarası kadar dikey çentik var."""
    import numpy as np
    from .cut import CutSettings, cut
    rows, coupons, x, y, row_h = [], [], 0.0, 0.0, 0.0
    for i, (conn, shape, tol) in enumerate(CONNECTOR_COUPONS):
        w = 24.0 if conn == "dovetail" else 16.0
        block = trimesh.creation.box((w, 16.0, 12.0))
        for nx in notch_xs(w, i + 1):             # çentik: 0.8 geniş, 0.6 derin, tam boy (x yerleşim imleci, ezme)
            g = trimesh.creation.box((0.8, 1.2, 14.0))
            g.apply_translation((nx, -8.0, 0.0))
            block = block.difference(g)
        block.apply_translation((0, 0, 6.0))
        r = cut(block, CutSettings(axis="z", offset=6.0, connector=conn, pin_shape=shape, tolerance=tol))
        coupons.append({"notches": i + 1, "connector": conn, "shape": shape, "tolerance": tol, "pins": len(r.pins)})
        if i in (3, 6):                           # yeni sıra
            x, y, row_h = 0.0, y + row_h + gap, 0.0
        for m in [*r.parts, *r.pins]:
            m = m.copy()
            lo = m.bounds[0]
            m.apply_translation((x - lo[0], y - lo[1], -lo[2]))
            rows.append(m)
            x += m.extents[0] + gap
            row_h = max(row_h, m.extents[1])
        x += gap                                  # kuponlar arası fazladan boşluk
    mesh = trimesh.util.concatenate(rows)
    mesh.apply_translation(-np.array([*mesh.bounds[0][:2], 0.0]))
    return mesh, coupons


def export_connector_test(path, printer, progress=None, resin=None):
    """Bağlantı oturma testini plaka ortasına koyup .goo yazar (profildeki telafilerle; parçalar plakaya düz)."""
    from .slicing.export_goo import export_goo
    mesh, coupons = connector_fit_test()
    W, H, _ = printer.build_volume
    mesh.apply_translation((W / 2 - mesh.extents[0] / 2, H / 2 - mesh.extents[1] / 2, 0.0))
    return export_goo(mesh, path, printer, resin, progress=progress), coupons


SOCKET_COUPONS = (("magnet", "down"), ("magnet", "up"), ("pin", "down"), ("pin", "up"))


def socket_orientation_test(gap: float = 4.0, magnet=(6.0, 2.0, 0.10), pin=(3.0, 4.0, 0.15)
                            ) -> tuple[trimesh.Trimesh, list[dict]]:
    """Yuva yönü testi: aynı yuva ağzı plakaya bakarak (Kes'in yatırdığı gibi) ve yukarı bakarak. İlk katman taşması
    ve kaldırmada vantuz etkisi ağzı daraltıyor mu, kutup noktası doluyor mu? 16×16×6 blok, numara = çentik sayısı."""
    import numpy as np
    md, mh, mt = magnet
    pd, pdepth, pt = pin
    parts, coupons, x = [], [], 0.0
    for i, (kind, opening) in enumerate(SOCKET_COUPONS):
        block = trimesh.creation.box((16.0, 16.0, 6.0))
        block.apply_translation((0, 0, 3.0))
        for nx in notch_xs(16.0, i + 1):
            g = trimesh.creation.box((0.8, 1.2, 8.0))
            g.apply_translation((nx, -8.0, 3.0))
            block = block.difference(g)
        if kind == "magnet":
            r, depth = md / 2 + mt, mh
            cutters = [(r, depth, 0.0), (0.5, 0.5, r + 1.0)]          # yuva + kutup noktası (Kes'teki gibi)
        else:
            r, depth = pd / 2 + pt, pdepth + pt
            cutters = [(r, depth, 0.0)]
        for rad, dep, dx in cutters:
            cyl = trimesh.creation.cylinder(radius=rad, height=dep + 0.1, sections=64)
            z = (dep - 0.1) / 2 if opening == "down" else 6.0 - (dep - 0.1) / 2
            cyl.apply_translation((dx, 0.0, z))
            block = block.difference(cyl)
        block.apply_translation((x - block.bounds[0][0], -block.bounds[0][1], -block.bounds[0][2]))
        parts.append(block)
        x += block.extents[0] + gap
        coupons.append({"kind": kind, "opening": opening, "notches": i + 1})
    return trimesh.util.concatenate(parts), coupons


def export_socket_test(path, printer, progress=None, resin=None):
    """Yuva yönü testini plaka ortasına koyup .goo yazar."""
    from .slicing.export_goo import export_goo
    mesh, coupons = socket_orientation_test()
    W, H, _ = printer.build_volume
    mesh.apply_translation((W / 2 - mesh.extents[0] / 2, H / 2 - mesh.extents[1] / 2, 0.0))
    return export_goo(mesh, path, printer, resin, progress=progress), coupons


SOCKET_GUIDE = """Yuva yönü testi — yuva ağzı plakaya mı, yukarı mı?
Kes aracı parçaları kesik yüzü aşağı yatırır: yuvaların ağzı plakaya bakar. İlk katmanların fazla pozlaması ağzı
daraltabilir, kaldırmada yuva vantuz gibi çekebilir. Bu test aynı yuvayı iki yönde basar (16×16×6 mm bloklar,
numara = yan yüzdeki çentik sayısı):
  1 çentik: 6×2 mm mıknatıs yuvası (0.10 mm pay) + kutup noktası, ağzı PLAKAYA
  2 çentik: aynısı, ağzı YUKARI
  3 çentik: Ø3 pim yuvası (0.15 mm pay, 4 mm), ağzı PLAKAYA
  4 çentik: aynısı, ağzı YUKARI
Yıka, kürle, sonra karşılaştır:
  - Mıknatısı (ve bağlantı testindeki Ø3 pimi ya da 3 mm matkap ucunu) iki yuvaya da tak.
  - Plakaya bakan yuva belirgin şekilde sıkı / girmiyor, yukarı bakan rahatsa: ilk katman taşması var. Ya Plaka
    Tanımları'nda fil ayağı telafisini artırın ya da yuvalı parçaları yüzü yukarı basın (söyleyin, seçenek eklenir).
  - Plakaya bakan yuvanın ağzında çökme, çatlak ya da plakada kopma izi: vantuz etkisi.
  - Kutup noktası 1'de görünmüyor (dolmuş), 2'de görünüyorsa: nokta ilk katmanda kayboluyor.
  - İki yön aynıysa: mevcut yatırma uygun, değişiklik gerekmez."""


CONNECTOR_GUIDE = """Kes bağlantıları — oturma testi
Her kupon 16×16×12 mm (kırlangıç 24×16×12) bir blok; ortasından kesildi, iki yarısı plakaya düz yatırıldı.
Kupon numarası = bloğun yan yüzündeki dikey çentik sayısı (iki yarıda da aynı).
  1 çentik: Pim (ayrı daire pim Ø3, 2 adet yatık basılır), tolerans 0.15 mm
  2 çentik: Geçme, daire Ø3, tolerans 0.10 mm
  3 çentik: Geçme, daire Ø3, tolerans 0.15 mm
  4 çentik: Geçme, daire Ø3, tolerans 0.20 mm
  5 çentik: Geçme, altıgen Ø3 (köşe), tolerans 0.15 mm
  6 çentik: Kırlangıç ray 6 mm / 3 mm / 15°, tolerans 0.15 mm (yandan kaydırarak takılır)
  7 çentik: Snap (yarıklı, ok başlı Ø3 pim), tolerans 0.15 mm — takılınca kilitlenmeli; kırılırsa reçine için
            uygun değil, Geçme kullanın
  8 çentik: Mıknatıs yuvası 6×2 mm, çapta 0.10 mm pay — mıknatıs elle bastırınca girip düşmemeli; gevşekse
            yapıştırın, girmiyorsa Tolerans'ı artırın. Kutup: tek noktalı yarıda N, iki noktalıda S dışarı
Yıka, tam kürle, sonra her kuponu elle birleştir:
  - Zorlamadan, hafif bastırınca oturuyor ve sallanmıyor → doğru tolerans.
  - Girmiyor → tolerans artmalı; boşta sallanıyor → azalmalı.
Geçme 2-3-4 karşılaştırması en iyi toleransı verir; Kes panelindeki Tolerans alanına onu girin."""


DIM_GUIDE = """Ölçü kalibrasyonu — nasıl ölçülür
Baskı telafiler KAPALI basılır (XY, büzülme, Z sızma, fil ayağı, karartma): ölçüm reçinenin ham davranışıdır.
Yıka, tam kürle, oda sıcaklığına gelince kumpasla ölç (her ölçüyü 2-3 kez alıp ortalamasını gir).
  A: küçük blok (10×10×10 mm, ortada 4×4 kare delik)  ·  B: büyük blok (25×25×20 mm, ortada 17×17 kare delik)
  - A/B dış X ve Y: bloğun ORTA yüksekliğinden (tabandaki taşmayı katmadan)
  - A/B kare delik: deliğin içinden, orta yükseklikte (kumpasın iç çeneleri)
  - A/B yükseklik: plakaya değen yüzden üst yüze
  - B taban kenarı X: bloğun EN ALT 0.5 mm'sinden dış X (fil ayağı)
  - Köprü kalınlığı: iki direk arasındaki 1.0 mm köprünün ortasından (3 köprünün ortalaması)
Hephaistos → Plaka Tanımları → Ölçümleri gir… ile değerleri girin; telafiler hesaplanıp alanlara yazılır.
Sonra aynı testi telafili basıp (doğrulama) tekrar ölçün; tasarım ölçülerine ±0.05 mm yaklaşmalı."""


MEASURE_FIELDS = (                        # (anahtar, etiket) — kumpasla, kürleme sonrası
    ("a_x", "A dış X"), ("a_y", "A dış Y"), ("a_hole", "A kare delik"), ("a_z", "A yükseklik"),
    ("b_x", "B dış X"), ("b_y", "B dış Y"), ("b_hole", "B kare delik"), ("b_z", "B yükseklik"),
    ("b_foot", "B taban kenarı X (en alt)"), ("bridge", "Köprü kalınlığı (ortası)"),
)


def compute_compensation(m: dict, printer=None, bottom_layers: int = 4) -> tuple[dict, list[str]]:
    """Ölçümlerden (mm) reçine profili telafileri. Eksik/0 ölçüm ilgili ayarı atlar. Döner: (profil alanları, notlar).

    XY: s = (B−A)/(25−10), sapma = (A − s·10)/2 → shrinkage_pct = (1−s)·100, outer_mm = −sapma.
    Delik: deliğin kenar başına daralması (s·tasarım − ölçülen)/2 → hole_mm (iki deliğin ortalaması).
    Z: sz = (Bz−Az)/(20−10) → z yüzdesi. Köprü: fazla kalınlık → z_bleed.depth_mm.
    Fil ayağı: (taban − orta)/2 → piksel; ilk `bottom_layers` katman."""
    (sa, ha, da), (sb, hb, db) = DIM_BLOCKS["A"], DIM_BLOCKS["B"]
    out: dict = {}
    notes: list[str] = []
    g = lambda k: float(m.get(k) or 0.0)
    s_axes, offs = [], []
    for ax in "xy":
        A, B = g(f"a_{ax}"), g(f"b_{ax}")
        if A > 0 and B > 0:
            s = (B - A) / (sb - sa)
            s_axes.append(s)
            offs.append((A - s * sa) / 2)
    if s_axes:
        sx = s_axes[0]
        sy = s_axes[-1]
        out["shrinkage_pct"] = {"x": round((1 - sx) * 100, 3), "y": round((1 - sy) * 100, 3)}
        off = sum(offs) / len(offs)
        out["xy_compensation"] = {"outer_mm": round(-off, 3), "hole_mm": 0.0}
        notes.append(f"XY ölçek {sx:.4f}/{sy:.4f}, kenar sapması {off:+.3f} mm")
        s = sum(s_axes) / len(s_axes)
        holes = [(s * d - g(k)) / 2 for k, d in (("a_hole", da), ("b_hole", db)) if g(k) > 0]
        if holes:
            out["xy_compensation"]["hole_mm"] = round(sum(holes) / len(holes), 3)
            notes.append(f"delik kenar başına {sum(holes) / len(holes):+.3f} mm daralmış")
    if g("a_z") > 0 and g("b_z") > 0:
        sz = (g("b_z") - g("a_z")) / (hb - ha)
        out.setdefault("shrinkage_pct", {})["z"] = round((1 - sz) * 100, 3)
        notes.append(f"Z ölçek {sz:.4f}")
    if g("bridge") > 0:
        extra = g("bridge") - DIM_BRIDGE[0]
        out["z_bleed"] = {"depth_mm": round(max(0.0, extra), 3)}
        notes.append(f"köprü {extra:+.3f} mm kalın")
    if g("b_foot") > 0 and g("b_x") > 0:
        flare = (g("b_foot") - g("b_x")) / 2
        px = printer.pixel_mm[0] if printer is not None else 0.019
        n = max(0, int(round(flare / px)))
        if n:
            out["elephant_foot"] = {"layers": int(bottom_layers), "pixels": n}
        notes.append(f"fil ayağı kenar başına {flare:+.3f} mm ({n} px)")
    return out, notes


def apply_compensation(resin, comp: dict):
    """Hesaplanan alanları reçine profiline yazar (iç içe sözlükler birleştirilir). Yeni Resin döner."""
    from . import profiles
    data = dict(resin.data)
    for k, v in comp.items():
        data[k] = {**(data.get(k) or {}), **v} if isinstance(v, dict) else v
    return profiles.Resin(data)
