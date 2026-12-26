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
    s.setFixedWidth(92 + 10 * dec)            # ondalık + birim kesilmesin ("25,00 mm")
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


class CutPanel(QWidget):
    """Kes (onaylı tasarım K-A): eksen + konum + eğim, bağlantı pimi (ayrı dowel), kesik yüzü plakaya yatır.
    Kesme düzlemi 3B'de yarı saydam vurgu renginde önizlenir; sonuç tek geri-al adımı."""

    def __init__(self, win: "MainWindow"):
        super().__init__()
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtWidgets import QCheckBox, QSlider
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.target = QLabel()
        self.target.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        lay.addWidget(self.target)
        ax = QHBoxLayout()
        ax.addWidget(QLabel("Eksen"))
        self.axis = QButtonGroup(self)
        for i, (k, t) in enumerate([("z", "Z"), ("x", "X"), ("y", "Y")]):
            r = QRadioButton(t)
            r.setProperty("axis", k)
            r.setChecked(i == 0)
            self.axis.addButton(r, i)
            ax.addWidget(r)
        ax.addStretch(1)
        lay.addLayout(ax)
        self.pos = QSlider(Qt.Horizontal)
        self.pos.setRange(0, 1000)
        self.pos.setValue(500)
        self.offset = _spin(-1000, 1000, 0, 2, " mm")
        row = QHBoxLayout()
        row.addWidget(QLabel("Konum"))
        row.addWidget(self.pos, 1)
        row.addWidget(self.offset)
        lay.addLayout(row)
        f = QFormLayout()
        f.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.tilt_x = _spin(-60, 60, 0, 0, " °")
        self.tilt_y = _spin(-60, 60, 0, 0, " °")
        f.addRow("Eğim X", self.tilt_x)
        f.addRow("Eğim Y", self.tilt_y)
        self.cut_mode = QComboBox()
        for k, t in (("plane", "Düz"), ("path", "Çizgi"), ("closed", "Kapalı şekil")):
            self.cut_mode.addItem(t, k)
        f.addRow("Kesim", self.cut_mode)
        lay.addLayout(f)
        # çizgi / kapalı şekil: kesme düzleminde tıklanan noktalar
        self._path: list = []
        self._path_box = QWidget()
        pb = QVBoxLayout(self._path_box)
        pb.setContentsMargins(0, 0, 0, 0)
        self.draw = QPushButton(checkable=True)
        self.draw.toggled.connect(self._draw_toggled)
        prow = QHBoxLayout()
        self.undo_point = QPushButton("Son noktayı sil")
        self.undo_point.clicked.connect(lambda: self._edit_path(self._path[:-1]))
        self.clear_path = QPushButton("Temizle")
        self.clear_path.clicked.connect(lambda: self._edit_path([]))
        prow.addWidget(self.undo_point)
        prow.addWidget(self.clear_path)
        self.smooth = QCheckBox("Köşeleri yumuşat (eğri)")
        self.smooth.toggled.connect(lambda _v: self._preview())
        pb.addWidget(self.draw)
        pb.addLayout(prow)
        pb.addWidget(self.smooth)
        lay.addWidget(self._path_box)
        from PySide6.QtWidgets import QGridLayout
        self._conn_box = QWidget()
        con = QGridLayout(self._conn_box)         # 5 seçenek tek satıra sığmıyor: 2 sütun
        con.setContentsMargins(0, 0, 0, 0)
        con.addWidget(QLabel("Bağlantı"), 0, 0)
        self.connector = QButtonGroup(self)
        for i, (k, t) in enumerate([("none", "Yok"), ("pin", "Pim"), ("plug", "Geçme"), ("dovetail", "Kırlangıç"),
                                         ("snap", "Snap"), ("magnet", "Mıknatıs")]):
            r = QRadioButton(t)
            r.setProperty("conn", k)
            r.setChecked(k == "pin")
            self.connector.addButton(r, i)
            con.addWidget(r, i // 2, 1 + i % 2)
        con.setColumnStretch(3, 1)
        lay.addWidget(self._conn_box)
        g = QFormLayout()
        g.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.pin_d = _spin(1.0, 10.0, 3.0, 1, " mm")
        self.pin_depth = _spin(1.0, 15.0, 4.0, 1, " mm")
        self.tol = _spin(0.0, 0.6, 0.15, 2, " mm")
        self.pin_shape = QComboBox()
        for k, t in (("circle", "Daire"), ("hex", "Altıgen"), ("square", "Kare")):
            self.pin_shape.addItem(t, k)
        self.taper = _spin(0.5, 1.0, 1.0, 2, "")
        self.dovetail_width = _spin(2.0, 30.0, 6.0, 1, " mm")
        self.dovetail_depth = _spin(1.0, 15.0, 3.0, 1, " mm")
        self.dovetail_angle = _spin(5.0, 30.0, 15.0, 0, " °")
        self.cut_gap = _spin(0.0, 2.0, 0.0, 2, " mm")
        self._manual: list = []                   # elle pim yerleri (dünya, plaka koordinatı)
        self.pick_pins = QPushButton(checkable=True)
        self.pick_pins.toggled.connect(self._pin_pick_toggled)
        self.clear_pins = QPushButton("Otomatiğe dön")
        self.clear_pins.clicked.connect(self._clear_manual)
        self.magnet_preset = QComboBox()
        for d, h in ((6.0, 2.0), (5.0, 3.0), (8.0, 3.0), (10.0, 2.0)):
            self.magnet_preset.addItem(f"{d:g} × {h:g} mm", f"{d:g}x{h:g}")
        self.magnet_preset.addItem("Özel", None)
        self.magnet_d = _spin(2.0, 30.0, 6.0, 1, " mm")
        self.magnet_h = _spin(0.5, 10.0, 2.0, 1, " mm")
        self.magnet_recess = _spin(0.0, 2.0, 0.0, 2, " mm")
        self.magnet_preset.currentIndexChanged.connect(self._magnet_preset_changed)
        for w in (self.magnet_d, self.magnet_h, self.magnet_recess):
            w.valueChanged.connect(lambda _v: self._preview())
        self.plug_side = QComboBox()
        for k, t in (("b", "Parça 2"), ("a", "Parça 1")):
            self.plug_side.addItem(t, k)
        g.addRow("Pim Ø", self.pin_d)
        g.addRow("Pim şekli", self.pin_shape)
        g.addRow("Koniklik", self.taper)
        g.addRow("Derinlik", self.pin_depth)
        g.addRow("Ray genişliği", self.dovetail_width)
        g.addRow("Ray derinliği", self.dovetail_depth)
        g.addRow("Ray açısı", self.dovetail_angle)
        g.addRow("Mıknatıs", self.magnet_preset)
        g.addRow("Çap", self.magnet_d)
        g.addRow("Kalınlık", self.magnet_h)
        g.addRow("Gömme", self.magnet_recess)
        g.addRow("Çıkıntı", self.plug_side)
        g.addRow("Pim yeri", self.pick_pins)
        g.addRow("", self.clear_pins)
        self._update_pin_text()
        g.addRow("Tolerans", self.tol)
        g.addRow("Yüz boşluğu", self.cut_gap)
        self._conn_form = g
        lay.addLayout(g)
        self.lay_flat = QCheckBox("Kesik yüzleri plakaya yatır")
        self.lay_flat.setChecked(True)
        lay.addWidget(self.lay_flat)
        self.run_btn = QPushButton("Kes", objectName="accent")
        self.run_btn.clicked.connect(self.run)
        lay.addWidget(self.run_btn)
        self.info = QLabel(self.CONN_INFO["pin"])
        self.info.setWordWrap(True)
        self.info.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        lay.addWidget(self.info)
        lay.addStretch(1)                         # kısa içerikte (Çizgi kipi) boşluk satırlar arasına dağılmasın
        self._sync_lock = False
        self.connector.idClicked.connect(lambda _i: (self._connector_changed(), self._preview()))
        self.cut_mode.currentIndexChanged.connect(lambda _i: (self._connector_changed(), self._preview()))
        self._update_path_text()
        self.pin_shape.currentIndexChanged.connect(lambda _i: self._shape_changed())
        # bağlantı önizlemesi boolean ister: kaydırırken her adımda değil, durunca hesaplanır
        self._conn_timer = QTimer(self, singleShot=True, interval=250)
        self._conn_timer.timeout.connect(self._preview_connectors)
        for w in (self.pin_d, self.pin_depth, self.tol, self.taper, self.cut_gap, self.dovetail_width,
                  self.dovetail_depth, self.dovetail_angle):
            w.valueChanged.connect(lambda _v: self._preview())
        for w in (self.pin_shape, self.plug_side):
            w.currentIndexChanged.connect(lambda _i: self._preview())
        self._connector_changed()
        self.axis.idClicked.connect(lambda _i: self._axis_changed())
        self.pos.valueChanged.connect(self._slider_moved)
        self.offset.valueChanged.connect(lambda _v: self._preview())
        for w in (self.tilt_x, self.tilt_y):
            w.valueChanged.connect(lambda _v: self._preview())

    CONN_INFO = {
        "none": "Parçalar bağlantısız kesilir.",
        "pin": "Pimler ayrı nesne olarak eklenir (yuvalara tolerans payıyla oturur).",
        "plug": "Pim ikinci parçaya bağlı çıkıntı olur; çıkıntılı parça kesik yüzü yukarı bakacak şekilde yatırılır.",
        "snap": "Yarıklı, ok başlı pim takılınca kilitlenir. Reçine kırılgan: önce oturma testinde "
                "(calibration --connectors, 7. kupon) deneyin.",
        "magnet": "İki parçaya karşılıklı yuva açılır, mıknatıslar sonradan yapıştırılır. Kutup: tek noktalı parçadaki "
                  "mıknatısların hepsi aynı yüzle (ör. N) dışarı, iki noktalı parçadakiler ters (S) dışarı takılır.",
        "dovetail": "Kırlangıç ray kesitin uzun ekseni boyunca uzanır; raylı parça kesik yüzü yukarı yatırılır.",
    }

    def _magnet_preset_changed(self) -> None:
        dh = self.magnet_preset.currentData()        # "8x3" (Qt tuple veriyi korumuyor)
        if dh:
            d, h = (float(v) for v in dh.split("x"))
            self.magnet_d.setValue(d)
            self.magnet_h.setValue(h)

    def _update_pin_text(self) -> None:
        n = len(self._manual)
        self.pick_pins.setText(f"Tıkla: {n} pim (elle)" if n else "Tıkla ekle (şu an otomatik)")
        self.clear_pins.setEnabled(bool(n))

    def _pin_plane(self):
        from ..core.cut import plane
        objs = self.objects()
        if not objs:
            return None
        vp = self.win.viewport
        if vp is not None and objs[0].plate != getattr(vp, "active_plate", objs[0].plate):
            # tık etkin plakanın koordinatına çevrilir: başka plakadaki nesnede kayardı
            self.info.setText(f"{objs[0].name} başka plakada: önce onun plakasına geçin.")
            return None
        n, o = plane(self.settings())
        return o, n, objs[0].plate

    def _pin_pick_toggled(self, on: bool) -> None:
        vp = self.win.viewport
        if not vp:
            return
        if on:
            self.draw.setChecked(False)               # tek tıklama kipi
        pl = self._pin_plane() if on else None
        if pl is not None:
            vp.start_picking(self._picked_pin, plane=pl)      # tık kesme düzlemine düşer
        else:
            vp.stop_picking()
            if on:
                self.pick_pins.setChecked(False)

    def _picked_pin(self, point) -> None:
        if point is None:
            return
        self._manual.append(tuple(float(v) for v in point))
        self._update_pin_text()
        self._preview()

    def _update_path_text(self) -> None:
        n = len(self._path)
        self.draw.setText(f"Çiz: {n} nokta" if n else "Çiz (düzlemde tıkla)")
        self.undo_point.setEnabled(bool(n))
        self.clear_path.setEnabled(bool(n))

    def _draw_toggled(self, on: bool) -> None:
        vp = self.win.viewport
        if not vp:
            return
        if on:
            self.pick_pins.setChecked(False)
        pl = self._pin_plane() if on else None
        if pl is not None:
            vp.start_picking(self._picked_path, plane=pl)
        else:
            vp.stop_picking()
            if on:
                self.draw.setChecked(False)

    def _picked_path(self, point) -> None:
        if point is not None:
            self._edit_path(self._path + [tuple(float(v) for v in point)])

    def _edit_path(self, pts) -> None:
        self._path = list(pts)
        self._update_path_text()
        self._preview()

    def _clear_manual(self) -> None:
        self._manual = []
        self._update_pin_text()
        self._preview()

    def _shape_changed(self) -> None:
        # köşeli pimde Ø çevrel çaptır (Ø3 kare ≈ 2.1 mm kenar)
        poly = self.pin_shape.currentData() != "circle"
        self._conn_form.labelForField(self.pin_d).setText("Pim Ø (köşe)" if poly else "Pim Ø")

    PATH_INFO = ("Çiz açıkken kesme düzleminde tıklayarak noktaları koyun (düzlemi Eksen/Konum/Eğim belirler). "
                 "Çizgi modeli ikiye böler, kapalı şeklin içi ayrı parça olur. Pimler çizginin düz parçalarına, "
                 "kesik yüze dik konur (yumuşatılmış eğride parça ortasına); kırlangıç bu kipte yok.")

    def _mode(self) -> str:
        return self.cut_mode.currentData()

    def _connector_changed(self) -> None:
        conn = self.connector.checkedButton().property("conn")
        planar = self._mode() == "plane"
        self._path_box.setVisible(not planar)
        self.lay_flat.setVisible(planar)
        if planar:
            self.draw.setChecked(False)
        elif conn == "dovetail":
            conn = "none"                                 # çizgi kesimde kırlangıç yok (çekirdek not yazar)
        pin, rail, mag = conn in ("pin", "plug", "snap"), conn == "dovetail", conn == "magnet"
        shaped = conn in ("pin", "plug")                  # snap yalnız daire
        for w, vis in ((self.pin_d, pin), (self.pin_shape, shaped), (self.taper, shaped), (self.pin_depth, pin),
                       (self.dovetail_width, rail), (self.dovetail_depth, rail), (self.dovetail_angle, rail),
                       (self.tol, conn != "none"), (self.pick_pins, (pin or mag) and planar), (self.clear_pins, (pin or mag) and planar),
                       (self.magnet_preset, mag), (self.magnet_d, mag), (self.magnet_h, mag), (self.magnet_recess, mag), (self.plug_side, conn in ("plug", "snap", "dovetail"))):
            self._conn_form.setRowVisible(w, vis)
        self.info.setText(self.CONN_INFO[conn] if planar else self.PATH_INFO)
        self._conn_form.labelForField(self.pick_pins).setText("Mıknatıs yeri" if mag else "Pim yeri")
        if not (pin or mag) or not planar:                # elle yer yalnız düz kesimde
            self.pick_pins.setChecked(False)

    # ------------------------------------------------------------ durum
    def objects(self):
        return [o for o in self.win.selected_objects() if not o.locked][:1]

    def settings(self):
        from ..core.cut import CutSettings
        return CutSettings(axis=self.axis.checkedButton().property("axis"), offset=self.offset.value(),
                           tilt_x=self.tilt_x.value(), tilt_y=self.tilt_y.value(),
                           connector=self.connector.checkedButton().property("conn"), pin_d=self.pin_d.value(),
                           pin_depth=self.pin_depth.value(), tolerance=self.tol.value(),
                           lay_flat=self.lay_flat.isChecked(), pin_shape=self.pin_shape.currentData(),
                           taper=self.taper.value(), cut_gap=self.cut_gap.value(),
                           dovetail_width=self.dovetail_width.value(), dovetail_depth=self.dovetail_depth.value(),
                           dovetail_angle=self.dovetail_angle.value(), plug_side=self.plug_side.currentData(),
                           manual_pins=(list(self._manual) or None) if self._mode() == "plane" else None,
                           magnet_d=self.magnet_d.value(), magnet_h=self.magnet_h.value(),
                           magnet_recess=self.magnet_recess.value(),
                           path=list(self._path) if self._mode() != "plane" and self._path else None,
                           path_closed=self._mode() == "closed", path_smooth=self.smooth.isChecked())

    def _range(self):
        objs = self.objects()
        if not objs:
            return None
        k = "xyz".index(self.axis.checkedButton().property("axis"))
        lo, hi = objs[0].world_bounds()
        return float(lo[k]), float(hi[k])

    def _slider_moved(self, v: int) -> None:
        r = self._range()
        if r is None or self._sync_lock:
            return
        self.offset.setValue(r[0] + (r[1] - r[0]) * v / 1000)

    def _axis_changed(self) -> None:
        self._slider_moved(self.pos.value())
        self._preview()

    def sync(self) -> None:
        objs = self.objects()
        self.setEnabled(bool(objs))
        self.target.setText(objs[0].name if objs else "Kesilecek nesne yok (kilitliler hariç)")
        tid = objs[0].id if objs else None
        if tid != getattr(self, "_target_id", tid):      # elle pim yerleri / çizgi önceki nesneye aitti
            self.pick_pins.setChecked(False)
            self.draw.setChecked(False)
            self._manual, self._path = [], []
            self._update_pin_text()
            self._update_path_text()
        self._target_id = tid
        if objs:
            self._slider_moved(self.pos.value())
        self._preview()

    def _preview(self) -> None:
        vp = self.win.viewport
        objs = self.objects()
        if not vp:
            return
        if not objs or self.isHidden():
            vp.clear_plane()
            return
        from ..core.cut import plane
        n, o = plane(self.settings())
        lo, hi = objs[0].world_bounds()
        c = (lo + hi) / 2
        c = c - np.dot(c - o, n) * n                     # nesne merkezinin düzleme izdüşümü
        vp.show_plane(c, n, float(np.linalg.norm(hi - lo)) * 1.2, objs[0].plate)
        self._conn_timer.start()
        if self.pick_pins.isChecked():           # düzlem değişti: tıklama yeni düzleme düşsün
            self._pin_pick_toggled(True)
        if self.draw.isChecked():
            self._draw_toggled(True)
        if hasattr(vp, "show_path") and (self._mode() != "plane" or getattr(self, "_path_shown", False)):
            self._path_shown = self._mode() != "plane"     # düz kipte her adımda saydamlığı sıfırlamasın (titreme)
            pts = self._path if self._mode() != "plane" else []
            if self.smooth.isChecked() and len(pts) >= 3:      # önizleme kesimle aynı eğriyi göstersin
                from ..core.cut import chaikin
                pts = chaikin(np.asarray(pts, float), self._mode() == "closed")
            vp.show_path(pts, self._mode() == "closed", objs[0].plate, objs[0].id)

    def _preview_connectors(self) -> None:
        vp, objs = self.win.viewport, self.objects()
        if not vp or not objs or self.isHidden():
            return
        if self._mode() != "plane":                 # çizgi kipinde saydamlığı show_path yönetir
            return
        from ..core.cut import connector_preview
        vp.show_connectors(connector_preview(objs[0].world_mesh(), self.settings()), objs[0].plate, objs[0].id)

    def hideEvent(self, e) -> None:
        self.pick_pins.setChecked(False)
        self.draw.setChecked(False)
        if self.win.viewport:
            self.win.viewport.clear_plane()
        super().hideEvent(e)

    # ------------------------------------------------------------ kes
    def run(self) -> list:
        """Seçili nesneyi keser: parçalar + pimler yeni nesne, eskisi silinir (tek geri-al adımı)."""
        from ..core import arrange as A
        from ..core.commands import AddObjects
        from ..core.cut import cut
        from ..core.scene import SceneObject
        objs = self.objects()
        if not objs:
            return []
        o = objs[0]
        try:
            res = cut(o.world_mesh(), self.settings())
        except ValueError as e:
            self.info.setText(str(e))
            self.win.hint.setText(f"Kesilemedi: {e}")
            return []
        names = [f"{o.name} · parça 1", f"{o.name} · parça 2"] + [f"{o.name} · pim {i + 1}" for i in range(len(res.pins))]
        new = [SceneObject(nm, m, plate=o.plate) for nm, m in zip(names, [*res.parts, *res.pins])]
        if o.no_support is not None:                # parçalar dünya koordinatında: desteksiz bölge ikisine de geçer
            from ..core.supports.regions import to_world
            for x in new[:len(res.parts)]:
                x.no_support = to_world(o.no_support, o.matrix)
        w = self.win
        others = [x for x in w.scene.objects if x is not o]
        pl, count = A.place_new(new, others, w.scene.plate_count, w.current_plate, w.printer.build_volume)
        for p in pl:
            p.obj.matrix, p.obj.plate = p.matrix, p.plate
        w.history.push(Batch([RemoveObjects(w.scene, [o]), AddObjects(w.scene, new)], "kes"))
        if count > w.scene.plate_count:
            w.scene.plate_count = count
            w._ensure_plate_tabs()
            w._history_changed()
        msg = f"{o.name} 2 parçaya kesildi" + (f" · {len(res.pins)} pim (Ø{self.pin_d.value():g} mm)" if res.pins else "")
        if self.settings().connector == "magnet" and res.pin_points:
            k = len(res.pin_points)
            msg += f" · {k} mıknatıs yuvası çifti ({2 * k} mıknatıs takılacak)"
        if res.note:
            msg += f" · {res.note}"
        self.info.setText(msg)
        w.hint.setText(msg)
        self.pick_pins.setChecked(False)
        self.draw.setChecked(False)
        self._manual, self._path = [], []         # elle yerler / çizgi kesilen nesneye aitti
        self._update_pin_text()
        self._update_path_text()
        self.sync()
        return new
