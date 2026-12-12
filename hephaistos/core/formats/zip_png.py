"""Katman PNG arşivi (CHITUBOX ZIP benzeri): 1.png … N.png + run.gcode başlığı + preview.png.

Bu biçim yazıcıya doğrudan gitmez; UVtools ve çoğu dilimleyici açabilir, katmanları incelemek ya da başka
biçime dönüştürmek için kullanılır. Görüntüler aynasızdır (yazıcıdaki .goo ile aynı yönelim).
"""
from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
import trimesh

from .. import profiles
from ..slicing.export_goo import _layer_params, estimate_time, layer_exposures
from ..slicing.slicer import rasterize, slice_mesh


def _gcode_header(n: int, printer: profiles.Printer, resin: profiles.Resin, volume_ml: float, seconds: float) -> str:
    rx, ry = printer.resolution
    sx, sy, sz = printer.build_volume
    b, nm = resin["bottom"], resin["normal"]
    lines = {
        "fileName": "hephaistos", "machineType": printer["name"], "estimatedPrintTime": int(seconds),
        "volume": round(volume_ml, 3), "resin": resin["name"], "layerHeight": resin["layer_thickness_mm"],
        "normalExposureTime": resin["exposure_s"], "bottomLayExposureTime": resin["bottom_exposure_s"],
        "bottomLayerCount": resin["bottom_layers"], "totalLayer": n, "resolutionX": rx, "resolutionY": ry,
        "machineX": sx, "machineY": sy, "machineZ": sz, "mirror": int(bool(printer["mirror"]["y"])),
        "bottomLayerLiftHeight": b["lift"][0][0], "bottomLayerLiftSpeed": b["lift"][0][1],
        "normalLayerLiftHeight": nm["lift"][0][0], "normalLayerLiftSpeed": nm["lift"][0][1],
        "normalDropSpeed": nm["retract"][0][1], "lightOffTime": resin.get("light_off_s", 0.0),
        "transitionLayerCount": resin.get("transition_layers", 0), "antiAliasing": 0,
    }
    return "".join(f";{k}:{v}\n" for k, v in lines.items()) + ";START_GCODE_BEGIN\n;START_GCODE_END\n"


def export_zip(mesh: trimesh.Trimesh, path: str | Path, printer: profiles.Printer | None = None,
               resin: profiles.Resin | None = None, progress: Callable[[int, int], None] | None = None) -> int:
    printer = printer or profiles.printer()
    resin = resin or profiles.resin()
    lh = resin["layer_thickness_mm"]
    from ..slicing.export_goo import shrinkage_scaled
    scaled = shrinkage_scaled(mesh, resin)
    sr = slice_mesh(mesh if scaled is None else scaled, lh)
    res, px = printer.resolution, printer.pixel_mm
    buf = np.zeros((res[1], res[0]), np.uint8)
    on = 0
    footprint = np.zeros((res[1] // 16, res[0] // 16), np.uint8)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:  # PNG zaten sıkıştırılmış
        for i in range(sr.n_layers):
            bm = rasterize(sr.layer_segments(i), res, px, out=buf)
            on += int(np.count_nonzero(bm))
            if i % 8 == 0:
                footprint |= cv2.resize(bm, footprint.shape[::-1], interpolation=cv2.INTER_AREA)
            _, png = cv2.imencode(".png", bm, [cv2.IMWRITE_PNG_COMPRESSION, 3])
            z.writestr(f"{i + 1}.png", png.tobytes())
            if progress:
                progress(i + 1, sr.n_layers)
        ex = layer_exposures(sr.n_layers, resin)
        secs = estimate_time([_layer_params(i, (i + 1) * lh, ex[i], resin) for i in range(sr.n_layers)],
                             printer.data.get("layer_overhead_s", 2.5))
        ml = on * px[0] * px[1] * lh / 1000.0
        z.writestr("run.gcode", _gcode_header(sr.n_layers, printer, resin, ml, secs))
        _, prev = cv2.imencode(".png", np.where(footprint > 0, 255, 0).astype(np.uint8))
        z.writestr("preview.png", prev.tobytes())
    return sr.n_layers


def read_zip_layer(path: str | Path, index: int) -> np.ndarray:
    with zipfile.ZipFile(path) as z:
        data = np.frombuffer(z.read(f"{index + 1}.png"), np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)
