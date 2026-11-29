"""Açılış ekranı (onaylı tasarım B · Katmanlı — https://claude.ai/artifact/4bogKv1Pic8yJsF8mMmJUi).

Solda katman katman basılan figür, sağda ad ve yükleme adımları. Kullanıcı isteği: işlenen adımın işareti
yüzdeyle dolan bir halka; halka dolunca adım ✓ olur. Ağır içe aktarmalar (trimesh, VTK, numba) arka plan
iş parçacığında yapılır, böylece halka dolarken pencere çizilmeye devam eder; halkanın yüzdesi adımın
beklenen süresine göre ilerler (en çok %95), adım bitince tamamlanır.
"""
from __future__ import annotations

import threading
import time
import traceback

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import theme

W, H = 560, 340
OK = "#8fd19e"
# sol çizim: katman katman figür (tasarımdaki 220×300 ızgara; y, sol, genişlik, opaklık)
_SLICES = [(40, 95, 30, .55), (50, 88, 44, .6), (60, 86, 48, .65), (70, 88, 44, .7), (80, 95, 30, .75),
           (90, 75, 70, .8)] + [(y, x, w, 1.0) for y, x, w in (
    (100, 65, 90), (110, 62, 96), (120, 64, 92), (130, 68, 84), (140, 72, 76), (150, 75, 70), (160, 77, 66),
    (170, 77, 66), (180, 75, 70), (190, 73, 74), (200, 71, 78), (210, 70, 80), (220, 69, 82), (230, 68, 84),
    (240, 55, 110), (250, 50, 120))]


class Splash(QWidget):
    def __init__(self, labels: list[str], version: str = ""):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setFixedSize(W, H)
        self.setWindowTitle("Hephaistos")
        self.labels = list(labels)
        self.version = version
        self.states = ["pending"] * len(labels)     # pending | active | done
        self.ring = [0.0] * len(labels)
        screen = self.screen().availableGeometry() if self.screen() else None
        if screen is not None:
            self.move(screen.center().x() - W // 2, screen.center().y() - H // 2)

    # ------------------------------------------------------------ durum
    def set_progress(self, i: int, frac: float) -> None:
        if not 0 <= i < len(self.states) or self.states[i] == "done":
            return
        self.states[i] = "active"
        self.ring[i] = max(0.0, min(1.0, float(frac)))
        self.update()

    def finish_step(self, i: int) -> None:
        if 0 <= i < len(self.states):
            self.states[i], self.ring[i] = "done", 1.0
            self.update()

    def overall(self) -> float:
        n = max(1, len(self.states))
        return sum(1.0 if s == "done" else (r if s == "active" else 0.0)
                   for s, r in zip(self.states, self.ring)) / n

    # ------------------------------------------------------------ çizim
    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(theme.BG))
        p.fillRect(QRectF(0, 0, 210, H - 4), QColor("#161616"))
        p.save()                                       # katmanlı figür
        p.translate(20, 32)
        p.scale(170 / 220, 270 / 300)
        p.setPen(Qt.NoPen)
        for y, x, w, op in _SLICES:
            c = QColor(theme.LOGO if op >= 1 else theme.ACCENT)
            c.setAlphaF(op)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(x, y, w, 7), 2, 2)
        p.setBrush(QColor(theme.BORDER))
        p.drawRoundedRect(QRectF(30, 266, 160, 5), 2, 2)
        p.restore()
        x0 = 240
        f = QFont(theme.FONT_HEAD, 20)
        f.setBold(True)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 5)
        p.setFont(f)
        p.setPen(QColor("#ffffff"))
        p.drawText(QPointF(x0, 72), "HEPHAISTOS")
        f2 = QFont(theme.FONT_BODY, 9)
        p.setFont(f2)
        p.setPen(QColor(theme.MUTED))
        p.drawText(QPointF(x0, 94), "Reçine baskı hazırlığı" + (f" · v{self.version}" if self.version else ""))
        for i, (label, st) in enumerate(zip(self.labels, self.states)):
            y = 132 + i * 27
            c = QPointF(x0 + 8, y - 4)
            self._indicator(p, c, st, self.ring[i])
            fl = QFont(theme.FONT_BODY, 10)
            fl.setBold(st == "active")
            p.setFont(fl)
            p.setPen(QColor(OK if st == "done" else "#ffffff" if st == "active" else "#8a8a8a"))
            p.drawText(QPointF(x0 + 24, y), label)
        p.fillRect(QRectF(0, H - 4, W, 4), QColor(theme.CHROME))
        p.fillRect(QRectF(0, H - 4, W * self.overall(), 4), QColor(theme.ACCENT))
        p.setPen(QPen(QColor(theme.BORDER), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(0.5, 0.5, W - 1, H - 1))
        p.end()

    @staticmethod
    def _indicator(p: QPainter, c: QPointF, state: str, frac: float) -> None:
        r = 7.0
        box = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
        if state == "done":
            p.setPen(QPen(QColor(OK), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            path = QPainterPath(QPointF(c.x() - 5, c.y()))
            path.lineTo(c.x() - 1.5, c.y() + 3.8)
            path.lineTo(c.x() + 5.5, c.y() - 4.5)
            p.drawPath(path)
            return
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#444444" if state == "active" else "#555555"), 2.6 if state == "active" else 1.6))
        p.drawEllipse(box)
        if state == "active" and frac > 0:
            p.setPen(QPen(QColor(theme.ACCENT), 2.6, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(box, 90 * 16, -int(360 * 16 * frac))       # tepeden saat yönünde dolar


class _Bridge(QObject):
    started = Signal(int)
    finished = Signal(int)
    all_done = Signal()


def _safe(fn) -> None:
    try:
        fn()
    except Exception:  # noqa: BLE001 — içe aktarma hatası pencere kurulurken yeniden ortaya çıkar ve günlüğe düşer
        traceback.print_exc()


def run_steps(splash: Splash, funcs, on_done, block: bool = False, expected=None) -> None:
    """`funcs` (ilk len(funcs) adım) sırayla çalışır; sonra bir sonraki adım (pencere) etkin olur ve `on_done`
    ana iş parçacığında çağrılır. block=False: işler arka planda, halka zamanlayıcıyla dolar."""
    n = len(funcs)
    expected = list(expected or [1.5] * n)
    if block:
        for i, fn in enumerate(funcs):
            splash.set_progress(i, 0.0)
            _safe(fn)
            splash.finish_step(i)
        splash.set_progress(n, 0.5)
        on_done()
        return
    bridge = _Bridge()
    splash._bridge = bridge                       # iş parçacığı bitene kadar yaşasın
    clock = {"i": 0, "t": time.monotonic()}
    timer = QTimer(splash)
    timer.setInterval(30)

    def tick():
        i = clock["i"]
        if i < n and splash.states[i] != "done":
            splash.set_progress(i, min(0.95, (time.monotonic() - clock["t"]) / max(0.1, expected[i])))

    def started(i):
        clock.update(i=i, t=time.monotonic())
        splash.set_progress(i, 0.0)

    def all_done():
        timer.stop()
        clock["i"] = n
        splash.set_progress(n, 0.5)               # pencere kuruluyor (ana iş parçacığı: halka bu sırada durur)
        splash.repaint()
        QTimer.singleShot(0, on_done)

    bridge.started.connect(started)
    bridge.finished.connect(splash.finish_step)
    bridge.all_done.connect(all_done)
    timer.timeout.connect(tick)
    timer.start()

    def work():
        for i, fn in enumerate(funcs):
            bridge.started.emit(i)
            _safe(fn)
            bridge.finished.emit(i)
        bridge.all_done.emit()

    threading.Thread(target=work, daemon=True, name="startup-imports").start()
