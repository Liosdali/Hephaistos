"""Geçmiş paneli (Tango 'History'): geri-al yığınının adımları; bir adıma tıklayınca o ana dönülür.

"Başlangıç" + uygulanan adımlar (normal) + geri alınmış adımlar (soluk). Geçerli konum vurgulu seçili satırdır.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from . import theme

if TYPE_CHECKING:
    from .main_window import MainWindow


class HistoryPanel(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget()
        self.list.setMinimumHeight(260)
        self.list.itemClicked.connect(lambda it: self.goto(it.data(Qt.UserRole)))
        self.note = QLabel("Bir adıma tıklayın: o ana dönülür (sonraki adımlar yinelenebilir kalır)")
        self.note.setWordWrap(True)
        self.note.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        lay.addWidget(self.list)
        lay.addWidget(self.note)
        self._syncing = False

    def sync(self) -> None:
        h = self.win.history
        entries, pos = h.entries(), h.position
        self._syncing = True
        self.list.clear()
        for n, text in enumerate(["Başlangıç"] + entries):
            it = QListWidgetItem(f"{n:>3}  {text}" if n else text)
            it.setData(Qt.UserRole, n)
            if n > pos:
                it.setForeground(QColor(theme.MUTED))
            self.list.addItem(it)
        self.list.setCurrentRow(pos)
        self.list.scrollToItem(self.list.currentItem())
        self._syncing = False
        # geri al payı süreç belleğinden ayrı görülebilsin (Aşama 1: Görev Yöneticisi'nde ayrılamıyordu)
        self.note.setText(f"Bir adıma tıklayın: o ana dönülür (sonraki adımlar yinelenebilir kalır)\n"
                          f"Geri al belleği: {h.held_bytes / 1e6:.0f} MB / {h.max_bytes / 1e6:.0f} MB "
                          f"(sınır aşılınca en eski adımlar unutulur)")

    def goto(self, n: int) -> None:
        if not self._syncing and n != self.win.history.position:
            self.win.history.goto(n)
