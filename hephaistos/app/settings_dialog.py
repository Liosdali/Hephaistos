"""Ayarlar penceresi (başlık çubuğu dişlisi): varsayılan yazıcı/reçine, otomatik kayıt, son projeler."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QSpinBox,
    QVBoxLayout, QWidget,
)

from ..core import profiles
from ..core import settings as S
from . import theme


class SettingsDialog(QDialog):
    def __init__(self, parent: QWidget | None, current: S.Settings):
        super().__init__(parent)
        self.setWindowTitle("Ayarlar")
        self.setMinimumWidth(520)
        self.setStyleSheet(theme.QSS + f"QDialog {{ background:{theme.CHROME}; }}"
                           f"QListWidget {{ background:{theme.BG}; border:1px solid {theme.BORDER}; }}")
        self.current = current
        self.open_path: str | None = None
        form = QFormLayout()
        self.printer = QComboBox()
        for p in profiles.printers():
            self.printer.addItem(p["name"], p["id"])
        self.resin = QComboBox()
        for r in profiles.resins():
            self.resin.addItem(r["name"], r["id"])
        self.autosave = QSpinBox()
        self.autosave.setRange(0, 60)
        self.autosave.setSuffix(" dk")
        self.autosave.setSpecialValueText("kapalı")
        self.autosave.setValue(current.autosave_minutes)
        for combo, val in ((self.printer, current.default_printer), (self.resin, current.default_resin)):
            combo.setCurrentIndex(max(0, combo.findData(val)))
        form.addRow("Varsayılan yazıcı", self.printer)
        form.addRow("Varsayılan reçine", self.resin)
        form.addRow("Otomatik kayıt", self.autosave)
        self.recent = QListWidget()
        for r in current.recent_projects:
            it = QListWidgetItem(Path(r).name + ("" if Path(r).exists() else "  · bulunamadı"))
            it.setData(Qt.UserRole, r)
            it.setToolTip(r)
            self.recent.addItem(it)
        self.recent.itemDoubleClicked.connect(self._open_recent)
        open_btn = QPushButton("Aç")
        open_btn.clicked.connect(lambda: self.recent.currentItem() and self._open_recent(self.recent.currentItem()))
        clear_btn = QPushButton("Listeyi temizle")
        clear_btn.clicked.connect(self.recent.clear)
        cancel = QPushButton("İptal")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Kaydet", objectName="accent")
        ok.setMinimumWidth(110)
        ok.clicked.connect(self.accept)
        rb = QHBoxLayout()
        rb.addWidget(open_btn)
        rb.addWidget(clear_btn)
        rb.addStretch(1)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(cancel)
        bottom.addWidget(ok)
        root = QVBoxLayout(self)
        root.addLayout(form)
        lab = QLabel("SON PROJELER")
        lab.setStyleSheet(f"color:{theme.MUTED}; font-family:'{theme.FONT_HEAD}'; font-weight:600; "
                          "letter-spacing:1px; font-size:10px; padding-top:8px;")
        root.addWidget(lab)
        root.addWidget(self.recent, 1)
        root.addLayout(rb)
        root.addLayout(bottom)

    def _open_recent(self, item) -> None:
        self.open_path = item.data(Qt.UserRole)
        self.accept()

    def result_settings(self) -> S.Settings:
        recent = [self.recent.item(i).data(Qt.UserRole) for i in range(self.recent.count())]
        return S.Settings(default_printer=self.printer.currentData(), default_resin=self.resin.currentData(),
                          autosave_minutes=self.autosave.value(), recent_projects=recent)
