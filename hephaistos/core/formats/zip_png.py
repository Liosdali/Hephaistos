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
from ..slicing.export_goo import _layer_params, estimate_time, layer_exposures, render_layers, shrinkage_scaled
from ..slicing.slicer import slice_mesh


def _gcode_header(n: int, printer: profiles.Printer, resin: profiles.Resin, volume_ml: float, seconds: float,
                  aa: int = 0) -> str:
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
        "transitionLayerCount": resin.get("transition_layers", 0), "antiAliasing": aa,
    }
    return "".join(f";{k}:{v}\n" for k, v in lines.items()) + ";START_GCODE_BEGIN\n;START_GCODE_END\n"


def export_zip(mesh: trimesh.Trimesh, path: str | Path, printer: profiles.Printer | None = None,
               resin: profiles.Resin | None = None, progress: Callable[[int, int], None] | None = None) -> int:
    printer = printer or profiles.printer()
    resin = resin or profiles.resin()
    lh = resin["layer_thickness_mm"]
    scaled = shrinkage_scaled(mesh, resin)
    sr = slice_mesh(mesh if scaled is None else scaled, lh)
    px = printer.pixel_mm

    def png(bm: np.ndarray) -> bytes:
        return cv2.imencode(".png", bm, [cv2.IMWRITE_PNG_COMPRESSION, 3])[1].tobytes()

    # .goo ile aynı katman hattı: AA, XY telafisi, Z-bleed, fil ayağı, piksel karartma, ışık maskesi
    datas, on_pixels, footprint = render_layers(sr, printer, resin, png, progress=progress)
    aa = int(resin.get("anti_aliasing_level", 1) or 1) if resin.get("anti_aliasing") else 1
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:  # PNG zaten sıkıştırılmış
        for i, data in enumerate(datas):
            z.writestr(f"{i + 1}.png", data)
        ex = layer_exposures(sr.n_layers, resin)
        secs = estimate_time([_layer_params(i, (i + 1) * lh, ex[i], resin) for i in range(sr.n_layers)],
                             printer.data.get("layer_overhead_s", 2.5))
        ml = float(on_pixels.sum()) * px[0] * px[1] * lh / 1000.0
        z.writestr("run.gcode", _gcode_header(sr.n_layers, printer, resin, ml, secs, aa if aa > 1 else 0))
        _, prev = cv2.imencode(".png", np.where(footprint, 255, 0).astype(np.uint8))
        z.writestr("preview.png", prev.tobytes())
    return sr.n_layers


def read_zip_layer(path: str | Path, index: int) -> np.ndarray:
    with zipfile.ZipFile(path) as z:
        data = np.frombuffer(z.read(f"{index + 1}.png"), np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)
