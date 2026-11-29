"""Görünüm küpü: 3B görünümün sağ üstünde, kameranın baktığı yönü gösterir; yüze tıklayınca o görünüm.

Qt ile çizilir (tema renkleri, test edilebilir). Yönler camera_rig ile aynı (Z yukarı, ÖN = −Y).
Tasarım: docs/superpowers/specs/2026-11-28-dondurme-b-design.md.
"""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from . import theme
from .camera_rig import Turntable

# (ad, etiket, yüz normali)
FACES = [
    ("right", "SAĞ", (1, 0, 0)), ("left", "SOL", (-1, 0, 0)),
    ("back", "ARKA", (0, 1, 0)), ("front", "ÖN", (0, -1, 0)),
    ("top", "ÜST", (0, 0, 1)), ("bottom", "ALT", (0, 0, -1)),
]
LABELS = {n: t for n, t, _ in FACES}
SCALE = 0.27   # küp yarı kenarı / pencere boyu (köşegen sığsın: < 1/(2√3))


def _face_corners(n) -> np.ndarray:
    n = np.asarray(n, float)
    k = int(np.argmax(np.abs(n)))
    a, b = [i for i in range(3) if i != k]
    out = []
    for sa, sb in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        v = n.copy()
        v[a], v[b] = sa, sb
        out.append(v)
    return np.array(out)


def visible_faces(az: float, el: float, size: float) -> list[tuple[str, QPolygonF, float]]:
    """Kameraya bakan yüzler, arkadan öne (çizim sırası): (ad, ekran çokgeni, derinlik)."""
    rig = Turntable(np.zeros(3), az, el, 1.0)
    to_cam = rig.direction()
    right, up = rig.basis()
    s, c = size * SCALE, size / 2
    out = []
    for name, _, n in FACES:
        if float(np.dot(n, to_cam)) <= 1e-6:
            continue
        pts = _face_corners(n)
        poly = QPolygonF([QPointF(c + s * float(p @ right), c - s * float(p @ up)) for p in pts])
        out.append((name, poly, float(np.dot(n, to_cam))))
    out.sort(key=lambda f: f[2])
    return out


class ViewCube(QWidget):
    face_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Görünüm küpü: bir yüze tıklayın")
        self._az, self._el = math.atan2(-1, 0.45), math.asin(0.75 / math.hypot(0.45, 1, 0.75))
        self._hover: str | None = None
        self._pressed: str | None = None

    def set_orientation(self, az: float, el: float) -> None:
        if (az, el) != (self._az, self._el):
            self._az, self._el = az, el
            self.update()

    def _faces(self):
        return visible_faces(self._az, self._el, min(self.width(), self.height()))

    def face_at(self, pos) -> str | None:
        for name, poly, _ in reversed(self._faces()):      # önden arkaya
            if poly.containsPoint(QPointF(pos), Qt.OddEvenFill):
                return name
        return None

    # ------------------------------------------------------------ çizim
    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(theme.BG))
        faces = self._faces()
        base_px = max(8, int(min(self.width(), self.height()) * SCALE * 0.42))
        for name, poly, _ in faces:
            fill = QColor("#4d3c39") if name == self._hover else QColor("#353535")
            p.setPen(QPen(QColor("#6a6a6a"), 1))
            p.setBrush(fill)
            p.drawPolygon(poly)
            # etiket yüzün iç genişliğine sığacak boyda; sığmıyorsa (çok eğik yüz) yazılmaz
            room = _inner_width(poly)
            font = QFont(theme.FONT_HEAD)
            font.setBold(True)
            px = base_px
            font.setPixelSize(px)
            while px > 7 and QFontMetricsF(font).horizontalAdvance(LABELS[name]) > room * 0.82:
                px -= 1
                font.setPixelSize(px)
            if QFontMetricsF(font).horizontalAdvance(LABELS[name]) <= room * 0.82:
                p.setFont(font)
                p.setPen(QColor(theme.ACCENT if name == self._hover else theme.TEXT))
                p.drawText(poly.boundingRect(), Qt.AlignCenter, LABELS[name])
        p.end()

    # ------------------------------------------------------------ fare
    def mouseMoveEvent(self, e) -> None:
        f = self.face_at(e.position())
        if f != self._hover:
            self._hover = f
            self.update()

    def leaveEvent(self, _e) -> None:
        if self._hover is not None:
            self._hover = None
            self.update()

    def mousePressEvent(self, e) -> None:
        self._pressed = self.face_at(e.position()) if e.button() == Qt.LeftButton else None

    def mouseReleaseEvent(self, e) -> None:
        f = self.face_at(e.position()) if e.button() == Qt.LeftButton else None
        if f is not None and f == self._pressed:
            self.face_clicked.emit(f)
        self._pressed = None


def _inner_width(poly: QPolygonF) -> float:
    """Yüzün merkezinden geçen yatay çizginin çokgen içinde kalan uzunluğu (etiket için yer)."""
    pts = [poly.at(i) for i in range(poly.size())]
    cy = sum(q.y() for q in pts) / len(pts)
    xs = []
    for a, b in zip(pts, pts[1:] + pts[:1]):
        if (a.y() - cy) * (b.y() - cy) < 0 or (a.y() == cy != b.y()):
            xs.append(a.x() + (cy - a.y()) * (b.x() - a.x()) / (b.y() - a.y()))
    return (max(xs) - min(xs)) if len(xs) >= 2 else 0.0
