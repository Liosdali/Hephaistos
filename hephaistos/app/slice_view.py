"""DİLİMLEME sekmesi (Tango 'Slicing' düzeni): katman önizlemesi + katman kaydırıcısı + özet + dışa aktar.

Sol: seçili katmanın LCD görüntüsü (önizleme çözünürlüğünde, plaka çerçevesiyle).
Sağ: dikey katman kaydırıcısı ve yan panel — katman no / z / kesit alanı, toplam süre, hacim, ağırlık,
maliyet, ayrılma (peel) uyarıları ve vurgu renkli "Dışa aktar" (.goo / .zip).
Dosya kipi (`open_goo`): diskteki bir .goo salt okunur gezilir; sahneye ve önbelleğine dokunmaz.
Önizleme hızlı olsun diye yazıcı çözünürlüğü k kat küçültülerek rasterleştirilir (k ≥ 1, genişlik ≤ 1600).
"""
from __future__ import annotations

import math
import os
import threading
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QSizePolicy, QSlider, QVBoxLayout,
    QWidget,
)

from ..core.formats import goo as G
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


def read_goo(path: str | Path) -> dict:
    """.goo dosyasını gezgin için okur: dosya, katman alanları (mm²) ve alan sıçramaları."""
    g = G.GooFile.read(path)
    if not g.layers:
        raise ValueError("dosyada katman yok")
    p = g.params
    px_mm2 = p["x_size"] / p["x_resolution"] * p["y_size"] / p["y_resolution"]
    areas = np.array([G.lit_pixels(la.data) for la in g.layers]) * px_mm2
    return {"goo": g, "goo_areas": areas, "goo_report": analyze_layers(areas, p["layer_thickness"])}


def confirm_islands(sr, i: int, printer, pres) -> list[np.ndarray]:
    """Önizlemede ada görünen katmanı yazıcı çözünürlüğünde yeniden dener (ince detaylar düşük
    çözünürlükte kopuk görünüp sahte ada üretir). Doğrulanan adaları önizleme maskesine küçültür."""
    import cv2
    res, px = printer.resolution, printer.pixel_mm
    cur = rasterize(sr.layer_segments(i), res, px)
    prev = rasterize(sr.layer_segments(i - 1), res, px)
    min_px = max(2, int(np.ceil(ISLAND_MIN_MM2 / (px[0] * px[1]))))
    return [cv2.resize(m.astype(np.uint8) * 255, pres, interpolation=cv2.INTER_AREA) > 0
            for m in island_components(cur, prev, min_px)]


def analyze_plate(mesh, printer, layer_height: float) -> dict:
    """Arayüzden bağımsız (iş parçacığında çalışabilir): dilimle, önizleme alanları, peel raporu, adalar."""
    sr = slice_mesh(mesh, layer_height)
    k = max(1, math.ceil(printer.resolution[0] / PREVIEW_MAX_W))
    rx, ry = printer.resolution
    pres = (rx // k, ry // k)
    px = printer.pixel_mm
    ppx = (px[0] * k, px[1] * k)
    min_px = max(2, int(np.ceil(ISLAND_MIN_MM2 / (ppx[0] * ppx[1]))))
    n = sr.n_layers
    counts = np.zeros(n, np.int64)
    isl, masks = {}, {}

    def chunk(lo: int, hi: int) -> list[int]:
        """[lo, hi) katmanları; her parça kendi 'önceki katmanını' lo-1'den kurar → sıralı sürümle aynı sonuç."""
        cand = []
        prev = rasterize(sr.layer_segments(lo - 1), pres, ppx) if lo else None
        for i in range(lo, hi):
            bm = rasterize(sr.layer_segments(i), pres, ppx)
            counts[i] = np.count_nonzero(bm)
            if prev is not None and island_components(bm, prev, min_px):
                cand.append(i)
            prev = bm
        return cand

    workers = min(os.cpu_count() or 4, 8, max(1, n // 64))
    edges = np.linspace(0, n, workers + 1).astype(int)
    if workers > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(workers) as ex:
            cands = [c for part in ex.map(lambda k: chunk(edges[k], edges[k + 1]), range(workers)) for c in part]
    else:
        cands = chunk(0, n)
    cands = sorted(cands)
    if len(cands) > 1:  # tam çözünürlükte doğrulama da paralel (katman başına iki 11520×5120 rasterleştirme)
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(min(len(cands), os.cpu_count() or 4)) as ex:
            results = list(ex.map(lambda i: confirm_islands(sr, i, printer, pres), cands))
    else:
        results = [confirm_islands(sr, i, printer, pres) for i in cands]
    for i, ms in zip(cands, results):
        if ms:
            isl[i], masks[i] = len(ms), ms
    areas = counts * ppx[0] * ppx[1]
    return {"sr": sr, "pres": pres, "ppx": ppx, "areas": areas, "report": analyze_layers(areas, layer_height),
            "island_layers": isl, "island_masks": masks}


class SliceView(QWidget):
    _done = Signal(int, object, object)
    _export_progress = Signal(int, int, int, int)   # iş, iş sayısı, katman, katman sayısı
    _export_done = Signal(object, str)              # yazılan yollar, hata metni

    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self.sr = None
        self.mesh = None
        self.areas = np.zeros(0)
        self.report: dict = {}
        self.island_layers: dict[int, int] = {}
        self._island_masks: dict = {}
        self._cache_key = None
        self._gen = 0
        self._done.connect(self._finished)
        self._export_progress.connect(self._on_export_progress)
        self._export_done.connect(self._on_export_done)
        self._export_busy = False
        self._journal_ok = True
        self.goo_path: Path | None = None          # dolu: dosya kipi (sahne değil, diskteki .goo gösterilir)
        self.goo: G.GooFile | None = None          # None: dosya henüz okunuyor
        self.last_exported: list = []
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
        self.reslice_btn.clicked.connect(self.reslice)
        self.export_btn = QPushButton("Dışa aktar…", objectName="accent")
        self.export_btn.setToolTip("Birden fazla dolu plaka varsa hepsi tek seferde: ad_plaka1.goo, ad_plaka2.goo …")
        self.export_btn.clicked.connect(self.export_dialog)
        self.file_label = QLabel()
        self.file_label.setWordWrap(True)
        self.file_label.setStyleSheet(f"color:{theme.ACCENT}; font-weight:700;")
        self.file_back = QPushButton("Sahneye dön")
        self.file_back.setToolTip("Dosyayı kapatır; geçerli plakanın dilimini gösterir")
        self.file_back.clicked.connect(self.close_goo)
        self.file_label.hide()
        self.file_back.hide()
        for w in (title, self.file_label, self.file_back, self.layer_info, self.summary, self.warnings):
            sv.addWidget(w)
        sv.addStretch(1)
        # baskı simülasyonu (Lychee "print simulation"): katmanları alttan üste oynat
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QComboBox
        play_row = QHBoxLayout()
        self.play_btn = QPushButton("▶ Oynat")
        self.play_btn.setCheckable(True)
        self.play_btn.setToolTip("Katmanları baskı sırasıyla oynat (sondaysa baştan başlar)")
        self.play_btn.toggled.connect(self.set_playing)
        self.play_speed = QComboBox()
        for text, step in (("1×", 1), ("5×", 5), ("20×", 20), ("50×", 50)):
            self.play_speed.addItem(text, step)
        self.play_speed.setCurrentIndex(2)
        self.play_speed.setToolTip("Her karede ilerlenecek katman sayısı")
        play_row.addWidget(self.play_btn, 1)
        play_row.addWidget(self.play_speed)
        sv.addLayout(play_row)
        self._play_timer = QTimer(self)
        self._play_timer.setInterval(40)
        self._play_timer.timeout.connect(self.play_step)
        sv.addWidget(self.reslice_btn)
        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        self.progress.setStyleSheet(f"QProgressBar {{ background:{theme.BG}; border:1px solid {theme.BORDER2}; "
                                    f"height:16px; text-align:center; font-size:10px; }}"
                                    f"QProgressBar::chunk {{ background:{theme.ACCENT}; }}")
        self.progress.hide()
        sv.addWidget(self.progress)
        sv.addWidget(self.export_btn)
        self.export_all_btn = QPushButton("Yalnızca bu plaka…")
        self.export_all_btn.setToolTip("Yalnızca etkin plaka: ad_plakaN.goo")
        self.export_all_btn.clicked.connect(self.export_current_dialog)
        sv.addWidget(self.export_all_btn)
        self.journal_btn = QPushButton("Baskı günlüğü…")
        self.journal_btn.setToolTip("Dışa aktarılan yazıcı dosyaları: ayarlar, süre, maliyet; sonucu ve notu siz girersiniz")
        self.journal_btn.clicked.connect(self.open_journal)
        sv.addWidget(self.journal_btn)
        h.addWidget(side)

    # ------------------------------------------------------------ baskı simülasyonu
    def set_playing(self, on: bool) -> None:
        if on and self.slider.maximum() <= 0:
            self.play_btn.setChecked(False)
            return
        if on:
            if self.slider.value() >= self.slider.maximum():
                self.slider.setValue(0)
            self._play_timer.start()
        else:
            self._play_timer.stop()
        self.play_btn.setText("❚❚ Durdur" if on else "▶ Oynat")

    def play_step(self) -> None:
        """Bir kare: kaydırıcıyı hız kadar ilerlet; sona gelince dur."""
        v = min(self.slider.value() + int(self.play_speed.currentData()), self.slider.maximum())
        self.slider.setValue(v)
        if v >= self.slider.maximum():
            self.play_btn.setChecked(False)

    def hideEvent(self, e) -> None:
        self.play_btn.setChecked(False)      # sekmeden çıkınca oynatma durur
        super().hideEvent(e)

    # ------------------------------------------------------------ veri
    def reslice(self) -> None:
        self._cache_key = None
        self.load(block=False)

    def load(self, block: bool = True) -> bool:
        """Geçerli plakayı dilimler; nesne yoksa boş durum gösterir. Dosya kipinde açık .goo gösterilir."""
        if self.goo_path is not None:
            return True
        win = self.win
        self.mesh = win.scene.plate_mesh(win.current_plate)
        if self.mesh is None:
            self.sr = None
            self.image.setPixmap(QPixmap())
            self.image.setText("Plakada nesne yok — HAZIRLIK sekmesinde model ekleyin")
            self.image.setStyleSheet(f"color:{theme.MUTED};")
            for w in (self.layer_info, self.summary, self.warnings):
                w.setText("")
            self._set_export_enabled(False)
            self.slider.setRange(0, 0)
            return False
        self.image.setStyleSheet("")
        key = (hash(self.mesh.vertices), hash(self.mesh.faces),
               win.printer["id"], win.resin["layer_thickness_mm"])
        if key == self._cache_key and self.sr is not None:      # sahne değişmedi: yeniden dilimleme yok
            self._apply(None)
            return True
        self._gen += 1
        gen, mesh, printer, lh = self._gen, self.mesh, win.printer, win.resin["layer_thickness_mm"]
        if block:
            self._apply(analyze_plate(mesh, printer, lh), key)
            return True
        self.image.setPixmap(QPixmap())
        self.image.setText("Dilimleniyor…")
        self.sr = None                       # eski dilim yeni sahneyle dışa aktarılmasın
        self._set_export_enabled(False)
        self.reslice_btn.setEnabled(False)

        def work():
            try:
                res = analyze_plate(mesh, printer, lh)
            except Exception as e:  # noqa: BLE001 — arayüzde göster
                res = {"error": str(e)}
            self._done.emit(gen, key, res)

        threading.Thread(target=work, daemon=True).start()
        return True

    # ------------------------------------------------------------ dosya kipi (.goo gezgini, salt okunur)
    def open_goo(self, path: str | Path, block: bool = False) -> None:
        """Diskteki .goo'yu gezer. Okuma arka planda; bozuk dosyada uyarı verip sahneye döner."""
        self._gen += 1                             # süren dilimleme bu görünümün üstüne yazmasın
        gen, self.goo_path, self.goo = self._gen, Path(path), None
        self.sr = self._cache_key = None
        self.play_btn.setChecked(False)
        self.slider.setRange(0, 0)
        self._set_file_mode(True)
        self.image.setPixmap(QPixmap())
        self.image.setText("Dosya okunuyor…")
        self.win._module_changed(1)

        def work():
            try:
                res = read_goo(path)
            except Exception as e:  # noqa: BLE001 — bozuk dosya: arayüzde göster
                res = {"error": str(e)}
            return res

        if block:
            self._finished(gen, None, work())
        else:
            threading.Thread(target=lambda: self._done.emit(gen, None, work()), daemon=True).start()

    def close_goo(self) -> None:
        """Dosya kipinden çıkar ve sahnenin dilimini gösterir."""
        if self.goo_path is None:
            return
        self._gen += 1
        self.goo_path = self.goo = None
        self.play_btn.setChecked(False)
        self._set_file_mode(False)
        if not self.isHidden():
            self.load(block=not self.win.isVisible())

    def _set_file_mode(self, on: bool) -> None:
        self.file_label.setText(f"Dosya: {self.goo_path.name}" if on else "")
        self.file_label.setToolTip(str(self.goo_path) if on else "")
        self.file_label.setVisible(on)
        self.file_back.setVisible(on)
        self.reslice_btn.setVisible(not on)
        self.export_btn.setVisible(not on)
        self.export_all_btn.setVisible(not on and self.win.scene.plate_count > 1)
        for w in (self.layer_info, self.summary, self.warnings):
            w.setText("")
        if on:
            self._set_export_enabled(False)

    def _show_goo(self, res: dict) -> None:
        self.goo, self.areas, rep = res["goo"], res["goo_areas"], res["goo_report"]
        p, n = self.goo.params, len(self.goo.layers)
        lh = p["layer_thickness"]
        head = {k: G.text(self.goo.header[k]) for k in ("printer_name", "profile_name", "software_info", "file_time")}
        self.summary.setText(self._table([
            ("Yazıcı", head["printer_name"]), ("Reçine", head["profile_name"]),
            ("Katman", f"{n} × {lh * 1000:.0f} µm"), ("Yükseklik", f"{n * lh:.2f} mm"),
            ("Baskı süresi", format_duration(p["printing_time"])), ("Hacim", f"{p['total_volume'] / 1000:.2f} ml"),
            ("Ağırlık", f"{p['total_weight']:.2f} g"),
            ("Maliyet", f"~{p['total_price']:.2f} {G.text(p['price_unit'])}"),
            ("Yazılım", head["software_info"]), ("Tarih", head["file_time"])]))
        warn = [f"En büyük kesit {rep['max_area_mm2']:.0f} mm² (z {rep['max_z']:.2f} mm)"]
        blank = np.flatnonzero(self.areas == 0)
        if len(blank):
            warn.append(f"<span style='color:{theme.ACCENT}'>Boş katman: {len(blank)} (ilk: "
                        + ", ".join(str(i + 1) for i in blank[:3]) + ")</span>")
        warn += self._jump_lines(rep)
        warn.append("Salt okunur · ada denetimi dosyada yapılmaz")
        self.warnings.setText("<br>".join(warn))
        self.image.setText("")
        self.image.setStyleSheet("")
        self.slider.blockSignals(True)
        self.slider.setRange(0, n - 1)
        self.slider.setValue(n - 1)
        self.slider.blockSignals(False)
        self.show_layer(n - 1)

    def goo_image(self, i: int) -> np.ndarray:
        """Dosyadaki katmanın önizlemesi; küçültme alan ortalamalı (ince detay kaybolmaz)."""
        import cv2
        bm = self.goo.layer_bitmap(i)
        k = max(1, math.ceil(bm.shape[1] / PREVIEW_MAX_W))
        bm = cv2.resize(bm, (bm.shape[1] // k, bm.shape[0] // k), interpolation=cv2.INTER_AREA)
        img = np.repeat(np.maximum(bm, 34)[:, :, None], 3, axis=2)
        img[[0, -1], :] = img[:, [0, -1]] = 90
        return img[::-1]

    def _set_export_enabled(self, on: bool) -> None:
        self.export_btn.setEnabled(on)
        self.export_all_btn.setEnabled(on)

    def _finished(self, gen: int, key, res: dict) -> None:
        if gen != self._gen:  # daha yeni bir dilimleme başlatıldı
            return
        self.reslice_btn.setEnabled(True)
        if self.goo_path is not None:
            if "error" in res:
                name = self.goo_path.name
                self.close_goo()
                QMessageBox.warning(self.win, "Dosya açılamadı", f"{name}: {res['error']}")
            else:
                self._show_goo(res)
            return
        if "error" in res:
            self.image.setText(f"Dilimleme hatası: {res['error']}")
            return
        self._apply(res, key)

    def _apply(self, res: dict | None, key=None) -> None:
        if res is not None:
            self.sr, self._pres, self._ppx = res["sr"], res["pres"], res["ppx"]
            self.areas, self.report = res["areas"], res["report"]
            self.island_layers, self._island_masks = res["island_layers"], res["island_masks"]
            self._cache_key = key
        self.win.slice_report_fresh = (self.win.current_plate, self.report)   # uygunluk rozeti için güncel dilim
        if hasattr(self.win, "_fit_timer"):
            self.win._fit_timer.start()
        self.image.setText("")
        n = self.sr.n_layers
        self.slider.blockSignals(True)
        self.slider.setRange(0, max(0, n - 1))
        self.slider.setValue(max(0, n - 1))
        self.slider.blockSignals(False)
        self._summary()
        self._set_export_enabled(True)
        self.export_all_btn.setVisible(self.win.scene.plate_count > 1)
        self.reslice_btn.setEnabled(True)
        self.show_layer(self.slider.value())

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
        warn = [f"En büyük kesit {self.report['max_area_mm2']:.0f} mm² (z {self.report['max_z']:.2f} mm)"]
        if self.island_layers:
            first = sorted(self.island_layers)[:3]
            warn.append(f"<span style='color:{theme.ACCENT}'>Desteksiz ada: {sum(self.island_layers.values())} "
                        f"bölge, {len(self.island_layers)} katmanda (ilk: "
                        + ", ".join(str(i + 1) for i in first) + ")</span>")
        else:
            warn.append("Desteksiz ada yok")
        warn += self._jump_lines(self.report)
        from ..core.suggest import suggestions
        for level, text in suggestions(self.areas, win.resin, win.printer):
            color = theme.ACCENT if level == "uyarı" else theme.MUTED
            warn.append(f"<span style='color:{color}'>{'⚠' if level == 'uyarı' else 'Öneri:'} {text}</span>")
        self.warnings.setText("<br>".join(warn))

    @staticmethod
    def _jump_lines(report: dict) -> list[str]:
        jumps = report.get("jumps", [])
        out = [f"<span style='color:{theme.ACCENT}'>Ani alan artışı: katman {j[0]} (z {j[1]:.2f}) "
               f"{j[3]:.0f}→{j[2]:.0f} mm²</span>" for j in jumps[:4]]
        if len(jumps) > 4:
            out.append(f"… ve {len(jumps) - 4} uyarı daha")
        return out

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
        if self.goo is not None:
            la = self.goo.layers[i].params
            try:
                img = self.goo_image(i)
            except ValueError as e:                # tek bozuk katman gezinmeyi durdurmasın
                self.image.setText(f"Katman {i + 1} okunamadı: {e}")
                return
            self._draw(img)
            self.layer_info.setText(self._table([
                ("Katman", f"{i + 1} / {len(self.goo.layers)}"), ("Z", f"{la['z']:.3f} mm"),
                ("Kesit alanı", f"{self.areas[i]:.1f} mm²"), ("Pozlama", f"{la['exposure_time']:.2f} s")]))
            return
        if self.sr is None or self.sr.n_layers == 0:
            return
        self._draw(self.layer_image(i))
        ex = layer_exposures(self.sr.n_layers, self.win.resin)[i]
        rows = [("Katman", f"{i + 1} / {self.sr.n_layers}"), ("Z", f"{(i + 1) * self.sr.layer_height:.3f} mm"),
                ("Kesit alanı", f"{self.areas[i]:.1f} mm²"), ("Pozlama", f"{ex:.2f} s")]
        if i in self.island_layers:
            rows.append((f"<span style='color:{theme.ACCENT}'>Ada</span>",
                         f"<span style='color:{theme.ACCENT}'>{self.island_layers[i]}</span>"))
        self.layer_info.setText(self._table(rows))

    def _draw(self, img: np.ndarray) -> None:
        img = np.ascontiguousarray(img)
        h, w, _ = img.shape
        q = QImage(img.data, w, h, 3 * w, QImage.Format_RGB888).copy()
        pm = QPixmap.fromImage(q)
        size = self.image.size()
        if size.width() > 10 and size.height() > 10:
            pm = pm.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image.setPixmap(pm)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        if self.sr is not None or self.goo is not None:
            self.show_layer(self.slider.value())

    def open_journal(self) -> None:
        from .journal_dialog import JournalDialog
        JournalDialog(self.win).exec()

    # ------------------------------------------------------------ dışa aktar
    @staticmethod
    def write_file(path: str | Path, mesh, printer, resin, progress=None, sr=None, parts=None):
        """Tek dosya yazar: .zip → PNG katmanları; .goo (ya da uzantısız) → doğrudan .goo; başka uzantı (ctb, pwsz …)
        → geçici .goo, sonra UVtools ile dönüştürülür. Dönüş: (yazılan yol, sonuç)."""
        path = Path(path)
        ext = path.suffix.lower()
        if ext == ".zip":
            from ..core.formats.zip_png import export_zip
            return path, export_zip(mesh, path, printer, resin, progress=progress)
        if ext in (".svg", ".cli"):               # vektör dilimler (konturlar)
            from ..core.formats import vector_slices as V
            fn = V.export_svg if ext == ".svg" else V.export_cli
            return path, fn(mesh, path, printer, resin, progress=progress)

        def write(p):
            return export_goo(mesh, p, printer, resin, progress=progress, slice_result=sr, preview_meshes=parts)
        if ext in ("", ".goo"):
            goo_path = path.with_suffix(".goo")
            return goo_path, write(goo_path)
        from ..core.formats import uvtools
        return path, uvtools.via_goo(path, write)

    def export(self, path: str | Path, mesh=None, sr=None, progress=None):
        """Eşzamanlı dışa aktarma (testler/CLI benzeri kullanım). `mesh`/`sr` verilmezse geçerli plaka."""
        win = self.win
        mesh = self.mesh if mesh is None else mesh
        sr = self.sr if sr is None and mesh is self.mesh else sr
        parts = win.scene.plate_parts(win.current_plate) if mesh is self.mesh else None
        return self.write_file(path, mesh, win.printer, win.resin, progress, sr, parts)[1]

    def export_async(self, jobs: list[tuple]) -> None:
        """Arka planda dışa aktarır. jobs: [(yol, mesh, slice_result|None)]; ilerleme çubuğu toplam katmanla."""
        self._export_busy = True
        self._set_export_enabled(False)
        self.progress.setRange(0, 0)  # ilk dilimleme süresince belirsiz
        self.progress.show()
        printer, resin, project = self.win.printer, self.win.resin, self.win.project_name
        from ..core import journal

        def work():
            done_paths = []
            self._journal_ok = True
            try:
                for k, job in enumerate(jobs):
                    path, mesh, sr = job[:3]
                    parts = job[3] if len(job) > 3 else None
                    def prog(i, n, k=k):
                        self._export_progress.emit(k, len(jobs), i, n)
                    p, out = self.write_file(path, mesh, printer, resin, prog, sr, parts)
                    done_paths.append(str(p))
                    if isinstance(out, G.GooFile):         # yazıcı dosyası (.goo ya da UVtools ile çevrilen)
                        self._journal_ok &= journal.record(p, project, printer, resin, out)
                self._export_done.emit(done_paths, "")
            except Exception as e:  # noqa: BLE001 — kullanıcıya göster
                self._export_done.emit(done_paths, str(e))

        threading.Thread(target=work, daemon=True).start()

    def _on_export_progress(self, k: int, m: int, i: int, n: int) -> None:
        self.progress.setRange(0, 1000)
        self.progress.setValue(int(1000 * (k + (i / max(1, n))) / max(1, m)))
        self.progress.setFormat(f"{k + 1}/{m} · katman {i}/{n}" if m > 1 else f"katman {i}/{n}")

    def _on_export_done(self, paths: list, error: str) -> None:
        self._export_busy = False
        self.progress.hide()
        self._set_export_enabled(self.sr is not None)
        if error:
            self.win.hint.setText(f"Dışa aktarma hatası: {error}")
        else:
            self.win.hint.setText("Dışa aktarıldı: " + ", ".join(Path(p).name for p in paths)
                                  + ("" if self._journal_ok else " · baskı günlüğüne yazılamadı"))
        self.last_exported = paths

    def all_plate_jobs(self, base: str | Path) -> list[tuple]:
        """Her dolu plaka için (yol, mesh, slice_result) işi; geçerli plakanın hazır dilimi yeniden kullanılır."""
        base = Path(base)
        stem, ext = base.with_suffix("").name, base.suffix.lower() or ".goo"
        jobs = []
        for i in range(self.win.scene.plate_count):
            mesh = self.win.scene.plate_mesh(i)
            if mesh is None:
                continue
            sr = self.sr if i == self.win.current_plate and self.mesh is not None else None
            jobs.append((str(base.with_name(f"{stem}_plaka{i + 1}{ext}")), mesh, sr, self.win.scene.plate_parts(i)))
        return jobs

    def export_jobs(self, path: str | Path, only_current: bool = False) -> list[tuple]:
        """Dışa aktarma işleri (Y2 spec): birden fazla dolu plaka varsa hepsi `ad_plakaN`; tek dolu plakada düz
        `ad`; `only_current` → yalnızca etkin plaka (çok plakalı projede `ad_plakaN`)."""
        win = self.win
        filled = [i for i in range(win.scene.plate_count) if any(o.visible for o in win.scene.on_plate(i))]
        if not only_current and len(filled) > 1:
            return self.all_plate_jobs(path)
        i = win.current_plate if (only_current or len(filled) != 1) else filled[0]
        p = Path(path)
        name = str(p)
        if only_current and win.scene.plate_count > 1:
            name = str(p.with_name(f"{p.with_suffix('').name}_plaka{i + 1}{p.suffix.lower() or '.goo'}"))
        reuse = i == win.current_plate and self.mesh is not None
        mesh = self.mesh if reuse else win.scene.plate_mesh(i)
        return [(name, mesh, self.sr if reuse else None, win.scene.plate_parts(i))] if mesh is not None else []

    def _ask_and_export(self, title: str, only_current: bool) -> None:
        if self._export_busy:
            return
        fn, _ = QFileDialog.getSaveFileName(self, title, f"{self.win.project_name}.{self.export_ext()}",
                                            self.export_filters())
        if fn:
            jobs = self.export_jobs(fn, only_current=only_current)
            if jobs:
                self.export_async(jobs)

    def export_ext(self) -> str:
        from ..core import profiles
        return profiles.output_format(self.win.printer)

    def export_filters(self) -> str:
        """Kaydet penceresi süzgeçleri: yazıcının kendi biçimi önce (goo değilse 'UVtools ile' notuyla)."""
        ext = self.export_ext()
        goo, png = "ELEGOO GOO (*.goo)", "PNG katmanları (*.zip)"
        vec = "SVG dilimler (*.svg);;CLI dilimler (*.cli)"
        if ext == "goo":
            return f"{goo};;{png};;{vec}"
        return f"{self.win.printer['name']} (*.{ext}) — UVtools ile;;{goo};;{png};;{vec}"

    def export_current_dialog(self) -> None:
        self._ask_and_export("Yalnızca bu plakayı dışa aktar", only_current=True)

    def export_dialog(self) -> None:
        self._ask_and_export("Dışa aktar", only_current=False)
