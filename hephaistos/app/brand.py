"""Uygulama ikonu (onaylı tasarım A · Örs ve katmanlar — https://claude.ai/artifact/4bogKv1Pic8yJsF8mMmJUi).

Koyu karo üzerinde kırmızı örs, üstünde basılan üç katman. 64 birimlik ızgarada çizilir; 20 px ve altında
katmanlar tek çubuğa iner (görev çubuğunda seçilsin). `write_ico` paket için çok boyutlu .ico yazar.
"""
from __future__ import annotations

import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPixmap

RED = "#e5483a"
TILE = "#2b2b2b"
LAYER = "#ffd2c9"
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def _anvil() -> QPainterPath:
    p = QPainterPath()
    p.moveTo(8, 25)
    p.lineTo(52, 25)
    p.quadTo(56, 25, 56, 29)
    p.lineTo(56, 30)
    p.lineTo(42, 30)
    p.lineTo(42, 35)
    p.quadTo(42, 38, 45, 40)
    p.lineTo(45, 44)
    p.lineTo(19, 44)
    p.lineTo(19, 40)
    p.quadTo(22, 38, 22, 35)
    p.lineTo(22, 30)
    p.lineTo(14, 30)
    p.quadTo(10, 30, 8, 25)
    p.closeSubpath()
    return p


def paint(p: QPainter, size: float) -> None:
    """İkonu (0, 0) köşesinden `size` kenarlı kareye çizer (başka çizimlere gömmek için)."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 64.0, size / 64.0)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(TILE))
    p.drawRoundedRect(QRectF(0, 0, 64, 64), 14, 14)
    p.setBrush(QColor(LAYER))
    if size <= 20:
        p.drawRoundedRect(QRectF(22, 12, 20, 5), 1, 1)
    else:
        for x, y, w in ((24, 9, 16), (22, 14, 20), (20, 19, 24)):
            p.drawRoundedRect(QRectF(x, y, w, 3.4), 1, 1)
    p.setBrush(QColor(RED))
    p.drawPath(_anvil())
    p.drawRoundedRect(QRectF(15, 45, 34, 7), 1.6, 1.6)
    p.restore()


def render(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    paint(p, size)
    p.end()
    return img


def pixmap(size: int) -> QPixmap:
    return QPixmap.fromImage(render(size))


def app_icon() -> QIcon:
    icon = QIcon()
    for s in SIZES:
        icon.addPixmap(pixmap(s))
    return icon


def write_ico(path, sizes=ICO_SIZES) -> Path:
    """Çok boyutlu Windows .ico (her boyut PNG olarak gömülü; Vista ve sonrası). PyInstaller --icon için."""
    pngs = []
    for s in sizes:
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        render(s).save(buf, "PNG")
        buf.close()
        pngs.append((s, bytes(ba.data())))
    head = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries, blobs = b"", b""
    for s, data in pngs:
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset + len(blobs))
        blobs += data
    path = Path(path)
    path.write_bytes(head + entries + blobs)
    return path
