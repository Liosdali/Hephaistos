"""Plaka Tanımları penceresi (Tango 'Plate Definitions' düzeni): yazıcı + reçine seçimi ve parametreleri.

Sol: yazıcı ve reçine listesi. Sağ: yazıcı bilgisi (salt okunur) + reçine parametreleri (düzenlenebilir).
Alt: "Profil olarak kaydet" (kullanıcı klasörüne) · İptal · Uygula (vurgu rengi).
"""
from __future__ import annotations

import copy
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from ..core import profiles
from . import theme

# (anahtar yolu, etiket, birim, min, max, ondalık; ondalık None = tamsayı)
AA_LEVELS = [(1, "Kapalı"), (2, "2× (4 alt örnek)"), (4, "4× (16 alt örnek)")]

RESIN_FIELDS = [
    (("layer_thickness_mm",), "Katman kalınlığı", "mm", 0.01, 0.3, 3),
    (("bottom_layers",), "Alt katman sayısı", "", 0, 20, None),
    (("transition_layers",), "Geçiş katmanı", "", 0, 30, None),
    (("exposure_s",), "Pozlama", "s", 0.1, 60, 2),
    (("bottom_exposure_s",), "Alt pozlama", "s", 1, 200, 1),
    (("normal", "after_retract_s"), "Geri çekme sonrası bekleme", "s", 0, 30, 1),
    (("normal", "lift", 0, 1), "Kaldırma hızı (1. aşama)", "mm/dk", 10, 600, 0),
    (("normal", "lift", 1, 1), "Kaldırma hızı (2. aşama)", "mm/dk", 10, 600, 0),
    (("normal", "retract", 0, 1), "Geri çekme hızı (1. aşama)", "mm/dk", 10, 600, 0),
    (("density_g_ml",), "Yoğunluk", "g/ml", 0.8, 2.0, 2),
    (("price_per_kg",), "Fiyat", "/kg", 0, 1000, 2),
    (("xy_compensation", "outer_mm"), "XY telafisi (dış)", "mm", -0.3, 0.3, 3),
    (("xy_compensation", "hole_mm"), "XY telafisi (delik)", "mm", -0.3, 0.3, 3),
    (("shrinkage_pct", "x"), "Büzülme X", "%", 0, 10, 2),
    (("shrinkage_pct", "y"), "Büzülme Y", "%", 0, 10, 2),
    (("shrinkage_pct", "z"), "Büzülme Z", "%", 0, 10, 2),
    (("z_bleed", "depth_mm"), "Z sızma telafisi", "mm", 0, 0.5, 3),
    (("pixel_dimming", "pct"), "Piksel karartma", "%", 0, 60, 0),
    (("pixel_dimming", "wall_mm"), "Karartma duvarı", "mm", 0.2, 5, 2),
]
# profilde yoksa varsayılanla gösterilip kaydedilen alanlar (diğerleri profilde yoksa atlanır)
OPTIONAL_DEFAULTS = {("xy_compensation", "outer_mm"): 0.0, ("xy_compensation", "hole_mm"): 0.0,
                     ("shrinkage_pct", "x"): 0.0, ("shrinkage_pct", "y"): 0.0, ("shrinkage_pct", "z"): 0.0,
                     ("z_bleed", "depth_mm"): 0.0,
                     ("pixel_dimming", "pct"): 0.0, ("pixel_dimming", "wall_mm"): 1.0}


def _get(d, path):
    for k in path:
        d = d[k]
    return d


def _set(d, path, v):
    for k in path[:-1]:
        d = d[k]
    d[path[-1]] = v


def _section(text: str) -> QLabel:
    lab = QLabel(text.upper())
    lab.setStyleSheet(f"color:{theme.MUTED}; font-family:'{theme.FONT_HEAD}'; font-weight:600; "
                      "letter-spacing:1px; font-size:10px; padding-top:6px;")
    return lab


def resin_summary(data: dict) -> str:
    """Reçine bilgi satırı: marka · önerilen aralık · kaynak bağlantısı (varsa)."""
    from html import escape
    bits = []
    if data.get("brand"):
        bits.append(f"<b>{escape(data['brand'])}</b>")
    rng = data.get("exposure_range_s")
    if rng:
        b = data.get("bottom_exposure_range_s")
        bits.append(f"önerilen pozlama {rng[0]:g}–{rng[1]:g} s" + (f" · alt {b[0]:g}–{b[1]:g} s" if b else ""))
    if data.get("source"):
        src = escape(data["source"])
        url = data.get("source_url", "")
        bits.append(f"<a style='color:{theme.ACCENT}' href='{escape(url, quote=True)}'>{src}</a>"
                    if url.startswith("https://") else src)
    return " · ".join(bits)


def confirm_per_layer_risk(parent, title: str) -> bool:
    """Katman başına ayara dayanan özelliği açmadan önce uyarı + onay (Evet/Hayır, varsayılan Hayır)."""
    from ..core.slicing.export_goo import PER_LAYER_RISK
    r = QMessageBox.warning(parent, title, PER_LAYER_RISK + "\n\nYine de devam edilsin mi?",
                            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
    return r == QMessageBox.Yes


class MeasureDialog(QDialog):
    """Ölçü testinin kumpas ölçümleri (mm); boş (0) bırakılan ölçü ilgili ayarı değiştirmez."""

    def __init__(self, parent=None):
        from ..core.calibration import DIM_GUIDE, MEASURE_FIELDS
        super().__init__(parent)
        self.setWindowTitle("Ölçümleri gir")
        guide = QLabel(DIM_GUIDE)
        guide.setWordWrap(True)
        guide.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        form = QFormLayout()
        self.inputs: dict[str, QDoubleSpinBox] = {}
        for key, label in MEASURE_FIELDS:
            w = QDoubleSpinBox()
            w.setRange(0, 100)
            w.setDecimals(3)
            w.setSuffix(" mm")
            w.setSpecialValueText("—")
            self.inputs[key] = w
            form.addRow(label, w)
        ok, cancel = QPushButton("Hesapla", objectName="accent"), QPushButton("İptal")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay = QVBoxLayout(self)
        lay.addWidget(guide)
        lay.addLayout(form)
        lay.addLayout(row)

    def values(self) -> dict:
        return {k: w.value() for k, w in self.inputs.items() if w.value() > 0}


class LadderDialog(QDialog):
    """Pozlama merdiveninin değerleri: en düşük, en yüksek, bant sayısı. Reçinenin önerilen aralığıyla açılır."""

    def __init__(self, parent, resin):
        from ..core.calibration import default_ladder_exposures
        super().__init__(parent)
        self.setWindowTitle("Pozlama merdiveni")
        self.setStyleSheet(theme.QSS + f"QDialog {{ background:{theme.CHROME}; }}")
        start = default_ladder_exposures(resin)
        info = QLabel(f"{resin['name']} · profildeki pozlama {resin['exposure_s']:g} s")
        info.setStyleSheet(f"color:{theme.MUTED};")
        self.lo, self.hi = QDoubleSpinBox(), QDoubleSpinBox()
        for w, v in ((self.lo, start[-1]), (self.hi, start[0])):
            w.setRange(0.3, 60)
            w.setSingleStep(0.05)
            w.setSuffix(" s")
            w.setValue(v)
        self.steps = QSpinBox()
        self.steps.setRange(2, 8)
        self.steps.setValue(len(start))
        form = QFormLayout()
        form.addRow("En düşük pozlama", self.lo)
        form.addRow("En yüksek pozlama", self.hi)
        form.addRow("Bant sayısı", self.steps)
        self.table = QLabel()
        self.table.setMinimumWidth(300)
        self.table.setWordWrap(True)
        self.ok, cancel = QPushButton("Kaydet…", objectName="accent"), QPushButton("İptal")
        self.ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(self.ok)
        lay = QVBoxLayout(self)
        lay.addWidget(info)
        lay.addLayout(form)
        lay.addWidget(self.table)
        lay.addLayout(row)
        for w in (self.lo, self.hi, self.steps):
            w.valueChanged.connect(self._refresh)
        self._refresh()

    def exposures(self) -> list[float]:
        """Alttan üste bant pozlamaları (büyükten küçüğe)."""
        from ..core.calibration import ladder_exposures
        return ladder_exposures(self.lo.value(), self.hi.value(), self.steps.value())

    def _refresh(self) -> None:
        ex, n = self.exposures(), self.steps.value()
        error = ("En yüksek pozlama en düşükten büyük olmalı" if self.hi.value() <= self.lo.value() else
                 f"Aralık {n} bant için dar: değerler 0,05 s'ye yuvarlanınca aynı çıkıyor" if len(ex) < n else "")
        self.ok.setEnabled(not error)
        self.table.setText(f"<span style='color:{theme.ACCENT}'>{error}</span>" if error else "<br>".join(
            f"bant {i}: <b>{e:g} s</b>" + (" (en alt)" if i == 1 else " (en üst)" if i == n else "")
            for i, e in reversed(list(enumerate(ex, 1)))))


class PlateSettingsDialog(QDialog):
    _filling = False
    def __init__(self, parent: QWidget | None, printer: profiles.Printer, resin: profiles.Resin):
        super().__init__(parent)
        self.setWindowTitle("Plaka Tanımları")
        self.setMinimumSize(720, 520)
        self.setStyleSheet(theme.QSS + f"QDialog {{ background:{theme.CHROME}; }}"
                           f"QListWidget {{ background:{theme.BG}; border:1px solid {theme.BORDER}; }}")
        self.printer_list = QListWidget()
        self.resin_list = QListWidget()
        for p in profiles.printers():
            it = QListWidgetItem(p["name"] + ("" if p.data.get("verified") else "  ·  doğrulanmadı"))
            it.setData(Qt.UserRole, p["id"])
            self.printer_list.addItem(it)
        for r in profiles.resins():
            tag = "  ·  kullanıcı" if r.data.get("user") else ("" if r.data.get("verified") else "  ·  başlangıç")
            it = QListWidgetItem(r["name"] + tag)
            it.setData(Qt.UserRole, r["id"])
            self.resin_list.addItem(it)

        left = QVBoxLayout()
        left.addWidget(_section("Yazıcı"))
        left.addWidget(self.printer_list, 2)
        left.addWidget(_section("Reçine"))
        left.addWidget(self.resin_list, 3)

        self.printer_info = QLabel()
        self.printer_info.setTextFormat(Qt.RichText)
        self.printer_info.setWordWrap(True)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        self.fields: dict[tuple, QDoubleSpinBox | QSpinBox] = {}
        for path, label, unit, lo, hi, dec in RESIN_FIELDS:
            w = QSpinBox() if dec is None else QDoubleSpinBox()
            w.setRange(lo, hi)
            if dec is not None:
                w.setDecimals(dec)
            if unit:
                w.setSuffix(f" {unit}")
            w.setMinimumWidth(130)
            self.fields[path] = w
            form.addRow(label, w)
        self.aa = QComboBox()
        for lvl, text in AA_LEVELS:
            self.aa.addItem(text, lvl)
        self.adaptive = QCheckBox("Uyarlamalı kaldırma (deneysel)")
        self.adaptive.setToolTip("Geniş kesitli katmanlarda kaldırma hızını düşürür; .goo'da katman başına ayar "
                                 "açar. Saturn 3 Ultra'da riskli — açarken uyarı gösterilir.")
        self.adaptive.toggled.connect(self._adaptive_toggled)
        self.aa.setToolTip("Kenar yumuşatma: katman kenarları gri tonlu pozlanır (alt örnekleme). Basamaklanmayı "
                           "azaltır; dilimleme ve dosya boyutu artar.")
        form.addRow("Kenar yumuşatma", self.aa)
        form.addRow("", self.adaptive)
        right = QVBoxLayout()
        right.addWidget(_section("Yazıcı bilgisi"))
        right.addWidget(self.printer_info)
        right.addWidget(_section("Reçine parametreleri"))
        self.resin_info = QLabel()
        self.resin_info.setTextFormat(Qt.RichText)
        self.resin_info.setWordWrap(True)
        self.resin_info.setOpenExternalLinks(True)
        self.resin_info.setStyleSheet(f"color:{theme.MUTED};")
        right.addWidget(self.resin_info)
        right.addLayout(form)
        right.addStretch(1)

        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        sep.setStyleSheet(f"color:{theme.BORDER};")
        body = QHBoxLayout()
        body.addLayout(left, 2)
        body.addWidget(sep)
        body.addLayout(right, 3)

        self.save_name = QLineEdit(placeholderText="Profil adı (ör. Elegoo ABS gri)")
        self.save_btn = QPushButton("Profil olarak kaydet")
        self.save_btn.clicked.connect(self.save_profile)
        cancel = QPushButton("İptal")
        cancel.clicked.connect(self.reject)
        self.apply_btn = QPushButton("Uygula", objectName="accent")
        self.apply_btn.setMinimumWidth(110)
        self.apply_btn.clicked.connect(self.accept)
        self._extra: dict = {}
        self.calibration_requested = False
        self.cal_btn = QPushButton("Kalibrasyon parçası ekle")
        self.cal_btn.setToolTip("Seçili reçine/yazıcı ile pozlama testi için pim, delik, duvar ve çıkıntı içeren "
                                "parçayı plakaya ekler ve bu ayarları uygular")
        self.cal_btn.clicked.connect(self._calibration)
        self.ladder_requested = False
        self.ladder_btn = QPushButton("Pozlama merdiveni…")
        self.ladder_btn.setToolTip("Seçili reçine/yazıcı için tek baskıda doğru pozlamayı bulma: her 3 mm bant farklı "
                                   "pozlamayla (alttan üste azalan) basılan test kulesi .goo olarak kaydedilir")
        self.ladder_btn.clicked.connect(self._ladder)
        tests = QHBoxLayout()                    # test baskıları ayrı satır: profil adı alanı sıkışıyordu
        tests.addWidget(self.cal_btn)
        tests.addWidget(self.ladder_btn)
        self.dim_btn = QPushButton("Ölçü testi…")
        self.dim_btn.setToolTip("XY/Z büzülme, delik ve dış telafisi, Z sızma ve fil ayağını ölçmek için iki blok + "
                                "köprü testi (.goo, telafiler kapalı) ve ölçüm kılavuzu kaydeder")
        self.dim_btn.clicked.connect(self._dimension_test)
        self.measure_btn = QPushButton("Ölçümleri gir…")
        self.measure_btn.setToolTip("Ölçü testinin kumpas ölçümlerinden telafileri hesaplayıp alanlara yazar")
        self.measure_btn.clicked.connect(self._enter_measurements)
        self.conn_btn = QPushButton("Bağlantı testi…")
        self.conn_btn.setToolTip("Kes bağlantılarının (pim, geçme, kırlangıç, snap) oturma toleransını bulmak için "
                                 "7 kuponluk test (.goo) ve kılavuz kaydeder")
        self.conn_btn.clicked.connect(self._connector_test)
        tests.addWidget(self.dim_btn)
        tests.addWidget(self.measure_btn)
        tests.addWidget(self.conn_btn)
        self.sock_btn = QPushButton("Yuva testi…")
        self.sock_btn.setToolTip("Yuva ağzı plakaya bakarak ve yukarı bakarak basılan mıknatıs/pim yuvaları: ilk katman "
                                 "taşması ya da vantuz etkisi yuvayı daraltıyor mu (.goo + kılavuz)")
        self.sock_btn.clicked.connect(self._socket_test)
        tests.addWidget(self.sock_btn)
        tests.addStretch(1)
        bottom = QHBoxLayout()
        bottom.addWidget(self.save_name, 1)
        bottom.addWidget(self.save_btn)
        bottom.addStretch(1)
        bottom.addWidget(cancel)
        bottom.addWidget(self.apply_btn)

        root = QVBoxLayout(self)
        root.addLayout(body, 1)
        root.addLayout(tests)
        root.addLayout(bottom)

        self.printer_list.currentItemChanged.connect(lambda *_: self._show_printer())
        self.resin_list.currentItemChanged.connect(lambda *_: self._show_resin())
        self._select(self.printer_list, printer["id"])
        self._select(self.resin_list, resin.get("id", "normal"))
        self._fill(resin.data)  # mevcut (projede değiştirilmiş olabilir) değerleri göster

    def _calibration(self) -> None:
        self.calibration_requested = True
        self.accept()

    def _adaptive_toggled(self, on: bool) -> None:
        if on and not self._filling and not confirm_per_layer_risk(self, "Uyarlamalı kaldırma"):
            self.adaptive.blockSignals(True)
            self.adaptive.setChecked(False)
            self.adaptive.blockSignals(False)

    def _dimension_test(self) -> None:
        win = self.parent()
        if hasattr(win, "export_dimension_dialog"):
            win.export_dimension_dialog(*self.result_profiles())

    def _socket_test(self) -> None:
        win = self.parent()
        if hasattr(win, "export_socket_dialog"):
            win.export_socket_dialog(*self.result_profiles())

    def _connector_test(self) -> None:
        win = self.parent()
        if hasattr(win, "export_connector_dialog"):
            win.export_connector_dialog(*self.result_profiles())

    def _enter_measurements(self) -> None:
        dlg = MeasureDialog(self)
        if dlg.exec() == QDialog.Accepted:
            self.apply_measurements(dlg.values())

    def apply_measurements(self, m: dict) -> list[str]:
        """Ölçümlerden telafileri hesaplar, alanlara yazar (fil ayağı profile eklenir). Döner: notlar."""
        from ..core.calibration import compute_compensation
        printer = profiles.printer(self._pid())
        comp, notes = compute_compensation(m, printer, int(self.fields[("bottom_layers",)].value()))
        for (k1, k2), w in ((p, w) for p, w in self.fields.items() if len(p) == 2):
            if k1 in comp and k2 in comp[k1] and k1 != "elephant_foot":
                w.setValue(comp[k1][k2])
        if "elephant_foot" in comp:
            self._extra["elephant_foot"] = comp["elephant_foot"]
        if notes and self.isVisible():
            QMessageBox.information(self, "Hesaplanan telafiler", "\n".join(notes)
                                    + "\n\nUygula ile profile yazılır; doğrulama için testi telafili tekrar basın.")
        return notes

    def _ladder(self) -> None:
        """Pencere kapanmaz: merdiven o an seçili yazıcı + reçine (kaydedilmemiş düzenlemeler dahil) ile yazılır."""
        self.ladder_requested = True
        win = self.parent()
        if hasattr(win, "export_ladder_dialog"):
            win.export_ladder_dialog(*self.result_profiles())

    @staticmethod
    def _select(lst: QListWidget, pid: str) -> None:
        for i in range(lst.count()):
            if lst.item(i).data(Qt.UserRole) == pid:
                lst.setCurrentRow(i)
                return
        lst.setCurrentRow(0)

    def _pid(self) -> str:
        return self.printer_list.currentItem().data(Qt.UserRole)

    def _rid(self) -> str:
        return self.resin_list.currentItem().data(Qt.UserRole)

    def _show_printer(self) -> None:
        p = profiles.printer(self._pid())
        (rx, ry), (px, py) = p.resolution, p["pixel_size_um"]
        x, y, z = p.build_volume
        warn = "" if p.data.get("verified") else (
            f"<br><span style='color:{theme.ACCENT}'>Bu yazıcı gerçek baskıyla doğrulanmadı.</span>")
        fmt = profiles.output_format(p)
        fmt_txt = "ELEGOO .goo (doğrudan)" if fmt == "goo" else f".{fmt} — önce .goo, UVtools ile dönüştürülür"
        self.printer_info.setText(f"<b>{p['name']}</b><br>Ekran {rx} × {ry} px · piksel {px:g} × {py:g} µm"
                                  f"<br>Baskı hacmi {x:g} × {y:g} × {z:g} mm<br>Dosya: {fmt_txt}{warn}")
        if self.resin_list.currentItem():
            self._show_resin()  # yazıcıya özel reçine geçersiz kılmaları

    def _show_resin(self) -> None:
        data = profiles.resin(self._rid(), printer=self._pid()).data
        self._extra = {}                       # başka reçine: bekleyen ölçüm telafisi ona yazılmasın
        self.resin_info.setText(resin_summary(data))
        self._fill(data)

    def _fill(self, data: dict) -> None:
        for path, w in self.fields.items():
            try:
                v = _get(data, path)
            except (KeyError, IndexError, TypeError):
                if path not in OPTIONAL_DEFAULTS:
                    continue
                v = OPTIONAL_DEFAULTS[path]
            w.setValue(int(v) if isinstance(w, QSpinBox) else float(v))
        lvl = int(data.get("anti_aliasing_level", 1) or 1) if data.get("anti_aliasing") else 1
        self.aa.setCurrentIndex(max(0, self.aa.findData(lvl)))
        self._filling = True                       # profilden yüklerken uyarı sorulmaz
        self.adaptive.setChecked(bool((data.get("adaptive_lift") or {}).get("enabled")))
        self._filling = False

    def result_profiles(self) -> tuple[profiles.Printer, profiles.Resin]:
        p = profiles.printer(self._pid())
        data = copy.deepcopy(profiles.resin(self._rid(), printer=self._pid()).data)
        for path, w in self.fields.items():
            try:
                _get(data, path)
            except (KeyError, IndexError, TypeError):
                if path not in OPTIONAL_DEFAULTS:
                    continue
                data.setdefault(path[0], {})
            _set(data, path, w.value())
        lvl = int(self.aa.currentData())
        data["anti_aliasing"], data["anti_aliasing_level"] = lvl > 1, lvl
        data.update(self._extra)                       # ölçümden gelen (alanı olmayan) telafiler: fil ayağı
        if self.adaptive.isChecked() or data.get("adaptive_lift"):
            data["adaptive_lift"] = dict(data.get("adaptive_lift") or {}, enabled=self.adaptive.isChecked())
        return p, profiles.Resin(data)

    def save_profile(self) -> bool:
        name = self.save_name.text().strip()
        if not name:
            self.save_name.setFocus()
            return False
        _, r = self.result_profiles()
        rid = re.sub(r"[^a-z0-9_-]+", "_", name.lower()).strip("_")[:40] or "profil"
        data = dict(r.data, id=rid, name=name, verified=False)
        data.pop("user", None)
        try:
            profiles.save_user(data, "resins")
        except ValueError as e:
            QMessageBox.warning(self, "Kaydedilemedi", str(e))
            return False
        for i in range(self.resin_list.count()):
            if self.resin_list.item(i).data(Qt.UserRole) == rid:
                self.resin_list.takeItem(i)
                break
        it = QListWidgetItem(name + "  ·  kullanıcı")
        it.setData(Qt.UserRole, rid)
        self.resin_list.addItem(it)
        self.resin_list.setCurrentItem(it)
        return True
