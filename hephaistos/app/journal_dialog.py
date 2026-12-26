"""Baskı günlüğü penceresi: dışa aktarılan her yazıcı dosyası bir satır; sonuç ve not anında kaydedilir."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..core import journal
from ..core.slicing.export_goo import format_duration
from . import theme

COLUMNS = ("Tarih", "Proje", "Dosya", "Yazıcı", "Reçine", "Pozlama", "Katman", "Süre", "ml", "Maliyet", "Sonuç", "Not")
RESULTS = (("Bekliyor", ""), ("Tuttu", "ok"), ("Tutmadı", "fail"))
RESULT_COL, NOTE_COL = COLUMNS.index("Sonuç"), COLUMNS.index("Not")


class JournalDialog(QDialog):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Baskı günlüğü")
        self.resize(1120, 480)
        self.setStyleSheet(theme.QSS + f"QDialog {{ background:{theme.CHROME}; }}"
                           f"QTableWidget {{ background:{theme.BG}; border:1px solid {theme.BORDER};"
                           f" gridline-color:{theme.BORDER}; }}"
                           f"QHeaderView::section {{ background:{theme.CHROME}; color:{theme.MUTED}; border:0;"
                           f" border-bottom:1px solid {theme.BORDER}; padding:5px; }}")
        entries = journal.load()[::-1]                       # en yeni üstte
        self.table = QTableWidget(len(entries), len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        for r, e in enumerate(entries):
            f = Path(e.get("file", ""))
            cells = (e.get("date", ""), e.get("project", ""), f.name, e.get("printer", "").replace("ELEGOO ", ""),
                     e.get("resin", ""), f"{e.get('exposure_s', 0):g} s", str(e.get("layers", "")),
                     format_duration(e.get("seconds", 0)), f"{e.get('ml', 0):.1f}",
                     f"{e.get('cost', 0):.2f} {e.get('unit', '')}", "", e.get("note", ""))
            for c, t in enumerate(cells):
                it = QTableWidgetItem(t)
                it.setToolTip(str(f) if c == 2 else t)
                if c != NOTE_COL:
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setData(Qt.UserRole, e["id"])
                self.table.setItem(r, c, it)
            combo = QComboBox()
            for label, key in RESULTS:
                combo.addItem(label, key)
            combo.setCurrentIndex(max(0, combo.findData(e.get("result", ""))))
            combo.currentIndexChanged.connect(
                lambda _i, c=combo, k=e["id"]: self._save(k, result=c.currentData()))
            self.table.setCellWidget(r, RESULT_COL, combo)
        self.table.resizeColumnsToContents()
        self.table.setColumnWidth(RESULT_COL, 104)
        self.table.horizontalHeader().setSectionResizeMode(NOTE_COL, QHeaderView.Stretch)
        self.table.itemChanged.connect(self._note_changed)
        self.status = QLabel("Sonucu seçin, nota çift tıklayıp yazın; hemen kaydedilir." if entries else
                             "Henüz kayıt yok: yazıcı dosyası dışa aktarınca burada görünür.")
        self.status.setStyleSheet(f"color:{theme.MUTED};")
        close = QPushButton("Kapat")
        close.clicked.connect(self.accept)
        foot = QHBoxLayout()
        foot.addWidget(self.status, 1)
        foot.addWidget(close)
        lay = QVBoxLayout(self)
        lay.addWidget(self.table, 1)
        lay.addLayout(foot)

    def _note_changed(self, it: QTableWidgetItem) -> None:
        if it.column() == NOTE_COL:
            self._save(it.data(Qt.UserRole), note=it.text())

    def _save(self, entry_id: str, **changes) -> None:
        try:
            journal.update(entry_id, **changes)
            self.status.setText("Kaydedildi")
        except OSError as e:
            self.status.setText(f"Kaydedilemedi: {e}")
