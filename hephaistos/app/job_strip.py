"""Uzun işler için 'yükleniyor' göstergesi (onaylı tasarım C · Üst şerit —
https://claude.ai/artifact/4bogKv1Pic8yJsF8mMmJUi).

3B görünümün tepesinde ince ilerleme çizgisi + üst ortada küçük hap: dönen işaret, iş adı, n / N, geçen süre,
(iş durdurulabiliyorsa) Durdur. Görünüm kullanılabilir kalır (çizgi fareyi geçirir). Sayısı bilinmeyen işte
çizgi belirsiz kayar. Bitince hap "✓ …" olarak 2.5 s kalır. Aynı anda birden çok iş varsa en yenisi gösterilir;
o bitince sürmekte olan bir öncekine döner.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from . import theme

OK = "#8fd19e"


class _Line(QWidget):
    def __init__(self, parent, strip: "JobStrip"):
        super().__init__(parent)
        self.strip = strip
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.CHROME))
        w = self.width()
        f = self.strip.fraction()
        if self.strip.done_text is not None:
            p.fillRect(0, 0, w, self.height(), QColor(OK))
        elif f is None:                                 # belirsiz: kayan parça
            t = (time.monotonic() * 0.6) % 1.0
            seg = w * 0.25
            p.fillRect(int(-seg + t * (w + seg)), 0, int(seg), self.height(), QColor(theme.ACCENT))
        else:
            p.fillRect(0, 0, int(w * f), self.height(), QColor(theme.ACCENT))
        p.end()


class _Spinner(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(14, 14)
        self.ok = False

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(2, 2, 10, 10)
        if self.ok:
            p.setPen(QPen(QColor(OK), 2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(3, 7, 6, 10)
            p.drawLine(6, 10, 11, 4)
        else:
            p.setPen(QPen(QColor(theme.BORDER2), 2.4))
            p.drawEllipse(r)
            p.setPen(QPen(QColor(theme.ACCENT), 2.4, Qt.SolidLine, Qt.RoundCap))
            a = int((time.monotonic() * 360 * 1.4) % 360)
            p.drawArc(r, -a * 16, 100 * 16)
        p.end()


class JobStrip(QObject):
    def __init__(self, host: QWidget):
        super().__init__(host)
        self.host = host
        self._jobs: dict[int, dict] = {}
        self._next = 1
        self._shown: int | None = None
        self.done_text: str | None = None
        self.line = _Line(host, self)
        self.line.hide()
        self.pill = QFrame(host)
        self.pill.setObjectName("jobPill")
        self.pill.setStyleSheet(f"QFrame#jobPill {{ background:{theme.CHROME}; border:1px solid {theme.BORDER2};"
                                " border-radius:16px; }")
        lay = QHBoxLayout(self.pill)
        lay.setContentsMargins(12, 4, 5, 4)
        lay.setSpacing(9)
        self.spinner = _Spinner(self.pill)
        self.text = QLabel()
        self.text.setStyleSheet(f"color:{theme.TEXT}; border:0; background:transparent;")
        self.text.setTextFormat(Qt.RichText)
        self.stop_btn = QPushButton("Durdur")
        self.stop_btn.setStyleSheet(f"QPushButton {{ background:{theme.BORDER}; border:1px solid #555555;"
                                    " border-radius:11px; padding:3px 12px; font-size:11px; }")
        self.stop_btn.clicked.connect(self._stop_clicked)
        lay.addWidget(self.spinner)
        lay.addWidget(self.text)
        lay.addWidget(self.stop_btn)
        self.pill.hide()
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide_now)

    # ------------------------------------------------------------ iş API'si
    def start(self, title: str, total: int | None = None, cancel=None) -> int:
        t = self._next
        self._next += 1
        self._jobs[t] = {"title": title, "total": total, "done": 0, "detail": "", "cancel": cancel,
                         "t0": time.monotonic()}
        self._show(t)
        return t

    def progress(self, token: int, done: int, total: int | None = None, detail: str = "") -> None:
        j = self._jobs.get(token)
        if j is None:
            return
        j["done"] = done
        if total is not None:
            j["total"] = total
        if detail:
            j["detail"] = detail
        if token == self._shown:
            self._render()

    def finish(self, token: int, text: str | None = None, quiet: bool = False) -> None:
        j = self._jobs.pop(token, None)
        if j is None:
            return
        if token != self._shown:
            return
        if self._jobs:                                   # sürmekte olan bir önceki işe dön
            self._show(max(self._jobs))
            return
        if quiet:
            self.hide_now()
            return
        self._timer.stop()
        self.done_text = text or f"{j['title']} bitti"
        self.spinner.ok = True
        self.stop_btn.hide()
        self.text.setText(f"<span style='color:{OK}; font-weight:700'>{self.done_text}</span>")
        self._relayout()
        self.line.update()
        self._hide_timer.start(2500)

    def hide_now(self) -> None:
        if self._jobs:
            return
        self._timer.stop()
        self._shown, self.done_text = None, None
        self.pill.hide()
        self.line.hide()

    def fraction(self) -> float | None:
        j = self._jobs.get(self._shown) if self._shown is not None else None
        if j is None or not j["total"]:
            return None
        return max(0.0, min(1.0, j["done"] / j["total"]))

    # ------------------------------------------------------------ iç
    def _show(self, token: int) -> None:
        self._hide_timer.stop()
        self._shown, self.done_text = token, None
        self.spinner.ok = False
        self.reset_stop()
        self.pill.show()
        self.line.show()
        self._render()
        self._timer.start()

    def _render(self) -> None:
        j = self._jobs.get(self._shown)
        if j is None:
            return
        parts = [f"<b style='color:#ffffff'>{j['title']}</b>"]
        if j["total"]:
            parts.append(f"{j['done']} / {j['total']}")
        parts.append(f"{time.monotonic() - j['t0']:.0f} s")
        if j["detail"]:
            parts.append(j["detail"])
        self.text.setText(f"<span style='color:{theme.MUTED}'>" + "  ·  ".join(parts) + "</span>")
        self.stop_btn.setVisible(j["cancel"] is not None)
        self._relayout()
        self.line.update()

    def _tick(self) -> None:
        self._render()
        self.spinner.update()

    def _stop_clicked(self) -> None:
        j = self._jobs.get(self._shown)
        if j is not None and j["cancel"] is not None:
            self.stop_btn.setEnabled(False)
            self.stop_btn.setText("Durduruluyor…")
            j["cancel"]()

    def _relayout(self) -> None:
        self.place(self.host.width())

    def place(self, width: int) -> None:
        self.line.setGeometry(0, 0, width, 3)
        self.pill.adjustSize()
        self.pill.move(max(0, (width - self.pill.width()) // 2), 12)
        self.line.raise_()
        self.pill.raise_()

    def reset_stop(self) -> None:
        self.stop_btn.setEnabled(True)
        self.stop_btn.setText("Durdur")
