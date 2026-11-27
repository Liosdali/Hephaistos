"""Etiket ve Boolean panelleri (Tango 'Label' / 'Boolean').

Etiket: metin, yükseklik, derinlik, kabartma/oyma ve yüzey (Ön/Arka/Sol/Sağ/Üst). Yazı, seçilen yönden
modelin merkezine atılan ışının çarptığı yüzeye, o yüzeyin normaliyle yerleşir.
Boolean: listede seçili ilk iki nesne A ve B; birleşim/fark (A−B)/kesişim. Sonuç A'nın yerine geçer, B silinir;
tek geri-al adımı. Tüm işlemler dünya koordinatında yapılır, sonuç nesnenin yerel koordinatına çevrilir.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QRadioButton, QVBoxLayout, QWidget,
)

from ..core import modeling as M
from ..core.commands import Batch, RemoveObjects, SetAttribute, SetMeshes
from . import theme

if TYPE_CHECKING:
    from .main_window import MainWindow

SIDES = [("front", "Ön (−Y)", (0, -1, 0)), ("back", "Arka (+Y)", (0, 1, 0)), ("left", "Sol (−X)", (-1, 0, 0)),
         ("right", "Sağ (+X)", (1, 0, 0)), ("top", "Üst (+Z)", (0, 0, 1))]


def _local(o, world):
    m = world.copy()
    m.apply_transform(np.linalg.inv(o.matrix))
    return m


def surface_hit(mesh, side_dir) -> tuple[np.ndarray, np.ndarray] | None:
    """`side_dir` yönünden modelin merkezine doğru ışın; ilk çarpma noktası ve yüzey normali."""
    d = np.asarray(side_dir, float)
    c = mesh.bounds.mean(axis=0)
    origin = c + d * (np.linalg.norm(mesh.extents) + 10)
    locs, _, tri = mesh.ray.intersects_location([origin], [-d], multiple_hits=True)
    if len(locs) == 0:
        return None
    k = int(np.argmin(np.linalg.norm(locs - origin, axis=1)))
    return locs[k], mesh.face_normals[tri[k]]


def _spin(lo, hi, val, dec, suffix):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setValue(val)
    s.setSuffix(suffix)
    s.setFixedWidth(86)
    return s


class LabelPanel(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        f = QFormLayout()
        f.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.text = QLineEdit("HEPHAISTOS")
        self.text.setMaxLength(40)
        self.height_ = _spin(1, 30, 4.0, 1, " mm")
        self.depth = _spin(0.2, 5, 0.6, 2, " mm")
        self.side = QComboBox()
        self.side.setFixedWidth(110)
        for key, text, _ in SIDES:
            self.side.addItem(text, key)
        f.addRow("Metin", self.text)
        f.addRow("Yükseklik", self.height_)
        f.addRow("Derinlik", self.depth)
        f.addRow("Yüzey", self.side)
        lay.addLayout(f)
        mode = QHBoxLayout()
        self.mode = QButtonGroup(self)
        for i, t in enumerate(["Kabartma", "Oyma"]):
            r = QRadioButton(t)
            r.setChecked(i == 0)
            self.mode.addButton(r, i)
            mode.addWidget(r)
        mode.addStretch(1)
        lay.addLayout(mode)
        self.run_btn = QPushButton("Etiket ekle", objectName="accent")
        self.run_btn.clicked.connect(self.run)
        lay.addWidget(self.run_btn)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        lay.addWidget(self.info)

    def sync(self) -> None:
        self.setEnabled(bool(self.win.selected_objects()))

    def run(self) -> bool:
        objs = self.win.selected_objects()
        txt = self.text.text().strip()
        if not objs or not txt:
            return False
        o = objs[0]
        world = o.world_mesh()
        side = next(d for k, _, d in SIDES if k == self.side.currentData())
        hit = surface_hit(world, side)
        if hit is None:
            self.info.setText("Bu yönden yüzeye ulaşılamadı")
            return False
        p, n = hit
        out = M.label(world, txt, p, n, height=self.height_.value(), depth=self.depth.value(),
                      emboss=self.mode.checkedId() == 0)
        self.win.history.push(SetMeshes([o], [_local(o, out)], "etiket"))
        self.info.setText(f"“{txt}” {self.side.currentText()} yüzeyine eklendi")
        return True


class MeasurePanel(QWidget):
    """Ölç: 3B'de iki yüzey noktası seç → mesafe ve ΔX/ΔY/ΔZ (Tango 'Measure')."""

    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self.points: list[np.ndarray] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.result = QLabel()
        self.result.setWordWrap(True)
        self.result.setStyleSheet(f"font-family:'{theme.FONT_HEAD}';")
        self.clear_btn = QPushButton("Temizle")
        self.clear_btn.clicked.connect(self.reset)
        note = QLabel("Modelde iki noktaya tıklayın. Üçüncü tık yeni ölçüm başlatır.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        for w in (self.result, self.clear_btn, note):
            lay.addWidget(w)
        self.reset()

    def reset(self) -> None:
        self.points = []
        self.result.setText("Nokta 1: —\nNokta 2: —")
        if self.win.viewport:
            self.win.viewport.show_measure([])

    def sync(self) -> None:
        if self.win.viewport and self.isVisible():
            self.win.viewport.start_picking(self.add_point)

    def add_point(self, p) -> dict | None:
        if p is None:
            return None
        if len(self.points) == 2:
            self.points = []
        self.points.append(np.asarray(p, float))
        if self.win.viewport:
            self.win.viewport.show_measure(self.points)
        if len(self.points) < 2:
            self.result.setText(f"Nokta 1: {self._fmt(self.points[0])}\nNokta 2: —")
            return None
        a, b = self.points
        d = b - a
        out = {"distance": float(np.linalg.norm(d)), "dx": float(d[0]), "dy": float(d[1]), "dz": float(d[2])}
        self.result.setText(f"<b style='font-size:16px'>{out['distance']:.2f} mm</b><br>"
                            f"ΔX {abs(d[0]):.2f} · ΔY {abs(d[1]):.2f} · ΔZ {abs(d[2]):.2f} mm")
        return out

    @staticmethod
    def _fmt(p) -> str:
        return f"({p[0]:.2f}, {p[1]:.2f}, {p[2]:.2f})"


class BooleanPanel(QWidget):
    OPS = [("union", "Birleşim (A ∪ B)"), ("difference", "Fark (A − B)"), ("intersect", "Kesişim (A ∩ B)")]

    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.pair = QLabel()
        self.pair.setWordWrap(True)
        self.op = QComboBox()
        for k, t in self.OPS:
            self.op.addItem(t, k)
        self.run_btn = QPushButton("Uygula", objectName="accent")
        self.run_btn.clicked.connect(self.run)
        note = QLabel("Nesne listesinde iki nesne seçin (Ctrl+tık). Sıra: listede üstteki A.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        for w in (self.pair, self.op, self.run_btn, note):
            lay.addWidget(w)

    def operands(self):
        sel = self.win.explicit_selection()
        return (sel[0], sel[1]) if len(sel) == 2 else None

    def sync(self) -> None:
        ab = self.operands()
        self.run_btn.setEnabled(ab is not None)
        self.pair.setText(f"A: {ab[0].name}\nB: {ab[1].name}" if ab else "İki nesne seçili değil")

    def run(self) -> bool:
        ab = self.operands()
        if ab is None:
            return False
        a, b = ab
        out = M.boolean(a.world_mesh(), b.world_mesh(), self.op.currentData())
        if len(out.faces) == 0:
            self.pair.setText("Sonuç boş (nesneler kesişmiyor olabilir)")
            return False
        cmds = [SetMeshes([a], [_local(a, out)]), RemoveObjects(self.win.scene, [b])]
        if a.supports is not None:  # şekil değişti: eski destek geçersiz (geri alınabilir)
            cmds += [SetAttribute([a], "supports", [None]), SetAttribute([a], "anchors", [None])]
        self.win.history.push(Batch(cmds, f"boolean: {self.op.currentText()}"))
        self.sync()
        return True
