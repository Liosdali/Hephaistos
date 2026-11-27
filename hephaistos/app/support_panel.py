"""Destek Modülü paneli (Tango 'Support Module' düzeni: biçim seçimi + temel parametreler + tek düğme).

Biçim: Çubuk / Ağaç. Parametreler: ankraj aralığı, kritik açı, uç genişliği, gövde genişliği, Z kaldırma,
taban (izdüşüm / dışbükey / yok) ve kalınlığı. "Otomatik Destek" seçili nesnelere uygular (tek geri-al
adımı); "Desteği kaldır" modeli plakaya geri indirir. Varsayılanlar kullanıcının başarılı Tango baskılarına
kalibre (docs/DEVLOG 4.4).
"""
from __future__ import annotations

import time
from typing import TYPE_CHECKING

import numpy as np
import trimesh.transformations as tf
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QRadioButton,
    QVBoxLayout, QWidget,
)

from ..core import transform as T
from ..core.commands import SetSupports
from ..core.supports.base import BaseSettings, SupportSettings, auto_support
from ..core.supports.geometry import BarSettings
from ..core.supports.points import AnchorSettings, Anchors, add_anchor, remove_near
from . import theme

if TYPE_CHECKING:
    from .main_window import MainWindow

def transform_anchors(a: Anchors, m: np.ndarray) -> Anchors:
    """Temas noktalarını 4×4 matrisle dönüştürür (normaller döndürme kısmıyla, birim uzunlukta)."""
    pts = tf.transform_points(a.points, m) if len(a.points) else a.points.copy()
    n = a.normals @ m[:3, :3].T
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    return Anchors(pts, n, a.kinds.copy())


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
        self.show_oh = QCheckBox("Çıkıntıları göster (kritik açıya göre)")
        self.show_oh.toggled.connect(lambda on: self.win.set_overhang_view(on, self.angle.value()))
        self.angle.valueChanged.connect(lambda v: self.show_oh.isChecked() and self.win.set_overhang_view(True, v))
        lay.addWidget(self.show_oh)
        self.run_btn = QPushButton("Otomatik Destek", objectName="accent")
        self.run_btn.clicked.connect(self.run)
        self.clear_btn = QPushButton("Desteği kaldır")
        self.clear_btn.clicked.connect(self.clear)
        self.edit_btn = QPushButton("Elle düzenle")
        self.edit_btn.setCheckable(True)
        self.edit_btn.setToolTip("Açıkken: modele tıkla → temas noktası ekle · Shift+tık → yakındaki noktayı sil")
        self.edit_btn.toggled.connect(self._edit_toggled)
        lay.addWidget(self.run_btn)
        lay.addWidget(self.edit_btn)
        lay.addWidget(self.clear_btn)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.RichText)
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
        self.edit_btn.setEnabled(any(o.anchors is not None for o in objs))
        if not self.edit_btn.isEnabled() and self.edit_btn.isChecked():
            self.edit_btn.setChecked(False)
        state = f"{len(objs)} nesne seçili, {n} tanesi destekli" if objs else "Nesne yok"
        self.info.setText(state + (f"<br>{self._last}" if self._last else ""))

    def run(self) -> dict:
        objs = self.objects()
        if not objs:
            return {}
        s = self.settings()
        t0 = time.time()
        mats, sups, ancs, anchors, bars = [], [], [], 0, 0
        for o in objs:
            # desteksiz, plakaya oturmuş hâli temel alınır (yeniden desteklemede eski kaldırma birikmesin)
            base_m = T.drop_to_plate(o)
            keep, o.matrix = o.matrix, base_m
            world = o.world_mesh()
            o.matrix = keep
            _, res = auto_support(world, s)
            new_m = tf.translation_matrix((0, 0, res.lift)) @ base_m
            mats.append(new_m)
            sups.append(res.mesh())
            ancs.append(transform_anchors(res.anchors, np.linalg.inv(new_m)))
            anchors += len(res.anchors)
            bars += len(res.structure.bars)
        self.win.history.push(SetSupports(objs, mats, sups, "otomatik destek", new_anchors=ancs))
        stats = {"anchors": anchors, "bars": bars, "seconds": time.time() - t0}
        stats["islands"] = self.verify(objs)
        self._last = (f"Son üretim: {anchors} temas noktası, {bars} çubuk · {stats['seconds']:.1f} s<br>"
                      + self._verify_text(stats["islands"]))
        self.sync()
        return stats

    def verify(self, objs=None) -> list:
        """Desteklenmiş nesnelerde kalan desteksiz adalar (Tango baskılarında tolere edilen 0.05 mm² üstü)."""
        from ..core.supports.base import verify_support
        out = []
        for o in (objs if objs is not None else self.objects()):
            if o.supports is not None:
                out += verify_support(o.world_mesh(), o.supports)
        return out

    @staticmethod
    def _verify_text(isl) -> str:
        if not isl:
            return "Doğrulama: desteksiz ada kalmadı ✓"
        area = sum(i.area_mm2 for i in isl)
        return (f"<span style='color:{theme.ACCENT}'>Doğrulama: {len(isl)} desteksiz ada kaldı "
                f"(toplam {area:.2f} mm², en alttaki z {isl[0].z:.2f} mm) — Elle düzenle ile nokta ekleyin</span>")

    def clear(self) -> None:
        objs = [o for o in self.objects() if o.supports is not None]
        if objs:
            self.win.history.push(SetSupports(objs, [T.drop_to_plate(o) for o in objs], [None] * len(objs),
                                              "desteği kaldır"))
            self._last = ""
            self.sync()

    # ------------------------------------------------------------ elle düzenleme
    def edit_target(self):
        objs = [o for o in self.objects() if o.anchors is not None]
        return objs[0] if objs else None

    def _rebuild(self, o, world_anchors: Anchors, text: str) -> int:
        """Düzenlenmiş temas noktalarıyla desteği yeniden kurar (kaldırma yüksekliği korunur)."""
        s = self.settings()
        base_m = T.drop_to_plate(o)
        s.z_lift = float(T._bounds(o)[0][2])
        keep, o.matrix = o.matrix, base_m
        world = o.world_mesh()
        o.matrix = keep
        _, res = auto_support(world, s, anchors=world_anchors)
        new_m = tf.translation_matrix((0, 0, res.lift)) @ base_m
        self.win.history.push(SetSupports([o], [new_m], [res.mesh()], text,
                                          new_anchors=[transform_anchors(world_anchors, np.linalg.inv(new_m))]))
        self._last = (f"Elle düzenleme: {len(world_anchors)} temas noktası, {len(res.structure.bars)} çubuk<br>"
                      + self._verify_text(self.verify([o])))
        self.sync()
        return len(world_anchors)

    def world_anchors(self, o) -> Anchors:
        return transform_anchors(o.anchors, o.matrix)

    def add_point(self, world_point) -> int:
        o = self.edit_target()
        if o is None:
            return 0
        return self._rebuild(o, add_anchor(o.world_mesh(), self.world_anchors(o), world_point), "temas noktası ekle")

    def remove_point(self, world_point, radius: float = 1.0) -> int:
        o = self.edit_target()
        if o is None:
            return 0
        a = self.world_anchors(o)
        b = remove_near(a, world_point, radius)
        if len(b) == len(a):
            return len(a)
        return self._rebuild(o, b, "temas noktası sil")

    def _edit_toggled(self, on: bool) -> None:
        vp = self.win.viewport
        if vp is None:
            return
        if on:
            vp.start_picking(self._picked)
            self.win.hint.setText("Elle düzenleme: modele tıkla → nokta ekle · Shift+tık → nokta sil")
        else:
            vp.stop_picking()

    def _picked(self, point) -> None:
        from PySide6.QtCore import Qt as _Qt
        from PySide6.QtWidgets import QApplication
        if point is None:
            return
        if QApplication.keyboardModifiers() & _Qt.ShiftModifier:
            self.remove_point(point, radius=1.5)
        else:
            self.add_point(point)
