"""Boşalt / Delik paneli (Tango 'Hollow' ve 'Hole' düzeni).

Boşalt kipi: duvar kalınlığı, dolgu (yok / gyroid / bal peteği) ve hücre ölçüleri, kendini taşıyan boşluk,
otomatik drenaj deliği (çap, sayı). Delik kipi: reçine tuzağı/vantuz denetimi ve bulunan her bölgenin en
alçak noktasından plakaya doğru drenaj deliği. İşlemler dünya koordinatında yapılır (delikler gerçek Z
yönünde açılır), sonuç nesnenin yerel koordinatına geri çevrilir; her işlem tek geri-al adımıdır.
"""
from __future__ import annotations

import time
from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from ..core import holes as H
from ..core.commands import SetMeshes
from ..core.hollow import HollowSettings, hollow
from . import theme

if TYPE_CHECKING:
    from .main_window import MainWindow

INFILLS = [(None, "Yok"), ("gyroid", "Gyroid"), ("honeycomb", "Bal peteği")]


def _spin(lo, hi, val, dec, suffix):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setValue(val)
    s.setSuffix(suffix)
    s.setFixedWidth(92 + 10 * dec)            # ondalık + birim kesilmesin
    return s


def to_local(o, world_mesh):
    m = world_mesh.copy()
    m.apply_transform(np.linalg.inv(o.matrix))
    return m


def trap_holes(mesh, traps, diameter: float) -> list[dict]:
    """Her tuzak/vantuz bölgesinin en alçak noktasının altından, modelin tabanından yukarı dikey delik."""
    z0 = float(mesh.bounds[0][2])
    out = []
    for t in traps:
        x, y, z = t.lowest
        out.append(dict(point=(float(x), float(y), z0 - 0.5), direction=(0, 0, 1.0), diameter=diameter,
                        depth=float(z - z0) + 1.0))
    return out


class HollowPanel(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        d = HollowSettings()
        self.mode = "hollow"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.hollow_box = QWidget()
        f = QFormLayout(self.hollow_box)
        f.setContentsMargins(0, 0, 0, 0)
        f.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.wall = _spin(0.8, 10, d.wall, 2, " mm")
        self.infill = QComboBox()
        self.infill.setFixedWidth(100)
        for key, text in INFILLS:
            self.infill.addItem(text, key)
        self.cell = _spin(2, 30, d.infill_spacing, 1, " mm")
        self.rib = _spin(0.4, 4, d.infill_thickness, 2, " mm")
        self.self_sup = QCheckBox("Kendini taşıyan boşluk")
        self.auto_drain = QCheckBox("Drenaj deliklerini otomatik aç")
        self.auto_drain.setChecked(True)
        for label, w in [("Duvar kalınlığı", self.wall), ("Dolgu", self.infill), ("Hücre boyu", self.cell),
                         ("Dolgu kalınlığı", self.rib)]:
            f.addRow(label, w)
        f.addRow(self.self_sup)
        f.addRow(self.auto_drain)
        lay.addWidget(self.hollow_box)
        g = QFormLayout()
        g.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.diameter = _spin(0.8, 8, 2.0, 1, " mm")
        self.count = QSpinBox()
        self.count.setRange(1, 8)
        self.count.setValue(2)
        self.count.setFixedWidth(100)
        g.addRow("Delik çapı", self.diameter)
        self.count_label = QLabel("Delik sayısı")
        g.addRow(self.count_label, self.count)
        lay.addLayout(g)
        self.run_btn = QPushButton("Boşalt", objectName="accent")
        self.run_btn.clicked.connect(self.run)
        self.check_btn = QPushButton("Tuzak / vantuz denetle")
        self.check_btn.clicked.connect(self.check)
        lay.addWidget(self.run_btn)
        lay.addWidget(self.check_btn)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        lay.addWidget(self.info)

    def set_mode(self, mode: str) -> None:
        if mode == "honeycomb":  # Petek aracı: Boşalt + bal peteği dolgu ön ayarı
            mode = "hollow"
            self.infill.setCurrentIndex(self.infill.findData("honeycomb"))
        self.mode = mode
        hollow_mode = mode == "hollow"
        self.hollow_box.setVisible(hollow_mode)
        self.count.setVisible(hollow_mode)
        self.count_label.setVisible(hollow_mode)
        self.run_btn.setText("Boşalt" if hollow_mode else "Tuzaklara delik aç")
        self.info.setText("")
        self.sync()

    def objects(self):
        return self.win.selected_objects()

    def sync(self) -> None:
        self.setEnabled(bool(self.objects()))

    def settings(self) -> HollowSettings:
        return HollowSettings(wall=self.wall.value(), self_supporting=self.self_sup.isChecked(),
                              infill=self.infill.currentData(), infill_spacing=self.cell.value(),
                              infill_thickness=self.rib.value())

    def run(self) -> dict:
        objs = self.objects()
        if not objs:
            return {}
        mode, s, auto = self.mode, self.settings(), self.auto_drain.isChecked()
        infill, diameter, count = self.infill.currentData(), self.diameter.value(), self.count.value()
        stats: dict = {}                      # arka planda çalışıyorsa iş bitince dolar

        def compute(copies):
            t0 = time.time()
            news, n_holes, cavity = [], 0, 0.0
            for c in copies:
                world = c.world_mesh()
                if mode == "hollow":
                    res = hollow(world, s)
                    out, cavity = res.mesh, cavity + res.cavity_volume
                    if auto and res.inner is not None:
                        hs = (H.drain_every_cavity(world, res.inner, diameter) if infill else
                              H.auto_drain_holes(world, res.inner, diameter, count))
                        out = H.drill_many(out, hs)
                        n_holes += len(hs)
                else:
                    hs = trap_holes(world, H.find_traps(world), diameter)
                    out = H.drill_many(world, hs)
                    n_holes += len(hs)
                news.append(to_local(c, out))
            return news, {"holes": n_holes, "cavity_ml": cavity / 1000, "seconds": time.time() - t0}

        def apply(res):
            news, st = res
            stats.update(st)
            self.win.history.push(SetMeshes(objs, news, "boşalt" if mode == "hollow" else "delik aç"))
            msg = f"{st['holes']} delik açıldı · {st['seconds']:.1f} s"
            self.info.setText(f"Boşluk {st['cavity_ml']:.2f} ml · " + msg if mode == "hollow" else msg)

        self.win.run_job("Boşalt" if mode == "hollow" else "Delik aç", objs, compute, apply, self._failed)
        return stats

    def _failed(self, e: Exception) -> None:   # komut uygulanmadı: sahne değişmez
        tip = " — önce Onar'ı deneyin" if isinstance(e, ValueError) else ""
        self.info.setText(f"<span style='color:{theme.ACCENT}'>{str(e) or type(e).__name__}{tip}</span>")

    def check(self) -> list:
        found: list = []                      # arka planda çalışıyorsa iş bitince dolar
        objs = self.objects()
        if objs:
            self.win.run_job("Tuzak denetimi", objs, lambda copies: [t for c in copies for t in H.find_traps(c.world_mesh())],
                             lambda res: (found.extend(res), self._show_traps(res)), self._failed)
        return found

    def _show_traps(self, found: list) -> None:
        if not found:
            self.info.setText("Reçine tuzağı veya vantuz bulunmadı")
        else:
            n_t = sum(t.kind == "tuzak" for t in found)
            n_v = len(found) - n_t
            self.info.setText(f"<span style='color:{theme.ACCENT}'>{n_t} kapalı tuzak, {n_v} vantuz</span>"
                              f" — toplam {sum(t.volume for t in found) / 1000:.2f} ml. Delik açmak için "
                              "'Delik' aracını kullanın.")
