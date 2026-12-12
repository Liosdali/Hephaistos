"""Dilimlenmiş plaka → .goo dosyası (Saturn 3 Ultra).

Katman parametreleri Tango 4.0.24 çıktısıyla aynı mantıkta üretilir (Meka-D.va_3.goo):
  - katman i'nin z'si (i+1) × kalınlık
  - ilk `bottom_layers` katman alt pozlama; ardından `transition_layers` adımda doğrusal geçiş
    (pozlama_j = alt − (j+1)·(alt−normal)/T, 2 ondalık); sonra normal pozlama
  - iki aşamalı kaldırma/geri dönüş, bekleme süreleri reçine profilinden
"""
from __future__ import annotations

import datetime as _dt
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
import trimesh

from .. import profiles
from ..formats import goo
from .slicer import SliceResult, rasterize, rasterize_supersampled, slice_mesh

SOFTWARE = "Hephaistos"

# Katman başına ayar riski (UVtools #838: Saturn 3 Ultra, GOO PerLayerSettings=1 → baskı Z'de ölçekli çıktı;
# bayrak kapalıyken katman başına değerler yok sayılıp genel değerler kullanılıyor). Uyarlamalı kaldırma ve
# pozlama merdiveni bu mekanizmaya dayanır: arayüz açmadan önce bu metinle onay ister, komut satırı uyarı basar.
PER_LAYER_RISK = (
    "Bu özellik .goo dosyasında katman başına ayar kullanır. ELEGOO Saturn 3 Ultra firmware'i bunu hatalı "
    "işleyebilir: bayrak açıkken baskı Z ekseninde ölçekli çıkabilir, kapalıyken katman başına değerler yok "
    "sayılabilir (UVtools tartışma #838). Gerçek baskıyla doğrulanmadı; reçine ve zaman kaybı riski var.")


def _fixed(s: str, n: int) -> bytes:
    b = s.encode("latin-1", "replace")[:n]
    return b + b"\0" * (n - len(b))


def layer_exposures(n: int, resin: profiles.Resin) -> list[float]:
    bottom, normal = resin["bottom_exposure_s"], resin["exposure_s"]
    nb, nt = resin["bottom_layers"], resin.get("transition_layers", 0)
    step = (bottom - normal) / nt if nt else 0.0
    out = []
    for i in range(n):
        if i < nb:
            out.append(bottom)
        elif nt and i - nb < nt:
            # yarımda yukarı yuvarla (Tango: 10.625 → 10.63; Python round → 10.62)
            out.append(math.floor((bottom - (i - nb + 1) * step) * 100 + 0.5) / 100)
        else:
            out.append(normal)
    return out


def _layer_params(i: int, z: float, exposure: float, resin: profiles.Resin) -> dict:
    mv = resin["bottom"] if i < resin["bottom_layers"] else resin["normal"]
    (l1, v1), (l2, v2) = mv["lift"]
    (r1, w1), (r2, w2) = mv["retract"]
    return {
        "pause": 0, "pause_position_z": 200.0, "z": round(z, 4), "exposure_time": exposure,
        "light_off_time": resin.get("light_off_s", 0.0), "before_lift_time": mv["before_lift_s"],
        "after_lift_time": mv["after_lift_s"], "after_retract_time": mv["after_retract_s"],
        "lift_distance": l1, "lift_speed": v1, "second_lift_distance": l2, "second_lift_speed": v2,
        "retract_distance": r1, "retract_speed": w1, "second_retract_distance": r2, "second_retract_speed": w2,
        "light_pwm": resin["bottom_light_pwm"] if i < resin["bottom_layers"] else resin["light_pwm"],
    }


def _offset_kernel(mm: float, px: tuple[float, float]):
    """|mm| kadar ofset için elips çekirdek (piksel kare olmayabilir); 1 pikselden küçükse None."""
    rx, ry = round(abs(mm) / px[0]), round(abs(mm) / px[1])
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rx + 1, 2 * ry + 1)) if rx or ry else None


def _offset(img: np.ndarray, mm: float, k) -> np.ndarray:
    return img if k is None else (cv2.dilate(img, k) if mm > 0 else cv2.erode(img, k))


def xy_compensate(bm: np.ndarray, outer_mm: float, hole_mm: float, px: tuple[float, float]) -> np.ndarray:
    """XY telafisi: dış çevre `outer_mm` kadar büyür (+) / küçülür (−), delikler `hole_mm` kadar büyür (+) / küçülür (−).

    Delik = kenara bağlı olmayan boş bölge (kenardan taşma dolgusuyla bulunur); ikisi ayrı ayarlanır, böylece
    fazla kürlenmede parça küçültülürken delik de büyütülebilir. Gri (kenar yumuşatmalı) bitmap'te de çalışır.
    shortcut: delik içindeki ada (delikteki pim) delik ofsetiyle birlikte aşınır; ayrı ele almak gerekirse konturla yap.
    """
    ko, kh = _offset_kernel(outer_mm, px), _offset_kernel(hole_mm, px)
    if ko is None and kh is None:
        return bm
    pad = cv2.copyMakeBorder((bm == 0).astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1)
    cv2.floodFill(pad, None, (0, 0), 0)          # dışarıyı sil → kalan 1'ler delik
    holes = pad[1:-1, 1:-1]
    filled = bm.copy()
    filled[holes > 0] = 255
    out = _offset(filled, outer_mm, ko)
    out[_offset(holes, hole_mm, kh) > 0] = 0
    return out


def pixel_dim(bm: np.ndarray, pct: float, kernel) -> np.ndarray:
    """Piksel karartma (Formware PixelDimming): kenardan duvar kalınlığından içerideki pikseller %pct karartılır.
    Kenar (duvar) tam güçte kalır; kalın iç bölgede ışık/ısı ve büzülme gerilimi azalır. Gri bitmap'te çalışır."""
    inner = cv2.erode((bm > 0).astype(np.uint8), kernel) > 0
    if not inner.any():
        return bm
    out = bm.copy()
    out[inner] = np.minimum(out[inner], int(round(255 * (1 - pct / 100.0))))
    return out


def light_mask_factor(mask: dict, resolution: tuple[int, int]) -> np.ndarray:
    """Işık maskesi (Formware LightMask): ölçülen yoğunluk ızgarası `values` (points_y × points_x, satır 0 = bitmap'in
    0. satırı) → piksel başına çarpan min/değer (en zayıf bölge tam güç, güçlüler kısılır), doğrusal ara değerle
    çözünürlüğe büyütülür. Döner: uint16 çarpan × 256 (çarpma ve kaydırmayla uygulanır)."""
    nx, ny = int(mask["points_x"]), int(mask["points_y"])
    v = np.asarray(mask["values"], float).reshape(ny, nx)
    if (v <= 0).any():
        raise ValueError("ışık maskesi değerleri pozitif olmalı")
    f = cv2.resize((v.min() / v).astype(np.float32), resolution, interpolation=cv2.INTER_LINEAR)
    return np.round(np.clip(f, 0, 1) * 256).astype(np.uint16)


def apply_light_mask(bm: np.ndarray, factor: np.ndarray) -> np.ndarray:
    return ((bm.astype(np.uint16) * factor) >> 8).astype(np.uint8)


def shrinkage_scaled(mesh: trimesh.Trimesh, resin) -> trimesh.Trimesh | None:
    """Reçine büzülmesi telafisi: profilde `shrinkage_pct: {x, y, z}` (% büzülme) varsa mesh 1/(1−p) ile büyütülür.

    XY parça kutusunun merkezi, Z plaka (z=0) etrafında ölçeklenir → taban plakada kalır. Ayar yoksa None.
    """
    s = resin.get("shrinkage_pct") or {}
    f = [1.0 / (1.0 - float(s.get(a, 0.0)) / 100.0) for a in "xyz"]
    if all(abs(v - 1.0) < 1e-9 for v in f):
        return None
    lo, hi = mesh.bounds
    c = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, 0.0]
    m = np.diag([*f, 1.0])
    m[:3, 3] = np.array(c) * (1 - np.array(f))
    return mesh.copy().apply_transform(m)


def _move_time(dist_mm: float, speed_mm_min: float) -> float:
    return 0.0 if speed_mm_min <= 0 else dist_mm / speed_mm_min * 60.0


def estimate_time(params: list[dict], layer_overhead_s: float = 2.5) -> float:
    """Baskı süresi (s): pozlama + iki aşamalı hareketler + beklemeler + katman başına sabit ek.

    Tango 4.0.24 ile aynı model: 18 referans .goo dosyasında printing_time = bu toplam (±1 s);
    sabit ek Saturn 3 Ultra için 2.5 s/katman (yazıcı profili `layer_overhead_s`).
    """
    t = layer_overhead_s * len(params)
    for p in params:
        t += p["exposure_time"] + p["light_off_time"] + p["before_lift_time"] + p["after_lift_time"] + p["after_retract_time"]
        t += _move_time(p["lift_distance"], p["lift_speed"]) + _move_time(p["second_lift_distance"], p["second_lift_speed"])
        t += _move_time(p["retract_distance"], p["retract_speed"]) + _move_time(p["second_retract_distance"], p["second_retract_speed"])
    return t


def _rendered_previews(mesh, preview_meshes, footprint) -> tuple[bytes, bytes]:
    """3B işlenmiş önizleme (core.preview); bir hata olursa ayak izi önizlemesine düşer."""
    try:
        from ..preview import render_preview
        model, sup = preview_meshes if preview_meshes else (mesh, None)
        big = render_preview(model, sup, goo.BIG_PREVIEW)
        small = cv2.resize(big, goo.SMALL_PREVIEW, interpolation=cv2.INTER_AREA)
        return goo.rgb_to_preview(small), goo.rgb_to_preview(big)
    except Exception:  # noqa: BLE001 — önizleme baskıyı asla engellemesin
        return _preview(footprint, goo.SMALL_PREVIEW), _preview(footprint, goo.BIG_PREVIEW)


def _preview(footprint: np.ndarray, size: tuple[int, int]) -> bytes:
    """Ayak izinden (yukarıdan görünüm) lavanta renkli önizleme; en-boy korunur."""
    h, w = footprint.shape
    tw, th = size
    s = min(tw / w, th / h)
    nw, nh = max(1, int(w * s)), max(1, int(h * s))
    small = cv2.resize(footprint.astype(np.uint8) * 255, (nw, nh), interpolation=cv2.INTER_AREA)
    rgb = np.zeros((th, tw, 3), np.uint8)
    y0, x0 = (th - nh) // 2, (tw - nw) // 2
    m = small > 0
    color = np.array([154, 158, 240], np.uint8)
    rgb[y0:y0 + nh, x0:x0 + nw][m] = color
    return goo.rgb_to_preview(rgb)


def render_layers(sr: SliceResult, printer: profiles.Printer, resin: profiles.Resin, encode: Callable,
                  threads: int = 8, progress: Callable[[int, int], None] | None = None):
    """Dilimden basılacak katmanlar: rasterleme (AA), XY telafisi, Z-bleed, fil ayağı, piksel karartma, ışık
    maskesi; parçalar halinde paralel. `encode(bitmap) → bytes` biçime özgü (GOO RLE, PNG…).
    Döner: (katman verileri, katman başına yanan piksel, kaba ayak izi).
    """
    lh = resin["layer_thickness_mm"]
    res, px = printer.resolution, printer.pixel_mm
    aa = int(resin.get("anti_aliasing_level", 1) or 1) if resin.get("anti_aliasing") else 1
    # ayak izi (önizleme) için kaba ızgara
    fw, fh = res[0] // 16, res[1] // 16
    footprint = np.zeros((fh, fw), bool)
    on_pixels = np.zeros(sr.n_layers, np.int64)

    ef = resin.get("elephant_foot") or {}
    ef_layers, ef_px = int(ef.get("layers", 0)), int(ef.get("pixels", 0))
    ef_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * ef_px + 1, 2 * ef_px + 1)) if ef_px > 0 else None
    xy = resin.get("xy_compensation") or {}
    xy_outer, xy_hole = float(xy.get("outer_mm", 0.0)), float(xy.get("hole_mm", 0.0))

    lmask = printer.data.get("light_mask")
    lm_factor = light_mask_factor(lmask, res) if lmask else None
    pdim = resin.get("pixel_dimming") or {}
    pd_pct = float(pdim.get("pct", 0.0))
    pd_kernel = _offset_kernel(float(pdim.get("wall_mm", 1.0)), px) if pd_pct > 0 else None
    pd_start = resin["bottom_layers"] if pdim.get("skip_bottom", True) else 0
    zb = resin.get("z_bleed") or {}
    zk = int(round(float(zb.get("depth_mm", 0.0)) / lh))
    zb_start = max(zk, int(zb.get("skip_layers", resin["bottom_layers"])))
    n = sr.n_layers

    def raster(i: int) -> np.ndarray:
        seg = sr.layer_segments(i)
        bm = rasterize_supersampled(seg, res, px, aa) if aa > 1 else rasterize(seg, res, px)
        if xy_outer or xy_hole:
            bm = xy_compensate(bm, xy_outer, xy_hole, px)
        return bm

    def finish(i: int, bm: np.ndarray) -> bytes:
        if ef_layers and i < ef_layers and ef_px > 0:  # fil ayağı telafisi: alt katmanları içe aşındır
            bm = cv2.erode(bm, ef_kernel)
        if pd_kernel is not None and i >= pd_start:
            bm = pixel_dim(bm, pd_pct, pd_kernel)
        if lm_factor is not None:
            bm = apply_light_mask(bm, lm_factor)
        on_pixels[i] = int(np.count_nonzero(bm))
        if i % 4 == 0:
            footprint[:] |= cv2.resize(bm, (fw, fh), interpolation=cv2.INTER_AREA) > 0
        return encode(bm)

    def chunk(span: tuple[int, int]) -> list[bytes]:
        """[lo, hi) katmanları sırayla; Z-bleed için ±zk komşu katman bit paketli önbellekte tutulur."""
        lo, hi = span
        cache: dict[int, tuple] = {}

        def get(j: int):
            if j not in cache:
                b = raster(j)
                cache[j] = (b, np.packbits(b > 0))
            return cache[j]

        out = []
        for i in range(lo, hi):
            bm = get(i)[0] if zk else raster(i)
            if zk and zb_start <= i < n - zk:
                below = np.bitwise_and.reduce([get(i - j)[1] for j in range(1, zk + 1)])
                above = np.bitwise_and.reduce([get(i + j)[1] for j in range(1, zk + 1)])
                drop = above & ~below
                if drop.any():
                    bm = bm.copy()
                    bm[np.unpackbits(drop, count=bm.size).reshape(bm.shape).astype(bool)] = 0
            out.append(finish(i, bm))
            for j in [j for j in cache if j < i - zk]:
                del cache[j]
        return out

    if zk:  # her iş parçacığı zk adet tam katman önbelleğe alır → bellek için en çok 4
        threads = min(threads, 4)
    size = max(1, math.ceil(n / (threads * 4))) if zk else 1
    spans = [(lo, min(n, lo + size)) for lo in range(0, n, size)]
    datas: list[bytes] = []
    with ThreadPoolExecutor(max_workers=threads) as ex:
        for part in ex.map(chunk, spans):
            datas.extend(part)
            if progress:
                progress(len(datas), n)

    return datas, on_pixels, footprint


def export_goo(mesh: trimesh.Trimesh, path: str | Path, printer: profiles.Printer | None = None,
               resin: profiles.Resin | None = None, progress: Callable[[int, int], None] | None = None,
               threads: int = 8, slice_result: SliceResult | None = None,
               preview_meshes: tuple | None = None,
               exposure_bands: list[tuple[float, float, float]] | None = None) -> goo.GooFile:
    """`preview_meshes=(model, destek|None)` verilirse yazıcı ekranı önizlemesi 3B işlenir (model lavanta,
    destek mercan); verilmezse tüm mesh model renginde işlenir.
    `exposure_bands=[(z0, z1, pozlama s), …]`: kesit düzlemi bu aralıktaki normal katmanlar o pozlamayla basılır
    (pozlama merdiveni; alt ve geçiş katmanlarına dokunulmaz — GOO katman başına pozlama)."""
    printer = printer or profiles.printer()
    resin = resin or profiles.resin()
    lh = resin["layer_thickness_mm"]
    scaled = shrinkage_scaled(mesh, resin)
    if scaled is not None:  # önizleme dilimi ölçeksiz → yeniden dilimle
        mesh, slice_result = scaled, None
    sr = slice_result or slice_mesh(mesh, lh)
    res, px = printer.resolution, printer.pixel_mm
    aa = int(resin.get("anti_aliasing_level", 1) or 1) if resin.get("anti_aliasing") else 1
    exposures = layer_exposures(sr.n_layers, resin)
    if exposure_bands:
        first = resin["bottom_layers"] + resin.get("transition_layers", 0)
        for i in range(first, sr.n_layers):
            zc = (i + 0.5) * lh
            for z0, z1, e in exposure_bands:
                if z0 <= zc < z1:
                    exposures[i] = float(e)
                    break
    params = [_layer_params(i, (i + 1) * lh, exposures[i], resin) for i in range(sr.n_layers)]

    datas, on_pixels, footprint = render_layers(sr, printer, resin, goo.encode_layer, threads, progress)
    areas = on_pixels * px[0] * px[1]
    report = analyze_layers(areas, lh)
    adaptive = resin.get("adaptive_lift") or {}
    per_layer = False
    if adaptive.get("enabled"):
        thr = float(adaptive.get("area_threshold_mm2", 1500.0))
        slow = float(adaptive.get("slow_lift_speed", 45.0))
        for i, a in enumerate(areas):
            if a > thr and i >= resin["bottom_layers"]:
                params[i]["lift_speed"] = min(params[i]["lift_speed"], slow)
                per_layer = True
    volume = float(on_pixels.sum()) * px[0] * px[1] * lh
    density = resin.get("density_g_ml", 1.0)
    weight = volume / 1000.0 * density
    header = {
        "version": b"V3.0", "magic": goo.MAGIC, "software_info": _fixed(SOFTWARE, 32),
        "software_version": _fixed("0.1.0", 24),
        "file_time": _fixed(_dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), 24),
        "printer_name": _fixed(printer["name"], 32), "printer_type": _fixed(printer["printer_type"], 32),
        "profile_name": _fixed(resin["name"], 32),
        "anti_aliasing_level": aa if aa > 1 else 0, "grey_level": 0, "blur_level": 0,
    }
    b, n = resin["bottom"], resin["normal"]
    gparams = {
        "total_layers": sr.n_layers, "x_resolution": res[0], "y_resolution": res[1],
        "x_mirror": bool(printer["mirror"]["x"]), "y_mirror": bool(printer["mirror"]["y"]),
        "x_size": printer.build_volume[0], "y_size": printer.build_volume[1], "z_size": printer.build_volume[2],
        "layer_thickness": lh, "exposure_time": resin["exposure_s"],
        "exposure_delay_mode": bool(resin.get("exposure_delay_mode", True)),
        "turn_off_time": resin.get("light_off_s", 0.0),
        "bottom_before_lift_time": b["before_lift_s"], "bottom_after_lift_time": b["after_lift_s"],
        "bottom_after_retract_time": b["after_retract_s"], "before_lift_time": n["before_lift_s"],
        "after_lift_time": n["after_lift_s"], "after_retract_time": n["after_retract_s"],
        "bottom_exposure_time": resin["bottom_exposure_s"], "bottom_layers": resin["bottom_layers"],
        "bottom_lift_distance": b["lift"][0][0], "bottom_lift_speed": b["lift"][0][1],
        "lift_distance": n["lift"][0][0], "lift_speed": n["lift"][0][1],
        "bottom_retract_distance": b["retract"][0][0], "bottom_retract_speed": b["retract"][0][1],
        "retract_distance": n["retract"][0][0], "retract_speed": n["retract"][0][1],
        "bottom_second_lift_distance": b["lift"][1][0], "bottom_second_lift_speed": b["lift"][1][1],
        "second_lift_distance": n["lift"][1][0], "second_lift_speed": n["lift"][1][1],
        "bottom_second_retract_distance": b["retract"][1][0], "bottom_second_retract_speed": b["retract"][1][1],
        "second_retract_distance": n["retract"][1][0], "second_retract_speed": n["retract"][1][1],
        "bottom_light_pwm": resin["bottom_light_pwm"], "light_pwm": resin["light_pwm"],
        "per_layer_setting": per_layer,
        "printing_time": int(round(estimate_time(params, printer.data.get("layer_overhead_s", 2.5)))),
        "total_volume": volume, "total_weight": weight,
        "total_price": resin_cost(volume, resin),
        "price_unit": _fixed(resin.get("price_unit", "$"), 8), "layer_content_offset": 0,
        "grey_scale_level": int(printer["grey_scale_level"]), "transition_layers": resin.get("transition_layers", 0),
    }
    small, big = _rendered_previews(mesh, preview_meshes, footprint)
    g = goo.GooFile(header, small, big, gparams,
                    [goo.GooLayer(p, d) for p, d in zip(params, datas)])
    g.write(path)
    g.report = report
    return g


def estimate_print(n_layers: int, resin: profiles.Resin, printer: profiles.Printer) -> float:
    """Katman sayısından süre tahmini (s) — arayüz bilgi kaplaması için."""
    lh = resin["layer_thickness_mm"]
    ex = layer_exposures(n_layers, resin)
    params = [_layer_params(i, (i + 1) * lh, ex[i], resin) for i in range(n_layers)]
    return estimate_time(params, printer.data.get("layer_overhead_s", 2.5))


def format_duration(seconds: float) -> str:
    m = int(round(seconds / 60))
    return f"{m // 60} sa {m % 60} dk" if m >= 60 else f"{m} dk"


def resin_cost(volume_mm3: float, resin) -> float:
    """Reçine maliyeti: profilde price_per_liter varsa hacimden, yoksa price_per_kg × ağırlıktan."""
    ml = volume_mm3 / 1000.0
    if resin.get("price_per_liter"):
        return ml / 1000.0 * float(resin["price_per_liter"])
    return ml * float(resin.get("density_g_ml", 1.0)) / 1000.0 * float(resin.get("price_per_kg", 0.0))


def analyze_layers(areas_mm2, layer_height: float, jump_ratio: float = 2.0, min_jump_mm2: float = 50.0) -> dict:
    """Katman alanı analizi: ayrılma (peel) kuvveti alanla orantılı; ani sıçramalar delaminasyon riskidir.

    Döner: en büyük alan/katman ve uyarı listesi [(katman, z, alan, önceki alan, oran)].
    """
    a = np.asarray(areas_mm2, float)
    warnings = []
    for i in range(1, len(a)):
        prev = a[i - 1]
        if a[i] - prev >= min_jump_mm2 and (prev <= 0 or a[i] / prev >= jump_ratio):
            warnings.append((i, round((i + 1) * layer_height, 3), float(a[i]), float(prev),
                             float(a[i] / prev) if prev > 0 else float("inf")))
    imax = int(np.argmax(a)) if len(a) else 0
    return {"max_area_mm2": float(a.max()) if len(a) else 0.0, "max_layer": imax,
            "max_z": round((imax + 1) * layer_height, 3), "jumps": warnings}
