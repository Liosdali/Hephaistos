"""DİLİMLEME sekmesi (Tango 'Slicing' düzeni): katman önizlemesi + katman kaydırıcısı + özet + dışa aktar.

Sol: seçili katmanın LCD görüntüsü (önizleme çözünürlüğünde, plaka çerçevesiyle).
Sağ: dikey katman kaydırıcısı ve yan panel — katman no / z / kesit alanı, toplam süre, hacim, ağırlık,
maliyet, ayrılma (peel) uyarıları ve vurgu renkli "Dışa aktar" (.goo / .zip).
Önizleme hızlı olsun diye yazıcı çözünürlüğü k kat küçültülerek rasterleştirilir (k ≥ 1, genişlik ≤ 1600).
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider, QVBoxLayout, QWidget,
)

from ..core.slicing.export_goo import (
    analyze_layers, estimate_print, export_goo, format_duration, layer_exposures, resin_cost,
)
from ..core.slicing.slicer import rasterize, slice_mesh
from . import theme

if TYPE_CHECKING:
    from .main_window import MainWindow

PREVIEW_MAX_W = 1600
ISLAND_MIN_MM2 = 0.5


def island_components(bm: np.ndarray, prev: np.ndarray, min_px: int = 2) -> list[np.ndarray]:
    """Bu katmanda başlayan, alttaki katmanla hiç örtüşmeyen bölgeler (desteksiz ada) — maske listesi.

    Önceki katman 1 piksel genişletilir (önizleme ölçeğinde yuvarlama payı); `min_px`'ten küçük kırıntılar atlanır.
    """
    import cv2
    below = cv2.dilate((prev > 0).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    cur = bm > 0
    if not np.any(cur & ~below):  # hızlı yol: alttakinin dışına taşan piksel yoksa ada olamaz
        return []
    n, labels, stats, _ = cv2.connectedComponentsWithStats(cur.astype(np.uint8), connectivity=8)
    if n <= 1:
        return []
    touched = np.unique(labels[below & (labels > 0)])
    out = []
    for lab in range(1, n):
        if stats[lab, cv2.CC_STAT_AREA] >= min_px and lab not in touched:
            out.append(labels == lab)
    return out


class SliceView(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self.sr = None
        self.mesh = None
        self.areas = np.zeros(0)
        self.report: dict = {}
        self.island_layers: dict[int, int] = {}
        self.setObjectName("sliceView")  # yalnız kendi arka planı; alt öğelerin stilini ezme
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(f"QWidget#sliceView {{ background:{theme.BG}; }}")
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 12, 12, 12)
        self.image = QLabel(alignment=Qt.AlignCenter)
        self.image.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.image.setMinimumSize(200, 120)
        h.addWidget(self.image, 1)
        self.slider = QSlider(Qt.Vertical)
        self.slider.valueChanged.connect(self.show_layer)
        h.addWidget(self.slider)
        side = QFrame(objectName="floatPanel")
        side.setFixedWidth(290)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(12, 10, 12, 12)
        title = QLabel("DİLİMLEME")
        title.setStyleSheet(f"font-family:'{theme.FONT_HEAD}'; font-weight:600; letter-spacing:1px;")
        self.layer_info = QLabel()
        self.layer_info.setTextFormat(Qt.RichText)
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.RichText)
        self.warnings = QLabel()
        self.warnings.setWordWrap(True)
        self.warnings.setTextFormat(Qt.RichText)
        self.reslice_btn = QPushButton("Yeniden dilimle")
        self.reslice_btn.clicked.connect(self.load)
        self.export_btn = QPushButton("Dışa aktar…", objectName="accent")
        self.export_btn.clicked.connect(self.export_dialog)
        for w in (title, self.layer_info, self.summary, self.warnings):
            sv.addWidget(w)
        sv.addStretch(1)
        sv.addWidget(self.reslice_btn)
        sv.addWidget(self.export_btn)
        h.addWidget(side)

    # ------------------------------------------------------------ veri
    def preview_scale(self) -> int:
        return max(1, math.ceil(self.win.printer.resolution[0] / PREVIEW_MAX_W))

    def load(self) -> bool:
        """Geçerli plakayı dilimler; nesne yoksa boş durum gösterir."""
        win = self.win
        self.mesh = win.scene.plate_mesh(win.current_plate)
        if self.mesh is None:
            self.sr = None
            self.image.setPixmap(QPixmap())
            self.image.setText("Plakada nesne yok — HAZIRLIK sekmesinde model ekleyin")
            self.image.setStyleSheet(f"color:{theme.MUTED};")
            for w in (self.layer_info, self.summary, self.warnings):
                w.setText("")
            self.export_btn.setEnabled(False)
            self.slider.setRange(0, 0)
            return False
        self.image.setStyleSheet("")
        lh = win.resin["layer_thickness_mm"]
        self.sr = slice_mesh(self.mesh, lh)
        k = self.preview_scale()
        rx, ry = win.printer.resolution
        self._pres = (rx // k, ry // k)
        px = win.printer.pixel_mm
        self._ppx = (px[0] * k, px[1] * k)
        prev = np.zeros((self._pres[1], self._pres[0]), np.uint8)
        # 0.5 mm² altı adalar sayılmaz (kullanıcının başarılı Tango baskılarında ≤0.46 mm² adalar vardı)
        self._min_px = max(2, int(np.ceil(ISLAND_MIN_MM2 / (self._ppx[0] * self._ppx[1]))))
        counts, self.island_layers, self._island_masks = [], {}, {}
        for i in range(self.sr.n_layers):
            bm = rasterize(self.sr.layer_segments(i), self._pres, self._ppx)
            counts.append(int(np.count_nonzero(bm)))
            if i:
                if island_components(bm, prev, self._min_px):
                    masks = self._confirm_islands(i)  # önizleme adayı → tam çözünürlükte doğrula
                    if masks:
                        self.island_layers[i] = len(masks)
                        self._island_masks[i] = masks
            prev = bm
        self.areas = np.array(counts) * self._ppx[0] * self._ppx[1]
        self.report = analyze_layers(self.areas, lh)
        n = self.sr.n_layers
        self.slider.blockSignals(True)
        self.slider.setRange(0, max(0, n - 1))
        self.slider.setValue(max(0, n - 1))
        self.slider.blockSignals(False)
        self._summary()
        self.export_btn.setEnabled(True)
        self.show_layer(self.slider.value())
        return True

    def _confirm_islands(self, i: int) -> list[np.ndarray]:
        """Önizlemede ada görünen katmanı yazıcı çözünürlüğünde yeniden dener (ince detaylar düşük
        çözünürlükte kopuk görünüp sahte ada üretir). Doğrulanan adaları önizleme maskesine küçültür."""
        import cv2
        res, px = self.win.printer.resolution, self.win.printer.pixel_mm
        cur = rasterize(self.sr.layer_segments(i), res, px)
        prev = rasterize(self.sr.layer_segments(i - 1), res, px)
        min_px = max(2, int(np.ceil(ISLAND_MIN_MM2 / (px[0] * px[1]))))
        out = []
        for m in island_components(cur, prev, min_px):
            small = cv2.resize(m.astype(np.uint8) * 255, self._pres, interpolation=cv2.INTER_AREA) > 0
            out.append(small)
        return out

    def _summary(self) -> None:
        win, n = self.win, self.sr.n_layers
        lh = win.resin["layer_thickness_mm"]
        vol = float(self.areas.sum() * lh)
        dur = format_duration(estimate_print(n, win.resin, win.printer))
        unit = win.resin.get("price_unit", "$")
        rows = [("Yazıcı", win.printer["name"].replace("ELEGOO ", "")), ("Reçine", win.resin["name"]),
                ("Katman", f"{n} × {lh * 1000:.0f} µm"), ("Yükseklik", f"{n * lh:.2f} mm"),
                ("Baskı süresi", dur), ("Hacim", f"{vol / 1000:.2f} ml"),
                ("Ağırlık", f"{vol / 1000 * win.resin['density_g_ml']:.2f} g"),
                ("Maliyet", f"~{resin_cost(vol, win.resin):.2f} {unit}")]
        self.summary.setText(self._table(rows))
        jumps = self.report.get("jumps", [])
        warn = [f"En büyük kesit {self.report['max_area_mm2']:.0f} mm² (z {self.report['max_z']:.2f} mm)"]
        if self.island_layers:
            first = sorted(self.island_layers)[:3]
            warn.append(f"<span style='color:{theme.ACCENT}'>Desteksiz ada: {sum(self.island_layers.values())} "
                        f"bölge, {len(self.island_layers)} katmanda (ilk: "
                        + ", ".join(str(i + 1) for i in first) + ")</span>")
        else:
            warn.append("Desteksiz ada yok")
        warn += [f"<span style='color:{theme.ACCENT}'>Ani alan artışı: katman {j[0]} (z {j[1]:.2f}) "
                 f"{j[3]:.0f}→{j[2]:.0f} mm²</span>" for j in jumps[:4]]
        if len(jumps) > 4:
            warn.append(f"… ve {len(jumps) - 4} uyarı daha")
        self.warnings.setText("<br>".join(warn))

    @staticmethod
    def _table(rows) -> str:
        return "<table width='100%' cellspacing=0 cellpadding=1>" + "".join(
            f"<tr><td style='color:{theme.MUTED}'>{a}</td><td align=right>{b}</td></tr>" for a, b in rows) + "</table>"

    def layer_image(self, i: int) -> np.ndarray:
        bm = rasterize(self.sr.layer_segments(i), self._pres, self._ppx)
        img = np.full(bm.shape + (3,), (34, 34, 34), np.uint8)  # LCD kapalı alan
        img[bm > 0] = (235, 235, 235)
        if i in self.island_layers:  # desteksiz başlayan bölgeler: vurgu rengi (Tango'daki kırmızı ada)
            for m in self._island_masks.get(i, []):
                img[m] = (240, 80, 70)
        img[[0, -1], :] = (90, 90, 90)
        img[:, [0, -1]] = (90, 90, 90)
        return img[::-1]  # y yukarı (önden görünüm, Tango gibi)

    def show_layer(self, i: int) -> None:
        if self.sr is None or self.sr.n_layers == 0:
            return
        img = np.ascontiguousarray(self.layer_image(i))
        h, w, _ = img.shape
        q = QImage(img.data, w, h, 3 * w, QImage.Format_RGB888).copy()
        pm = QPixmap.fromImage(q)
        size = self.image.size()
        if size.width() > 10 and size.height() > 10:
            pm = pm.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image.setPixmap(pm)
        ex = layer_exposures(self.sr.n_layers, self.win.resin)[i]
        rows = [("Katman", f"{i + 1} / {self.sr.n_layers}"), ("Z", f"{(i + 1) * self.sr.layer_height:.3f} mm"),
                ("Kesit alanı", f"{self.areas[i]:.1f} mm²"), ("Pozlama", f"{ex:.2f} s")]
        if i in self.island_layers:
            rows.append((f"<span style='color:{theme.ACCENT}'>Ada</span>",
                         f"<span style='color:{theme.ACCENT}'>{self.island_layers[i]}</span>"))
        self.layer_info.setText(self._table(rows))

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        if self.sr is not None:
            self.show_layer(self.slider.value())

    # ------------------------------------------------------------ dışa aktar
    def export(self, path: str | Path):
        path = Path(path)
        win = self.win
        if path.suffix.lower() == ".zip":
            from ..core.formats.zip_png import export_zip
            return export_zip(self.mesh, path, win.printer, win.resin)
        return export_goo(self.mesh, path.with_suffix(".goo"), win.printer, win.resin, slice_result=self.sr)

    def export_dialog(self) -> None:
        if self.sr is None:
            return
        fn, _ = QFileDialog.getSaveFileName(self, "Dışa aktar", f"{self.win.project_name}.goo",
                                            "ELEGOO GOO (*.goo);;PNG katmanları (*.zip)")
        if fn:
            self.export(fn)
            self.win.hint.setText(f"Dışa aktarıldı: {fn}")
