"""Taşı / Döndür / Ölçekle yüzen paneli (Tango düzeni: araç seçilince görünümün solunda açılır).

Değerler seçili ilk nesneden okunur; değişiklik tüm seçili nesnelere uygulanır ve tek geri-al adımıdır.
Konum: XY merkez, Z alt yüz (plakaya göre). Ölçek pivotu: XY merkez, alt Z (model plakada kalır).
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import trimesh.transformations as tf
from PySide6.QtWidgets import (
    QCheckBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from ..core import transform as T
from ..core.commands import SetMatrices
from . import theme

if TYPE_CHECKING:
    from .main_window import MainWindow

TITLES = {"move": "Taşı", "rotate": "Döndür", "scale": "Ölçekle"}
AX = "XYZ"


def _spin(lo: float, hi: float, dec: int, suffix: str) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setSuffix(suffix)
    s.setKeyboardTracking(False)  # yazarken değil, Enter/odak kaybında uygula
    s.setMinimumWidth(110)
    return s


def _axis_label(a: str) -> QLabel:
    col = {"X": "#e86b6b", "Y": "#7fcf7f", "Z": "#6b9be8"}[a]
    lab = QLabel(a)
    lab.setStyleSheet(f"color:{col}; font-weight:700; font-family:'{theme.FONT_HEAD}';")
    lab.setFixedWidth(14)
    return lab


def rotated_on_plate(obj, angles) -> np.ndarray:
    """XYZ sırasıyla pivot etrafında döndürür, sonra alt yüzü eski alt seviyeye (plakaya) oturtur."""
    c = T.pivot(obj)
    z0 = T._bounds(obj)[0][2]
    m = obj.matrix
    for a, deg in zip(AX, angles):
        if deg:
            m = tf.rotation_matrix(np.radians(deg), T.AXES[a.lower()], c) @ m
    dz = z0 - T._bounds(obj, m)[0][2]
    return tf.translation_matrix((0, 0, dz)) @ m


class TransformPanel(QWidget):
    """FloatingPanel gövdesine yerleşen içerik; kip değişince yeniden kurulur."""

    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self.mode = "move"
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._inner: QWidget | None = None
        self.grid = QGridLayout()
        self.spins: list[QDoubleSpinBox] = []
        self.buttons: dict[str, QPushButton] = {}
        self.uniform: QCheckBox | None = None
        self.percent: QDoubleSpinBox | None = None
        self._base_size = np.ones(3)
        self._updating = False

    # ---------------------------------------------------------------- kurulum
    def set_mode(self, mode: str) -> None:
        self.mode = mode
        if self._inner is not None:  # QGridLayout satır sayısı küçülmez → her kipte yeni kap
            self._inner.hide()
            self._inner.setParent(None)
            self._inner.deleteLater()
        self._inner = QWidget()
        self.grid = QGridLayout(self._inner)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setVerticalSpacing(6)
        self._outer.addWidget(self._inner)
        self.spins, self.buttons, self.uniform, self.percent = [], {}, None, None
        if mode == "move":
            for i, a in enumerate(AX):
                s = _spin(-1000, 1000, 2, " mm")
                s.valueChanged.connect(lambda _v: self._apply_move())
                self._row(i, a, s)
            self._buttons(3, [("center", "Plakada ortala", self._center), ("drop", "Plakaya indir", self._drop)])
        elif mode == "rotate":
            for i, a in enumerate(AX):
                self._row(i, a, _spin(-360, 360, 1, " °"))
            self._buttons(3, [("apply", "Döndür", self._apply_rotate), ("flat", "En büyük yüz aşağı", self._flat)])
            self._buttons(4, [(f"q{a}", f"{a} +90°", lambda a=a: self._quick(a)) for a in AX])
        else:
            for i, a in enumerate(AX):
                s = _spin(0.01, 2000, 2, " mm")
                s.valueChanged.connect(lambda _v, i=i: self._apply_size(i))
                self._row(i, a, s)
            self.percent = _spin(1, 10000, 1, " %")
            self.percent.valueChanged.connect(lambda _v: self._apply_percent())
            self.grid.addWidget(QLabel("Oran"), 3, 0, 1, 1)
            self.grid.addWidget(self.percent, 3, 1, 1, 2)
            self.uniform = QCheckBox("Orantılı")
            self.uniform.setChecked(True)
            self.grid.addWidget(self.uniform, 4, 1, 1, 2)
            self._buttons(5, [(f"m{a}", f"Ayna {a}", lambda a=a: self._mirror(a)) for a in AX])
        self.sync()

    def _row(self, i: int, a: str, s: QDoubleSpinBox) -> None:
        self.grid.addWidget(_axis_label(a), i, 0)
        self.grid.addWidget(s, i, 1, 1, 2)
        self.spins.append(s)

    def _buttons(self, row: int, items) -> None:
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 2, 0, 0)
        for key, text, fn in items:
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, fn=fn: fn())
            h.addWidget(b)
            self.buttons[key] = b
        self.grid.addWidget(box, row, 0, 1, 3)

    # ---------------------------------------------------------------- durum
    def objects(self):
        return [o for o in self.win.selected_objects() if not o.locked]   # kilitliler dönüşmez

    def sync(self) -> None:
        """Panel değerlerini seçili ilk nesneden yeniler (komut çalıştırmadan)."""
        objs = self.objects()
        self.setEnabled(bool(objs))
        if not objs:
            return
        self._updating = True
        try:
            o = objs[0]
            if self.mode == "move":
                vals = T.position(o)
            elif self.mode == "scale":
                vals = T.size(o)
                self._base_size = vals.copy()
                self.percent.setValue(100)
            else:
                vals = np.zeros(3)
            for s, v in zip(self.spins, vals):
                s.setValue(float(v))
        finally:
            self._updating = False

    def _push(self, news, text: str, resync: bool = True) -> None:
        self.win.history.push(SetMatrices(self.objects(), news, text))
        if resync:
            self.sync()

    # ---------------------------------------------------------------- eylemler
    def _apply_move(self) -> None:
        if self._updating:
            return
        objs = self.objects()
        delta = np.array([s.value() for s in self.spins]) - T.position(objs[0])
        if np.abs(delta).max() > 1e-9:
            self._push([T.translate(o, delta) for o in objs], "taşı")

    def _center(self) -> None:
        self._push([T.center_on_plate(o, self.win.scene.volume) for o in self.objects()], "ortala")

    def _drop(self) -> None:
        self._push([T.drop_to_plate(o) for o in self.objects()], "plakaya indir")

    def _rotate(self, angles) -> None:
        self._push([rotated_on_plate(o, angles) for o in self.objects()], "döndür")

    def _apply_rotate(self) -> None:
        angles = [s.value() for s in self.spins]
        if any(angles):
            self._rotate(angles)
            for s in self.spins:
                s.setValue(0)

    def _quick(self, a: str) -> None:
        self._rotate([90.0 if x == a else 0.0 for x in AX])

    def _flat(self) -> None:
        self._push([T.lay_flat_largest(o) for o in self.objects()], "yüzeye yatır")

    def _apply_size(self, i: int) -> None:
        if self._updating:
            return
        objs = self.objects()
        f = self.spins[i].value() / T.size(objs[0])[i]
        if abs(f - 1) < 1e-9:
            return
        factors = np.full(3, f) if self.uniform.isChecked() else np.where(np.arange(3) == i, f, 1.0)
        self._push([T.scale(o, factors) for o in objs], "ölçekle")

    def _apply_percent(self) -> None:
        if self._updating:
            return
        objs = self.objects()
        f = self.percent.value() / 100 * self._base_size[0] / T.size(objs[0])[0]
        if abs(f - 1) < 1e-9:
            return
        self._push([T.scale(o, f) for o in objs], "ölçekle", resync=False)
        self._updating = True  # yüzde, panel açılışındaki boyuta göre kalır; mm alanlarını güncelle
        try:
            for s, v in zip(self.spins, T.size(objs[0])):
                s.setValue(float(v))
        finally:
            self._updating = False

    def _mirror(self, a: str) -> None:
        self._push([T.mirror(o, a.lower()) for o in self.objects()], "ayna")
