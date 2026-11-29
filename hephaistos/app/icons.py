"""Çizgi ikonları (24×24 SVG yolları) → QIcon. Tasarım taslağındaki ikonlarla aynı."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "geri": "M9 14L4 9l5-5M4 9h11a5 5 0 0 1 0 10h-3",
    "ileri": "M15 14l5-5-5-5M20 9H9a5 5 0 0 0 0 10h3",
    "ayar": "M12 9a3 3 0 1 1 0 6 3 3 0 0 1 0-6zM12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2",
    "yardim": "M12 22a10 10 0 1 1 0-20 10 10 0 0 1 0 20zM9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.7M12 17h.01",
    "plaka": "M3 17l9 4 9-4M3 12l9 4 9-4-9-4zM12 8V3M9 5l3-2 3 2",
    "gecmis": "M3 12a9 9 0 1 0 3-6.7M3 4v5h5M12 7v5l3 2",
    "dosya": "M3 7h6l2 2h10v10H3z",
    "disa": "M4 4h16v16H4zM12 16V8M8 12l4-4 4 4",
    "onar": "M4 4h16v16H4zM12 8v8M8 12h8",
    "tasi": "M12 3v18M3 12h18M12 3l-3 3M12 3l3 3M12 21l-3-3M12 21l3-3M3 12l3-3M3 12l3 3M21 12l-3-3M21 12l-3 3",
    "dondur": "M20 12a8 8 0 1 1-3-6.2M20 4v5h-5",
    "olcek": "M4 4h16v16H4zM4 14h6v6M14 4l6 6",
    "cogalt": "M8 8a3 3 0 1 1 0-6 3 3 0 0 1 0 6zM16 8a3 3 0 1 1 0-6 3 3 0 0 1 0 6zM8 16a3 3 0 1 1 0-6 3 3 0 0 1 0 6zM16 16a3 3 0 1 1 0-6 3 3 0 0 1 0 6z",
    "plakaya": "M12 4l7 10H5zM3 19h18",
    "yon": "M5 4h14v8H5zM12 12v8M8 20h8",
    "diz": "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4z",
    "bosalt": "M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18z",
    "delik": "M4 4h16v16H4zM12 9a3 3 0 1 1 0 6 3 3 0 0 1 0-6z",
    "etiket": "M3 12l9-9h8v8l-9 9zM16 7h.01",
    "petek": "M8 3l4 2v5l-4 2-4-2V5zM16 3l4 2v5l-4 2-4-2V5zM12 12l4 2v5l-4 2-4-2v-5z",
    "bool": "M9 15a6 6 0 1 1 0-12 6 6 0 0 1 0 12zM15 21a6 6 0 1 1 0-12 6 6 0 0 1 0 12z",
    "olc": "M3 17l14-14 4 4-14 14zM7 13l2 2M10 10l2 2M13 7l2 2",
    "destek": "M4 4h16v6H4zM7 10v10M12 10v10M17 10v10",
    "hazirla": "M13 2L4 14h7l-1 8 9-12h-7z",
    "kes": "M5 4h14v16H5zM2 12h3M8 12h3M14 12h3M20 12h2",
    "dilim": "M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18zM3 9h18M3 15h18M12 3v18",
    "ok_sag": "M9 5l7 7-7 7",
    "kapat": "M6 6l12 12M18 6L6 18",
}


@lru_cache(maxsize=256)
def icon(name: str, color: str = "#d6d6d6", size: int = 20, width: float = 1.6) -> QIcon:
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
        f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"><path d="{PATHS[name]}"/></svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    ic = QIcon()
    for scale in (1, 2):
        pm = QPixmap(size * scale, size * scale)
        pm.fill(Qt.transparent)
        pm.setDevicePixelRatio(scale)
        p = QPainter(pm)
        renderer.render(p, QRectF(0, 0, size, size))
        p.end()
        ic.addPixmap(pm)
    return ic
