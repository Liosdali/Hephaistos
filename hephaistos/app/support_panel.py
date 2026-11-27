"""Destek Modülü paneli (Tango 'Support Module' düzeni: biçim seçimi + temel parametreler + tek düğme).

Biçim: Çubuk / Ağaç. Parametreler: ankraj aralığı, kritik açı, uç genişliği, gövde genişliği, Z kaldırma,
taban (izdüşüm / dışbükey / yok) ve kalınlığı. "Otomatik Destek" seçili nesnelere uygular (tek geri-al
adımı); "Desteği kaldır" modeli plakaya geri indirir. Varsayılanlar kullanıcının başarılı Tango baskılarına
kalibre (docs/DEVLOG 4.4).
"""
from __future__ import annotations

import time
from typing import TYPE_CHECKING

import trimesh.transformations as tf
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QRadioButton,
    QVBoxLayout, QWidget,
)

from ..core import transform as T
from ..core.commands import SetSupports
from ..core.supports.base import BaseSettings, SupportSettings, auto_support
from ..core.supports.geometry import BarSettings
from ..core.supports.points import AnchorSettings
from . import theme

if TYPE_CHECKING:
    from .main_window import MainWindow

BASES = [("projected", "İzdüşüm"), ("convex", "Dışbükey"), ("none", "Yok")]


def _spin(lo, hi, val, dec, suffix):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setValue(val)
    s.setSuffix(suffix)
    s.setFixedWidth(86)
    return s


class SupportPanel(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        a, b, base = AnchorSettings(), BarSettings(), BaseSettings()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        styles = QHBoxLayout()
        self.style_group = QButtonGroup(self)
        for i, (key, text) in enumerate([("bar", "Çubuk"), ("tree", "Ağaç")]):
            r = QRadioButton(text)
            r.setProperty("style", key)
            r.setChecked(i == 0)
            self.style_group.addButton(r, i)
            styles.addWidget(r)
        styles.addStretch(1)
        lay.addLayout(styles)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.spacing = _spin(0.8, 10, a.spacing, 2, " mm")
        self.angle = _spin(10, 80, a.critical_angle, 0, " °")
        self.tip = _spin(0.2, 2.0, b.tip_top_width, 2, " mm")
        self.body = _spin(0.5, 4.0, b.body_width, 2, " mm")
        self.lift = _spin(0, 30, SupportSettings().z_lift, 1, " mm")
        self.base_kind = QComboBox()
        self.base_kind.setFixedWidth(86)
        for key, text in BASES:
            self.base_kind.addItem(text, key)
        self.base_thick = _spin(0.2, 3.0, base.thickness, 2, " mm")
        for label, w in [("Ankraj aralığı", self.spacing), ("Kritik açı", self.angle), ("Uç genişliği", self.tip),
                         ("Gövde genişliği", self.body), ("Z kaldırma", self.lift), ("Taban", self.base_kind),
                         ("Taban kalınlığı", self.base_thick)]:
            form.addRow(label, w)
        lay.addLayout(form)
        self.run_btn = QPushButton("Otomatik Destek", objectName="accent")
        self.run_btn.clicked.connect(self.run)
        self.clear_btn = QPushButton("Desteği kaldır")
        self.clear_btn.clicked.connect(self.clear)
        lay.addWidget(self.run_btn)
        lay.addWidget(self.clear_btn)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        lay.addWidget(self.info)
        self._last = ""

    def objects(self):
        return self.win.selected_objects()

    def settings(self) -> SupportSettings:
        style = self.style_group.checkedButton().property("style")
        return SupportSettings(
            z_lift=self.lift.value(), style=style,
            anchors=AnchorSettings(spacing=self.spacing.value(), critical_angle=self.angle.value()),
            bars=BarSettings(tip_top_width=self.tip.value(), body_width=self.body.value()),
            base=BaseSettings(kind=self.base_kind.currentData(), thickness=self.base_thick.value()))

    def sync(self) -> None:
        objs = self.objects()
        self.setEnabled(bool(objs))
        n = sum(o.supports is not None for o in objs)
        self.clear_btn.setEnabled(n > 0)
        state = f"{len(objs)} nesne seçili, {n} tanesi destekli" if objs else "Nesne yok"
        self.info.setText(state + (f"\n{self._last}" if self._last else ""))

    def run(self) -> dict:
        objs = self.objects()
        if not objs:
            return {}
        s = self.settings()
        t0 = time.time()
        mats, sups, anchors, bars = [], [], 0, 0
        for o in objs:
            # desteksiz, plakaya oturmuş hâli temel alınır (yeniden desteklemede eski kaldırma birikmesin)
            base_m = T.drop_to_plate(o)
            keep, o.matrix = o.matrix, base_m
            world = o.world_mesh()
            o.matrix = keep
            _, res = auto_support(world, s)
            mats.append(tf.translation_matrix((0, 0, res.lift)) @ base_m)
            sups.append(res.mesh())
            anchors += len(res.anchors)
            bars += len(res.structure.bars)
        self.win.history.push(SetSupports(objs, mats, sups, "otomatik destek"))
        stats = {"anchors": anchors, "bars": bars, "seconds": time.time() - t0}
        self._last = f"Son üretim: {anchors} temas noktası, {bars} çubuk · {stats['seconds']:.1f} s"
        self.sync()
        return stats

    def clear(self) -> None:
        objs = [o for o in self.objects() if o.supports is not None]
        if objs:
            self.win.history.push(SetSupports(objs, [T.drop_to_plate(o) for o in objs], [None] * len(objs),
                                              "desteği kaldır"))
            self._last = ""
            self.sync()
