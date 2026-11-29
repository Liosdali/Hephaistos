"""Otomatik Onar paneli (Tango 'Auto Repair' düzeni): sağlık raporu + tek düğmeyle onarım + ek araçlar.

Üst: seçili ilk nesnenin sağlık tablosu (sorunlu satırlar vurgu renginde).
Orta: seçenekler (katı yap, küçük kabukları sil). Alt: Otomatik Onar (vurgu), Mesh azalt (% + uygula).
Son: yapılan adımların günlüğü. Tüm değişiklikler SetMeshes ile tek geri-al adımı.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
import numpy as np
from PySide6.QtWidgets import (
    QCheckBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from ..core import analysis
from ..core import repair as R
from ..core.commands import SetMeshes
from . import theme

if TYPE_CHECKING:
    from .main_window import MainWindow


def health_rows(h: analysis.Health) -> list[tuple[str, str, bool]]:
    """(etiket, değer, sorun mu) satırları."""
    return [
        ("Kapalı (su geçirmez)", "evet" if h.watertight else "hayır", not h.watertight),
        ("Delik", str(h.holes), h.holes > 0),
        ("Açık kenar", str(h.boundary_edges), h.boundary_edges > 0),
        ("Manifold olmayan kenar", str(h.non_manifold_edges), h.non_manifold_edges > 0),
        ("Ters normal", "evet" if h.inverted else "hayır", h.inverted),
        ("Tutarlı yönelim", "evet" if h.winding_consistent else "hayır", not h.winding_consistent),
        ("Bozuk üçgen", str(h.degenerate_faces), h.degenerate_faces > 0),
        ("Çift üçgen", str(h.duplicate_faces), h.duplicate_faces > 0),
        ("Kabuk", str(h.bodies), False),
        ("Üçgen", f"{h.faces:,}".replace(",", "."), False),
        ("Hacim", f"{h.volume / 1000:.2f} ml", False),
    ]


ROW_COUNT = range(11)


def is_healthy(h: analysis.Health) -> bool:
    return not any(bad for _, _, bad in health_rows(h))


class RepairPanel(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.target = QLabel()
        self.target.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        self.report = QWidget()
        grid = QGridLayout(self.report)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setVerticalSpacing(1)
        self.cells: list[tuple[QLabel, QLabel]] = []
        for i in range(len(ROW_COUNT)):
            a, b = QLabel(), QLabel()
            b.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            grid.addWidget(a, i, 0)
            grid.addWidget(b, i, 1)
            self.cells.append((a, b))
        self.status = QLabel()
        self.solid = QCheckBox("Katı yap (iç içe kabukları birleştir)")
        self.shells = QCheckBox("Küçük serbest kabukları sil (< 0.5 mm³)")
        self.shells.setChecked(True)
        self.repair_btn = QPushButton("Otomatik Onar", objectName="accent")
        self.repair_btn.clicked.connect(self.run_repair)
        self.ratio = QDoubleSpinBox()
        self.ratio.setRange(5, 95)
        self.ratio.setValue(50)
        self.ratio.setSuffix(" % kalsın")
        self.dec_btn = QPushButton("Mesh azalt")
        self.dec_btn.clicked.connect(self.run_decimate)
        dec = QHBoxLayout()
        dec.addWidget(self.ratio, 1)
        dec.addWidget(self.dec_btn)
        self.log = QLabel()
        self.log.setWordWrap(True)
        self.log.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        for w in (self.target, self.status, self.report, self.solid, self.shells, self.repair_btn):
            lay.addWidget(w)
        lay.addLayout(dec)
        # ince duvar analizi (PreForm min. detay / Netfabb duvar kalınlığı): kırılgan yerler vurgu renginde
        thin = QHBoxLayout()
        self.thin_check = QCheckBox("İnce yerleri göster <")
        self.thin_check.setToolTip("Yerel kalınlığı eşikten az yüzler (parmak, kılıç ucu, saç teli…) vurgu renginde; "
                                   "ölçeklenen figürlerde kırılma riski")
        self.thin_mm = QDoubleSpinBox()
        self.thin_mm.setRange(0.1, 3.0)
        self.thin_mm.setSingleStep(0.1)
        self.thin_mm.setValue(0.4)
        self.thin_mm.setSuffix(" mm")
        thin.addWidget(self.thin_check, 1)
        thin.addWidget(self.thin_mm)
        self.thin_info = QLabel()
        self.thin_info.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        self.thin_check.toggled.connect(lambda _on: self._thin_changed())
        self.thin_mm.valueChanged.connect(lambda _v: self.thin_check.isChecked() and self._thin_changed())
        lay.addLayout(thin)
        lay.addWidget(self.thin_info)
        lay.addWidget(self.log)
        self.last_report: R.RepairReport | None = None

    def objects(self):
        return self.win.selected_objects()

    def sync(self) -> None:
        objs = self.objects()
        self.setEnabled(bool(objs))
        if not objs:
            self.target.setText("Nesne yok")
            self.report.hide()
            self.status.setText("")
            return
        o = objs[0]
        more = f" (+{len(objs) - 1} nesne daha onarılacak)" if len(objs) > 1 else ""
        self.target.setText(o.name + more)
        h = analysis.check(o.mesh)
        ok = is_healthy(h)
        self.status.setText("Sorun bulunmadı" if ok else "Onarım gerekiyor")
        self.status.setStyleSheet(f"font-weight:600; color:{'#7fcf7f' if ok else theme.ACCENT};")
        self.report.show()
        for (la, lb), (a, b, bad) in zip(self.cells, health_rows(h)):
            la.setText(a)
            lb.setText(b)
            lb.setStyleSheet(f"color:{theme.ACCENT if bad else theme.TEXT};")

    def _thin_changed(self) -> None:
        on, mm = self.thin_check.isChecked(), self.thin_mm.value()
        self.win.set_thin_view(on, mm)
        self.thin_info.setText(self.thin_report() if on else "")

    def thin_report(self) -> str:
        """Seçili nesnelerde ince alan ve en ince ölçülen kalınlık."""
        from ..core.analysis import thin_faces
        area, tmin = 0.0, np.inf
        for o in self.objects():
            w = o.world_mesh()
            mask, d = thin_faces(w, self.thin_mm.value())
            area += float(w.area_faces[mask].sum())
            if mask.any():
                tmin = min(tmin, float(d[mask].min()))
        if area == 0:
            return f"{self.thin_mm.value():g} mm'den ince yer yok"
        return f"İnce alan {area:.1f} mm² · en ince {tmin:.2f} mm"

    def report_text(self) -> str:
        return chr(10).join(f"{a.text()}: {b.text()}" for a, b in self.cells)

    def run_repair(self) -> R.RepairReport | None:
        objs = self.objects()
        if not objs:
            return None
        news, logs = [], []
        for o in objs:
            m, rep = R.repair(o.mesh, make_solid=self.solid.isChecked())
            if self.shells.isChecked():
                m, n = R.filter_small_shells(m)
                if n:
                    rep.log(f"{n} küçük kabuk silindi")
            news.append(m)
            logs.append(f"{o.name}: " + ("; ".join(rep.steps) or "değişiklik gerekmedi"))
            self.last_report = rep
        self.win.history.push(SetMeshes(objs, news, "otomatik onar"))
        self.log.setText("\n".join(logs))
        self.sync()
        return self.last_report

    def run_decimate(self) -> None:
        objs = self.objects()
        if not objs:
            return
        before = sum(len(o.mesh.faces) for o in objs)
        news = [R.decimate(o.mesh, ratio=self.ratio.value() / 100) for o in objs]
        self.win.history.push(SetMeshes(objs, news, "mesh azalt"))
        after = sum(len(o.mesh.faces) for o in objs)
        self.log.setText(f"Üçgen: {before:,} → {after:,}".replace(",", "."))
        self.sync()
