"""Vektör dilim dışa aktarma: SVG (katman başına grup) ve CLI (Common Layer Interface, ASCII).

Formware MachineExportFileType / ExportSvg / ExportCli karşılığı. Konturlar .goo ile aynı katman hattından
(`render_layers`: AA, XY telafisi, Z-bleed, fil ayağı…) çıkan bitmap'lerden `cv2.findContours` ile alınır;
çözünürlük yazıcı pikseli kadardır (ör. 19×24 µm). Koordinatlar mm, plaka sol-alt köşesi orijin, bitmap ile aynı
yönelim (aynasız). Gri (kenar yumuşatmalı) piksel > 0 dolu sayılır.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

import cv2
import numpy as np
import trimesh

from .. import profiles
from ..slicing.export_goo import render_layers, shrinkage_scaled
from ..slicing.slicer import slice_mesh


def layer_contours(bm: np.ndarray, pixel_mm: tuple[float, float]) -> list[tuple[np.ndarray, bool]]:
    """Bitmap → [(N×2 mm köşe dizisi, dış_mı)]: dış konturlar ve delikler (iki düzey hiyerarşi)."""
    found, hier = cv2.findContours((bm > 0).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    if hier is None:
        return out
    for c, h in zip(found, hier[0]):
        if len(c) < 3:
            continue
        pts = (c.reshape(-1, 2).astype(float) + 0.5) * np.array(pixel_mm)   # piksel merkezi
        out.append((pts, h[3] < 0))                                         # ebeveyni yok → dış
    return out


def _layers(mesh, printer, resin, progress):
    lh = resin["layer_thickness_mm"]
    scaled = shrinkage_scaled(mesh, resin)
    sr = slice_mesh(mesh if scaled is None else scaled, lh)
    px = printer.pixel_mm
    datas, _, _ = render_layers(sr, printer, resin, lambda bm: layer_contours(bm, px), progress=progress)
    return [((i + 1) * lh, polys) for i, polys in enumerate(datas)]


def export_svg(mesh: trimesh.Trimesh, path: str | Path, printer: profiles.Printer | None = None,
               resin: profiles.Resin | None = None, progress: Callable[[int, int], None] | None = None) -> int:
    """Tek SVG: her katman `<g id="layerN" z="…">`, konturlar çift-tek dolgu kuralıyla tek yol. Döner: katman sayısı."""
    printer = printer or profiles.printer()
    resin = resin or profiles.resin()
    layers = _layers(mesh, printer, resin, progress)
    w, h = printer.build_volume[0], printer.build_volume[1]
    parts = [f'<?xml version="1.0" encoding="UTF-8"?>\n'
             f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:g}mm" height="{h:g}mm" viewBox="0 0 {w:g} {h:g}">\n']
    for i, (z, polys) in enumerate(layers):
        d = " ".join("M " + " L ".join(f"{x:.4f},{y:.4f}" for x, y in pts) + " Z" for pts, _ in polys)
        parts.append(f'  <g id="layer{i}" z="{z:.4f}"><path d="{d}" fill="black" fill-rule="evenodd"/></g>\n')
    parts.append("</svg>\n")
    Path(path).write_text("".join(parts), "utf-8")
    return len(layers)


def export_cli(mesh: trimesh.Trimesh, path: str | Path, printer: profiles.Printer | None = None,
               resin: profiles.Resin | None = None, progress: Callable[[int, int], None] | None = None) -> int:
    """CLI ASCII: $$UNITS/0.001 (µm tamsayı), katman başına $$LAYER/z ve $$POLYLINE/id,yön,n,x1,y1,…
    (yön 1 = dış, 0 = delik; kapalı: ilk nokta sonda tekrar). Döner: katman sayısı."""
    printer = printer or profiles.printer()
    resin = resin or profiles.resin()
    layers = _layers(mesh, printer, resin, progress)
    lines = ["$$HEADERSTART", "$$ASCII", "$$UNITS/0.001", "$$VERSION/200", f"$$LAYERS/{len(layers)}",
             "$$HEADEREND", "$$GEOMETRYSTART"]
    for z, polys in layers:
        lines.append(f"$$LAYER/{round(z * 1000)}")
        for pts, outer in polys:
            q = np.round(np.vstack([pts, pts[:1]]) * 1000).astype(np.int64)
            lines.append(f"$$POLYLINE/1,{1 if outer else 0},{len(q)}," + ",".join(map(str, q.ravel())))
    lines.append("$$GEOMETRYEND")
    Path(path).write_text("\n".join(lines) + "\n", "ascii")
    return len(layers)
