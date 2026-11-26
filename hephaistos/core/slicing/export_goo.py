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


def export_goo(mesh: trimesh.Trimesh, path: str | Path, printer: profiles.Printer | None = None,
               resin: profiles.Resin | None = None, progress: Callable[[int, int], None] | None = None,
               threads: int = 8, slice_result: SliceResult | None = None) -> goo.GooFile:
    printer = printer or profiles.printer()
    resin = resin or profiles.resin()
    lh = resin["layer_thickness_mm"]
    sr = slice_result or slice_mesh(mesh, lh)
    res, px = printer.resolution, printer.pixel_mm
    aa = int(resin.get("anti_aliasing_level", 1) or 1) if resin.get("anti_aliasing") else 1
    exposures = layer_exposures(sr.n_layers, resin)
    params = [_layer_params(i, (i + 1) * lh, exposures[i], resin) for i in range(sr.n_layers)]

    # ayak izi (önizleme) için kaba ızgara
    fw, fh = res[0] // 16, res[1] // 16
    footprint = np.zeros((fh, fw), bool)
    on_pixels = np.zeros(sr.n_layers, np.int64)

    def work(i: int) -> bytes:
        seg = sr.layer_segments(i)
        bm = rasterize_supersampled(seg, res, px, aa) if aa > 1 else rasterize(seg, res, px)
        on_pixels[i] = int(np.count_nonzero(bm))
        if i % 4 == 0:
            footprint[:] |= cv2.resize(bm, (fw, fh), interpolation=cv2.INTER_AREA) > 0
        return goo.encode_layer(bm)

    datas: list[bytes] = [b""] * sr.n_layers
    with ThreadPoolExecutor(max_workers=threads) as ex:
        for done, (i, data) in enumerate(zip(range(sr.n_layers), ex.map(work, range(sr.n_layers))), 1):
            datas[i] = data
            if progress:
                progress(done, sr.n_layers)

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
        "per_layer_setting": False,
        "printing_time": int(round(estimate_time(params, printer.data.get("layer_overhead_s", 2.5)))),
        "total_volume": volume, "total_weight": weight,
        "total_price": weight / 1000.0 * resin.get("price_per_kg", 0.0),
        "price_unit": _fixed(resin.get("price_unit", "$"), 8), "layer_content_offset": 0,
        "grey_scale_level": int(printer["grey_scale_level"]), "transition_layers": resin.get("transition_layers", 0),
    }
    g = goo.GooFile(header, _preview(footprint, goo.SMALL_PREVIEW), _preview(footprint, goo.BIG_PREVIEW), gparams,
                    [goo.GooLayer(p, d) for p, d in zip(params, datas)])
    g.write(path)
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
