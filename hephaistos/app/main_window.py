"""Ana pencere — onaylı A tasarımı (docs/03-tasarim.md): Tango düzeni.

Başlık satırı (proje adı · HAZIRLIK/DİLİMLEME · geri/yinele/ayar/yardım)
Araç çubuğu (Plaka Tanımları, Geçmiş | ortalanmış tek sıra araçlar)
3D görünüm + kaplamalar (nesne listesi düğmesi, yüzen panel, bilgi, plaka sekmeleri, katman kaydırıcısı)
Durum satırı (ipucu)
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import trimesh

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence
from PySide6.QtWidgets import (
    QButtonGroup, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QPushButton, QSlider, QToolButton, QVBoxLayout, QWidget,
)

from ..core import mesh_io, profiles
from ..core import transform as T
from ..core.commands import AddObjects, RemoveObjects, SetAttribute, SetMatrices, SetPlacements, UndoStack
from ..core import arrange as A
from ..core import project as P
from ..core.scene import Scene
from ..core.slicing.export_goo import estimate_print, format_duration
from . import theme
from .icons import icon

# (anahtar, etiket, ikon, uygulandı mı)
TOOLS = [
    ("file", "Dosya", "dosya"), ("export", "Parçayı\nDışa Aktar", "disa"), ("repair", "Otomatik\nOnar", "onar"),
    ("move", "Taşı", "tasi"), ("rotate", "Döndür", "dondur"), ("scale", "Ölçekle", "olcek"),
    ("duplicate", "Çoğalt", "cogalt"), ("onplate", "Plakaya", "plakaya"), ("orient", "Yönlendir", "yon"),
    ("arrange", "Diz", "diz"), ("hollow", "Boşalt", "bosalt"), ("hole", "Delik", "delik"),
    ("label", "Etiket", "etiket"), ("honeycomb", "Petek", "petek"), ("boolean", "Boolean", "bool"),
    ("cut", "Kes", "kes"),
    ("measure", "Ölç", "olc"),
    ("support", "Destek\nModülü", "destek"), ("prepare", "Hazırla", "hazirla"), ("slice", "Dilimle", "dilim"),
]
HINTS = {
    "file": "Model dosyası açın (STL, OBJ, 3MF) — dosyaları pencereye sürükleyip bırakabilirsiniz",
    "default": ("Sol tık: çevir/eğ · Shift: 15° adım · Çift tık: dönüş merkezi · Orta/sağ tık: kaydır · "
                "Tekerlek: yakınlaştır · 1/7 ön · 5 izometrik · 8 üst"),
}


class FloatingPanel(QFrame):
    """Görünüm üzerinde yüzen araç paneli (Tango'daki 'Run Support Script' gibi)."""
    closed = Signal()

    def __init__(self, parent: QWidget, title: str):
        super().__init__(parent)
        self.setObjectName("floatPanel")
        self.setFixedWidth(300)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 8)
        lay.setSpacing(6)
        head = QHBoxLayout()
        head.setContentsMargins(10, 7, 6, 4)
        self.title = QLabel(title)
        self.title.setObjectName("panelTitle")
        close = QToolButton()
        close.setObjectName("iconBtn")
        close.setIcon(icon("kapat", "#bdbdbd", 14))
        close.setAccessibleName("Kapat")
        close.clicked.connect(self.hide)
        close.clicked.connect(self.closed)
        head.addWidget(self.title)
        head.addStretch(1)
        head.addWidget(close)
        lay.addLayout(head)
        self._head = head
        # gövde kaydırılabilir: pencereden uzun panel (ör. Destek + Elle düzenle + ada listesi) kesilmesin (#11)
        from PySide6.QtWidgets import QScrollArea
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self._inner = QWidget()
        self.body = QVBoxLayout(self._inner)
        self.body.setContentsMargins(10, 0, 10, 0)
        self.scroll.setWidget(self._inner)
        lay.addWidget(self.scroll)

    def fit_to(self, max_h: int) -> None:
        """Yükseklik = içerik (kaydırmalı metinler dahil) ya da `max_h`; sığmayan kısım kaydırılır (#11, #12)."""
        lay, inner = self.layout(), self._inner.layout()
        lay.activate()
        inner.activate()
        w = self.width()
        ih = inner.totalHeightForWidth(w) if inner.hasHeightForWidth() else inner.totalSizeHint().height()
        ih = max(ih, inner.totalMinimumSize().height())
        m = lay.contentsMargins()
        head = self._head.sizeHint().height() + m.top() + m.bottom() + lay.spacing()
        self.resize(w, max(60, min(head + ih + 4, max_h)))


class MainWindow(QMainWindow):
    _ladder_done = Signal(str)      # pozlama merdiveni arka plan işi bitti → ipucu metni
    _dim_done = Signal(str)         # ölçü testi arka plan işi bitti
    _fit_done = Signal(int, object)  # uygunluk denetimi bitti (nesil, denetimler)
    _job_done = Signal(object)  # run_job arka plan işi bitti (iş kaydı)

    def __init__(self, use_3d: bool = True):
        super().__init__()
        # gerçek pencerede ağır işler (Diz) arka planda çalışır; ekransız testlerde (use_3d=False) eşzamanlı
        self.background_jobs = use_3d
        self._job: dict | None = None   # süren run_job işi (aynı anda bir tane)
        self._job_done.connect(self._finish_job)
        from ..core import settings as S
        self.settings = S.load()
        try:
            self.printer = profiles.printer(self.settings.default_printer)
            self.resin = profiles.resin(self.settings.default_resin, printer=self.printer["id"])
        except ValueError:  # silinmiş kullanıcı profili → yerleşik varsayılan
            self.printer, self.resin = profiles.printer(), profiles.resin()
        self.scene = Scene(self.printer)
        self.history = UndoStack(on_change=self._history_changed)
        self.project_path: Path | None = None
        self.dirty = False
        self.project_name = "Adsız proje"
        self.setWindowTitle("Hephaistos")
        self.resize(1440, 900)
        self.setStyleSheet(theme.QSS)
        self.setAcceptDrops(True)

        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._build_titlebar())
        self.toolbar = self._build_toolbar()
        v.addWidget(self.toolbar)
        self.view_host = QWidget()
        v.addWidget(self.view_host, 1)
        from .slice_view import SliceView
        self.slice_view = SliceView(self)
        v.addWidget(self.slice_view, 1)
        self.slice_view.hide()
        v.addWidget(self._build_status())

        self.viewport = None
        if use_3d:
            from .viewport import Viewport
            self.viewport = Viewport(self.view_host, self.printer.build_volume)
            hl = QVBoxLayout(self.view_host)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.addWidget(self.viewport.interactor if hasattr(self.viewport, "interactor") else self.viewport)
        self._build_overlays()
        if self.viewport:
            self.viewport.enable_selection(self._viewport_pick)
            self.viewport.on_plate_clicked = self.switch_plate   # başka plakanın zeminine tık
        self._build_shortcuts()
        self._ladder_done.connect(self._on_ladder_done)
        self._dim_done.connect(self._on_dim_done)
        self._fit_timer.start()        # boş açılışta da rozet denetlensin ("Denetleniyor…" takılı kalmasın)
        from PySide6.QtCore import QTimer
        self._autosave_timer = QTimer(self)
        self._autosave_timer.timeout.connect(self.autosave)
        self._apply_autosave_interval()
        self.refresh()

    # ------------------------------------------------------------ yapı
    def _build_titlebar(self) -> QWidget:
        w = QWidget(objectName="chrome")
        w.setFixedHeight(32)
        g = QGridLayout(w)
        g.setContentsMargins(10, 0, 6, 0)
        left = QHBoxLayout()
        from .brand import pixmap as brand_pixmap
        logo = QLabel()
        logo.setFixedSize(16, 16)
        logo.setPixmap(brand_pixmap(16))          # onaylı ikon A (örs ve katmanlar)
        self.title_label = QLabel(objectName="title")
        left.addWidget(logo)
        left.addWidget(self.title_label)
        left.addStretch(1)
        g.addLayout(left, 0, 0)
        mid = QHBoxLayout()
        mid.setSpacing(28)
        self.module_group = QButtonGroup(self)
        for i, name in enumerate(["HAZIRLIK", "DİLİMLEME"]):
            b = QPushButton(name, objectName="moduleTab")
            b.setCheckable(True)
            b.setChecked(i == 0)
            self.module_group.addButton(b, i)
            mid.addWidget(b)
        self.module_group.idClicked.connect(self._module_changed)
        g.addLayout(mid, 0, 1, Qt.AlignCenter)
        right = QHBoxLayout()
        right.addStretch(1)
        self.title_buttons: dict[str, QToolButton] = {}
        for key, ic, tip in [("undo", "geri", "Geri al (Ctrl+Z)"), ("redo", "ileri", "Yinele (Ctrl+Y)"),
                             ("settings", "ayar", "Ayarlar"), ("help", "yardim", "Yardım")]:
            b = QToolButton(objectName="iconBtn")
            b.setIcon(icon(ic, "#c4c4c4", 15, 2))
            b.setToolTip(tip)
            b.setAccessibleName(tip)
            right.addWidget(b)
            self.title_buttons[key] = b
        self.title_buttons["undo"].clicked.connect(self.undo)
        self.title_buttons["redo"].clicked.connect(self.redo)
        self.title_buttons["settings"].clicked.connect(self.open_settings)
        self.title_buttons["help"].clicked.connect(self.show_help)
        g.addLayout(right, 0, 2)
        for c in range(3):
            g.setColumnStretch(c, 1)
        return w

    def _build_toolbar(self) -> QWidget:
        w = QWidget(objectName="chrome")
        w.setFixedHeight(58)
        w.setStyleSheet(f"QWidget#chrome {{ border-top: 1px solid #333333; background: {theme.CHROME}; }}")
        h = QHBoxLayout(w)
        h.setContentsMargins(8, 2, 8, 2)
        h.setSpacing(1)
        self.side_buttons: dict[str, QToolButton] = {}
        for key, label, ic in [("plates", "Plaka\nTanımları", "plaka"), ("history", "Geçmiş", "gecmis")]:
            b = self._tool_button(label, ic, width=62)
            self.side_buttons[key] = b
            h.addWidget(b)
        self.side_buttons["plates"].clicked.connect(self.open_plate_settings)
        self.side_buttons["history"].clicked.connect(lambda: self.open_transform("history"))
        h.addStretch(1)
        self.tool_buttons: dict[str, QToolButton] = {}
        for key, label, ic in TOOLS:
            b = self._tool_button(label, ic)
            b.setProperty("tool", key)
            b.clicked.connect(lambda _=False, k=key: self.on_tool(k))
            self.tool_buttons[key] = b
            h.addWidget(b)
        h.addStretch(1)
        h.addSpacing(124)  # sol grupla simetri → orta grup gerçekten ortalanır
        return w

    def _tool_button(self, label: str, ic: str, width: int = 54) -> QToolButton:
        b = QToolButton(objectName="tool")
        b.setText(label)
        b.setIcon(icon(ic))
        b.setIconSize(QSize(20, 20))
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        b.setFixedSize(width, 52)
        b.setAccessibleName(label.replace("\n", " "))
        return b

    def _build_status(self) -> QWidget:
        w = QWidget(objectName="chrome")
        w.setFixedHeight(22)
        h = QHBoxLayout(w)
        h.setContentsMargins(8, 0, 8, 0)
        self.hint = QLabel(HINTS["default"], objectName="hint")
        h.addStretch(1)
        h.addWidget(self.hint)
        h.addStretch(1)
        return w

    def _build_overlays(self) -> None:
        host = self.view_host
        self.list_btn = QToolButton(host, objectName="iconBtn")
        self.list_btn.setIcon(icon("ok_sag", "#d0d0d0", 12, 3))
        self.list_btn.setFixedSize(22, 22)
        self.list_btn.setStyleSheet("background:#3a3a3a; border-radius:11px;")
        self.list_btn.setToolTip("Nesne listesi")
        self.list_btn.clicked.connect(self.toggle_objects)

        self.obj_panel = FloatingPanel(host, "Nesneler")
        self.obj_list = QListWidget()
        self.obj_list.setMinimumHeight(240)
        self.obj_panel.body.addWidget(self.obj_list)
        self.obj_panel.hide()
        self.obj_list.setSelectionMode(QListWidget.ExtendedSelection)
        self.obj_list.itemSelectionChanged.connect(self._selection_changed)
        self.obj_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.obj_list.customContextMenuRequested.connect(self._object_menu)
        self.obj_list.itemDoubleClicked.connect(lambda it: self.rename_dialog())
        for seq, fn in [(QKeySequence.Delete, self.delete_selected), (QKeySequence("F2"), self.rename_dialog),
                        (QKeySequence("Ctrl+D"), self.duplicate_selected)]:
            a = QAction(self.obj_list)
            a.setShortcut(seq)
            a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
            a.triggered.connect(fn)
            self.obj_list.addAction(a)

        from .transform_panel import TITLES, TransformPanel
        self._tf_titles = TITLES
        self.tool_panel = FloatingPanel(host, "")
        self.transform_panel = TransformPanel(self)
        self.tool_panel.body.addWidget(self.transform_panel)
        from .repair_panel import RepairPanel
        from .support_panel import SupportPanel
        from .hollow_panel import HollowPanel
        from .history_panel import HistoryPanel
        from .modeling_panels import BooleanPanel, CutPanel, LabelPanel, MeasurePanel
        from .prepare_panel import PreparePanel
        self.prepare_panel = PreparePanel(self)
        self.repair_panel = RepairPanel(self)
        self.support_panel = SupportPanel(self)
        self.hollow_panel = HollowPanel(self)
        self.history_panel = HistoryPanel(self)
        self.label_panel = LabelPanel(self)
        self.boolean_panel = BooleanPanel(self)
        self.measure_panel = MeasurePanel(self)
        self.cut_panel = CutPanel(self)
        self.panels = {"move": self.transform_panel, "rotate": self.transform_panel, "scale": self.transform_panel,
                       "repair": self.repair_panel, "support": self.support_panel,
                       "hollow": self.hollow_panel, "hole": self.hollow_panel, "history": self.history_panel,
                       "label": self.label_panel, "boolean": self.boolean_panel, "honeycomb": self.hollow_panel,
                       "measure": self.measure_panel, "prepare": self.prepare_panel, "cut": self.cut_panel}
        for p in (self.repair_panel, self.support_panel, self.hollow_panel, self.history_panel, self.label_panel,
                  self.boolean_panel, self.measure_panel, self.prepare_panel, self.cut_panel):
            self.tool_panel.body.addWidget(p)
            p.hide()
        self.tool_panel.closed.connect(self._tool_panel_closed)
        self.tool_panel.hide()
        self.active_tool: str | None = None

        from .job_strip import JobStrip
        self.jobs = JobStrip(host)                 # yükleniyor (onaylı tasarım C · üst şerit)
        self.info = QLabel(host, objectName="info")
        self.info.setTextFormat(Qt.RichText)
        # baskı uygunluk rozeti (onaylı tasarım U-A): bilgi kaplamasının üstünde, tıklayınca kontrol listesi
        self.fit_btn = QPushButton("Denetleniyor…", host, objectName="plateTab")
        self.fit_btn.setToolTip("Baskı uygunluk denetimi: ada, tuzak, hacim, ince yer, alan artışı — tıkla")
        self.fit_btn.clicked.connect(self.show_fit_menu)
        self.fit_checks: list = []
        self.slice_report_fresh = None
        self._fit_gen = 0
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.setInterval(700)
        self._fit_timer.timeout.connect(self.run_fit_checks)
        self._fit_done.connect(self._on_fit_done)

        self.plate_bar = QWidget(host)
        pl = QHBoxLayout(self.plate_bar)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(2)
        self.plate_group = QButtonGroup(self)
        self.plate_group.idClicked.connect(self.switch_plate)
        self.plate_layout = pl
        self._add_plate_tab(0)
        add = QPushButton("+", objectName="plateTab")
        add.setToolTip("Plaka ekle")
        add.clicked.connect(self.add_plate)
        pl.addWidget(add)
        self.plate_add_btn = add

        self.layer_slider = QSlider(Qt.Vertical, host)
        self.layer_slider.setToolTip("3B kesit: aşağı çekince modelin üstü gizlenir, içi görünür (en üst: kapalı)")
        self.layer_slider.setRange(0, 1000)
        self.layer_slider.setValue(1000)
        self.section_z: float | None = None
        self.layer_slider.valueChanged.connect(lambda _v: self._section_changed())

    def _add_plate_tab(self, idx: int) -> None:
        b = QPushButton(f"Plaka {idx + 1}", objectName="plateTab")
        b.setCheckable(True)
        self.plate_group.addButton(b, idx)
        self.plate_layout.insertWidget(idx, b)
        b.setChecked(True)
        self.current_plate = idx

    def _build_shortcuts(self) -> None:
        keys = {"1": "front", "7": "front", "2": "bottom", "4": "left", "5": "iso", "6": "right", "8": "top", "9": "back"}
        for k, name in keys.items():
            a = QAction(self)
            a.setShortcut(QKeySequence(k))
            a.triggered.connect(lambda _=False, n=name: self.viewport and self.viewport.view(n))
            self.addAction(a)
        a = QAction(self)   # V: dik izdüşüm aç/kapa
        a.setShortcut(QKeySequence("V"))
        a.triggered.connect(lambda _=False: self.viewport and self.viewport.set_ortho(
            not self.viewport.camera.GetParallelProjection()))
        self.addAction(a)
        a = QAction(self)   # 0: tüm plakaları çerçevele
        a.setShortcut(QKeySequence("0"))
        a.triggered.connect(lambda _=False: self.viewport and self.viewport.frame_all())
        self.addAction(a)
        for seq, fn in [(QKeySequence.Save, self.save_project_dialog), (QKeySequence.Open, self.open_files), (QKeySequence.Undo, self.undo),
                        (QKeySequence.Redo, self.redo), (QKeySequence("Ctrl+Y"), self.redo)]:
            a = QAction(self)
            a.setShortcut(seq)
            a.triggered.connect(fn)
            self.addAction(a)
        # araç kısayolları (metin kutuları harf tuşlarını önce kendileri alır, çakışmaz)
        self.tool_shortcuts = {"M": "move", "R": "rotate", "S": "scale", "H": "repair", "U": "support",
                               "B": "hollow", "O": "orient", "A": "arrange", "D": "measure", "P": "prepare", "K": "cut",
                               "Ctrl+E": "slice"}
        for seq, key in self.tool_shortcuts.items():
            a = QAction(self)
            a.setShortcut(QKeySequence(seq))
            a.triggered.connect(lambda _=False, k=key: self.on_tool(k))
            self.addAction(a)
            b = self.tool_buttons.get(key)
            if b is not None:
                b.setToolTip(f"{b.text().replace(chr(10), ' ')} ({seq})")
        esc = QAction(self)
        esc.setShortcut(QKeySequence("Esc"))
        esc.triggered.connect(self.escape)
        self.addAction(esc)

    def escape(self) -> None:
        """Esc: seçili destek varsa önce seçimi bırakır; yoksa açık aracı kapatır; DİLİMLEME'deyse HAZIRLIK'a döner."""
        sp = getattr(self, "support_panel", None)
        if sp is not None and not self.tool_panel.isHidden() and sp.selected_indices():
            sp.clear_selection()
            return
        if not self.tool_panel.isHidden():
            self.tool_panel.hide()
            self._tool_panel_closed()
        elif not self.slice_view.isHidden():
            self._module_changed(0)

    def resizeEvent(self, e) -> None:  # kaplamaları konumlandır
        super().resizeEvent(e)
        self._place_overlays()

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self._place_overlays()

    def _place_overlays(self) -> None:
        r = self.view_host.rect()
        self.list_btn.move(12, 10)
        self.info.adjustSize()
        self.info.move(16, r.height() - self.info.height() - 14)
        top_of_info = self.info.y()
        if hasattr(self, "fit_btn"):
            self.fit_btn.adjustSize()
            self.fit_btn.move(16, self.info.y() - self.fit_btn.height() - 6)
            self.fit_btn.raise_()
            top_of_info = self.fit_btn.y()
        # paneller sol alttaki bilgi kaplamasının üstünde biter (yer çok azsa pencere boyunca), taşan kısım kayar
        avail = top_of_info - 18 - 8
        if avail < 180:
            avail = r.height() - 18 - 12
        self.obj_panel.move(44, 18)
        self.obj_panel.fit_to(avail)
        if hasattr(self, "tool_panel"):
            self.tool_panel.fit_to(avail)
            self.tool_panel.move(44 + (self.obj_panel.width() + 8 if self.obj_panel.isVisible() else 0), 18)
        if hasattr(self, "jobs"):
            self.jobs.place(r.width())
        self.plate_bar.adjustSize()
        self.plate_bar.move((r.width() - self.plate_bar.width()) // 2, r.height() - self.plate_bar.height() - 10)
        self.layer_slider.setGeometry(r.width() - 30, 110, 20, max(100, r.height() - 200))
        for w in (self.list_btn, self.obj_panel, self.info, self.plate_bar, self.layer_slider,
                  *([self.tool_panel] if hasattr(self, "tool_panel") else []),
                  *([self.jobs.line, self.jobs.pill] if hasattr(self, "jobs") else [])):
            w.raise_()
        if getattr(self, "viewport", None) is not None:
            self.viewport.place_overlays(r.width())   # görünüm küpü + ⌂ (sağ üst)

    # ------------------------------------------------------------ davranış
    def _module_changed(self, idx: int) -> None:
        """0: HAZIRLIK (3B + araçlar), 1: DİLİMLEME (katman önizleme + dışa aktar)."""
        slicing = idx == 1
        self.module_group.button(idx).setChecked(True)
        self.toolbar.setVisible(not slicing)
        self.view_host.setVisible(not slicing)
        self.slice_view.setVisible(slicing)
        if slicing:
            self.slice_view.load(block=not self.isVisible())  # görünür pencerede arka planda
            self.hint.setText("Kaydırıcı: katman seç · Sahneye dön: plakanın dilimi" if self.slice_view.goo_path else
                              "Kaydırıcı: katman seç · Dışa aktar: .goo (yazıcı) veya .zip (PNG katmanları)")
        else:
            self.hint.setText(HINTS["default"])

    def on_tool(self, key: str) -> None:
        if key == "file":
            self.open_files()
        elif key == "onplate":
            self.drop_selected_to_plate()
        elif key == "orient":
            self.auto_orient()
        elif key == "arrange":
            self.arrange_plate()
        elif key in ("move", "rotate", "scale", "repair", "support", "hollow", "hole", "label", "boolean",
                     "honeycomb", "measure", "prepare", "cut"):
            self.open_transform(key)
        elif key == "export":
            self.export_parts_dialog()
        elif key == "slice":
            self.slice_view.close_goo()             # Dilimle: açık .goo dosyası değil, sahne
            self._module_changed(1)
        elif key == "duplicate":
            self.duplicate_selected()
        else:
            self.hint.setText(f"“{dict((k, l) for k, l, _ in TOOLS)[key].replace(chr(10), ' ')}” henüz uygulanmadı — bkz. docs/PROGRESS.md")

    # ------------------------------------------------------------ seçim + dönüşüm paneli
    def _selected_ids(self) -> set[int]:
        return {it.data(Qt.UserRole) for it in self.obj_list.selectedItems()} if hasattr(self, "obj_list") else set()

    def selected_objects(self) -> list:
        """Listede seçili nesneler; seçim yoksa geçerli plakadaki tüm nesneler (Tango davranışı)."""
        objs = self.scene.on_plate(self.current_plate)
        ids = self._selected_ids()
        sel = [o for o in objs if o.id in ids]
        return sel or objs

    PANEL_TITLES = {"prepare": "Tek Tık Hazırla", "cut": "Kes", "repair": "Otomatik Onar", "support": "Destek Modülü", "hollow": "Boşalt", "history": "Geçmiş", "label": "Etiket", "boolean": "Boolean", "measure": "Ölç",
                    "honeycomb": "Petek (bal peteği dolgu)",
                    "hole": "Delik / Tuzak"}

    def _panel_for(self, mode: str | None):
        return self.panels.get(mode, self.transform_panel)

    def _selection_changed(self) -> None:
        if self.viewport:
            self.viewport.set_selected(self._selected_ids())
        if not self.tool_panel.isHidden():
            self._panel_for(self.active_tool).sync()

    def select_object(self, oid, add: bool = False) -> None:
        """3B'de tıklama: nesneyi seç (Ctrl ile ekle/çıkar); boşluğa tık seçimi temizler."""
        for i in range(self.obj_list.count()):
            it = self.obj_list.item(i)
            if it.data(Qt.UserRole) == oid:
                it.setSelected(not it.isSelected() if add else True)
            elif not add:
                it.setSelected(False)

    def _viewport_pick(self, oid) -> None:
        from PySide6.QtWidgets import QApplication
        o = next((x for x in self.scene.objects if x.id == oid), None)
        if o is not None and o.plate != self.current_plate:   # başka plakadaki nesne: önce o plaka etkin
            self.switch_plate(o.plate)
            self.select_object(oid)
            return
        self.select_object(oid, add=bool(QApplication.keyboardModifiers() & Qt.ControlModifier))

    def open_transform(self, mode: str) -> None:
        if self.active_tool == mode and not self.tool_panel.isHidden():
            self.tool_panel.hide()
            self._tool_panel_closed()
            return
        if mode != "measure":
            self._leave_measure()
        if mode != "support":
            self._leave_support_edit()
        self.active_tool = mode
        current = self._panel_for(mode)
        for p in self.panels.values():
            if p is not current:
                p.hide()
        current.show()
        self.tool_panel.title.setText(self.PANEL_TITLES.get(mode) or self._tf_titles[mode])
        if current is self.transform_panel or current is self.hollow_panel:
            current.set_mode(mode)
        else:
            current.sync()
        for k, b in self.tool_buttons.items():
            b.setCheckable(True)
            b.setChecked(k == mode)
        self.tool_panel.show()
        self._place_overlays()
        QTimer.singleShot(0, self._place_overlays)  # yeni kipin düzeni olay döngüsünden sonra ölçülür

    def _leave_measure(self) -> None:
        if self.active_tool == "measure":
            if self.viewport:
                self.viewport.stop_picking()
            self.measure_panel.reset()

    def _leave_support_edit(self) -> None:
        """Elle düzenleme açık kalırsa 3B'de tıklama nesne seçmez (yüzey noktası toplar): panel kapanınca bitir."""
        sp = getattr(self, "support_panel", None)
        if sp is not None:
            sp.edit_btn.setChecked(False)
            sp.region_btn.setChecked(False)

    def _tool_panel_closed(self) -> None:
        self._leave_measure()
        self._leave_support_edit()
        self.active_tool = None
        for b in self.tool_buttons.values():
            b.setChecked(False)

    # ------------------------------------------------------------ nesne listesi işlemleri
    def explicit_selection(self) -> list:
        """Yalnız listede gerçekten seçili nesneler (silme gibi yıkıcı işlemler için; boşsa boş)."""
        ids = self._selected_ids()
        return [o for o in self.scene.on_plate(self.current_plate) if o.id in ids]

    def delete_selected(self) -> int:
        objs = self.explicit_selection()
        if objs:
            self.history.push(RemoveObjects(self.scene, objs, "sil"))
            self.hint.setText(f"{len(objs)} nesne silindi (Ctrl+Z ile geri alınır)")
        return len(objs)

    def rename_object(self, o, name: str) -> None:
        name = name.strip()
        if name and name != o.name:
            self.history.push(SetAttribute([o], "name", [name], "yeniden adlandır"))

    def rename_dialog(self) -> None:
        from PySide6.QtWidgets import QInputDialog
        objs = self.explicit_selection()
        if len(objs) != 1:
            return
        name, ok = QInputDialog.getText(self, "Yeniden adlandır", "Ad:", text=objs[0].name)
        if ok:
            self.rename_object(objs[0], name)

    def toggle_visible(self) -> None:
        objs = self.explicit_selection()
        if objs:
            show = not all(o.visible for o in objs)
            self.history.push(SetAttribute(objs, "visible", [show] * len(objs), "göster" if show else "gizle"))

    def toggle_locked(self) -> None:
        """Kilit: kilitli nesne taşınmaz, döndürülmez, ölçeklenmez, yönlendirilmez, dizilmez (geri alınabilir)."""
        objs = self.explicit_selection()
        if objs:
            lock = not all(o.locked for o in objs)
            self.history.push(SetAttribute(objs, "locked", [lock] * len(objs), "kilitle" if lock else "kilidi aç"))

    def duplicate_selected(self) -> None:
        """Seçili nesneleri çoğaltır; seçim yoksa plakadaki son nesneyi."""
        objs = self.explicit_selection() or self.scene.on_plate(self.current_plate)[-1:]
        if not objs:
            return
        copies = [c for o in objs for c in A.duplicate(o, 1)]
        self.history.push(AddObjects(self.scene, copies, "çoğalt"))
        self.arrange_plate()

    def _select_item_at(self, pos) -> None:
        """Sağ tık: imlecin altındaki satır seçimde değilse yalnız o seçilir (dosya gezgini davranışı);
        seçimin içindeyse çoklu seçim korunur. Böylece menü hep tıklanan nesneye uygulanır."""
        it = self.obj_list.itemAt(pos)
        if it is not None and not it.isSelected():
            self.obj_list.clearSelection()
            it.setSelected(True)
            self.obj_list.setCurrentItem(it)

    def _build_object_menu(self, objs):
        from PySide6.QtWidgets import QMenu
        n = len(objs)
        cnt = f" ({n} nesne)" if n > 1 else ""
        m = QMenu(self)
        m.addAction("Yeniden adlandır\tF2", self.rename_dialog).setEnabled(n == 1)
        m.addAction(f"Çoğalt{cnt}\tCtrl+D", self.duplicate_selected)
        m.addAction(("Göster" if not all(o.visible for o in objs) else "Gizle") + cnt, self.toggle_visible)
        m.addAction(("Kilidi aç" if all(o.locked for o in objs) else "Kilitle") + cnt, self.toggle_locked)
        m.addSeparator()
        m.addAction(f"Sil{cnt}\tDel", self.delete_selected)
        return m

    def _object_menu(self, pos) -> None:
        self._select_item_at(pos)
        objs = self.explicit_selection()
        if objs:
            self._build_object_menu(objs).exec(self.obj_list.mapToGlobal(pos))

    def toggle_objects(self) -> None:
        self.obj_panel.setVisible(not self.obj_panel.isVisible())
        self._place_overlays()

    def add_plate(self) -> None:
        self.scene.plate_count += 1
        self._add_plate_tab(self.scene.plate_count - 1)
        self._place_overlays()
        self._sync_viewport()
        self.refresh()

    def open_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Aç", "", "Modeller, projeler ve dilimler "
                                                "(*.stl *.obj *.3mf *.ply *.hep *.vxp *.goo)")
        self.load_paths([Path(p) for p in paths])

    def load_paths(self, paths: list[Path]) -> None:
        goos = [p for p in paths if Path(p).suffix.lower() == ".goo"]
        if goos:                                    # dilim dosyası: sahneye eklenmez, DİLİMLEME'de gezilir
            self.slice_view.open_goo(goos[0])
            paths = [p for p in paths if Path(p).suffix.lower() != ".goo"]
            if not paths:
                return
        heps = [p for p in paths if Path(p).suffix.lower() == ".hep"]
        if heps:
            if not self.open_project(heps[0]):
                return
            paths = [p for p in paths if Path(p).suffix.lower() != ".hep"]
            if not paths:
                return
        warnings = []
        added = []
        vxps = [p for p in paths if Path(p).suffix.lower() == ".vxp"]
        paths = [p for p in paths if Path(p).suffix.lower() != ".vxp"]
        for v in vxps:
            try:
                added += self._import_vxp(v)
            except Exception as ex:  # noqa: BLE001
                warnings.append(f"{Path(v).name}: {ex}")
        from_files = []
        for p in paths:
            try:
                for res in mesh_io.load(p):
                    o = self.scene.add(res.name, res.mesh, plate=getattr(self, "current_plate", 0))
                    added.append(o)
                    from_files.append(o)
                    warnings += [f"{res.name}: {w}" for w in res.warnings]
            except Exception as ex:  # kullanıcıya göster, uygulamayı düşürme
                warnings.append(f"{p.name}: {ex}")
        if added:
            ids = {id(o) for o in added}  # scene.add zaten ekledi; komut geri alınabilirlik için kaydedilir
            self.scene.objects[:] = [o for o in self.scene.objects if id(o) not in ids]
            if from_files:
                # mevcut modeller yerinde kalır; yeniler boş yerlere, sığmayan diğer/yeni plakalara (Y2 spec)
                existing = list(self.scene.objects) + [o for o in added if id(o) not in {id(f) for f in from_files}]
                pl, count = A.place_new(from_files, existing, self.scene.plate_count, self.current_plate,
                                        self.printer.build_volume)
                for q in pl:
                    q.obj.matrix, q.obj.plate = q.matrix, q.plate
                self.scene.plate_count = max(self.scene.plate_count, count)
                self._ensure_plate_tabs()
                moved = sorted({q.plate + 1 for q in pl if q.plate != self.current_plate})
                if moved:
                    self.hint.setText(f"{len(from_files)} model yerleştirildi · plaka "
                                      + ", ".join(map(str, moved)) + " kullanıldı")
            self.history.push(AddObjects(self.scene, added, "içe aktar"))
        names = [Path(p) for p in (vxps or paths)]
        if names and self.project_name == "Adsız proje":
            self.project_name = names[0].stem
        if warnings:
            QMessageBox.warning(self, "Uyarı", "\n".join(warnings))
        self.refresh()

    def _import_vxp(self, path) -> list:
        """Tango projesi: her plaka ayrı sekmeye, modeller destekleriyle ve Tango'daki konumlarıyla gelir.
        Boş sahnede plaka 1'den, değilse mevcut plakaların arkasından başlar."""
        from ..core.formats.vxp import VxpProject
        from ..core.scene import SceneObject
        empty = not self.scene.objects
        base = 0 if empty else self.scene.plate_count
        objs = []
        with VxpProject(path) as v:
            for name, mesh, sup, idx in v.scene_items():
                objs.append(SceneObject(name, mesh, plate=base + idx, supports=sup))
        need = max(o.plate for o in objs) + 1 if objs else 0
        self.scene.plate_count = max(self.scene.plate_count, need)
        while self.scene.plate_count > len(self.plate_group.buttons()):
            self._add_plate_tab(len(self.plate_group.buttons()))
        return objs

    def drop_selected_to_plate(self) -> None:
        objs = [o for o in self.scene.on_plate(self.current_plate) if not o.locked]
        if objs:
            self.history.push(SetMatrices(objs, [T.rest_on_plate(o) for o in objs], "plakaya indir"))

    def switch_plate(self, idx: int) -> None:
        """Etkin plakayı değiştir (sekme, 3B'de plakaya/nesnesine tık); kamera oraya kayar."""
        self.current_plate = idx
        b = self.plate_group.button(idx)
        if b is not None and not b.isChecked():
            b.setChecked(True)
        if self.viewport and self.viewport.plate_count == self.scene.plate_count:
            self.viewport.set_active_plate(idx, animate=True)
        dirty = self.dirty
        self._history_changed()
        self.dirty = dirty   # plaka değiştirmek projeyi değiştirmez

    def arrange_plate(self, block: bool | None = None) -> bool:
        """Geçerli plakadaki nesneleri diz; sığmayanlar yeni plakalara taşar (geri alınabilir).

        Büyük parçalarda yerleşim saniyeler sürer: gerçek pencerede arka planda hesaplanır (pencere donmaz),
        sonuç nesneler bu arada değişmediyse tek geri-al adımıyla uygulanır. `block=None` → pencereye göre.
        Döner: iş başladı mı (sürerken ikinci istek ya da dizilecek nesne yoksa False)."""
        on = self.scene.on_plate(self.current_plate)
        objs = [o for o in on if not o.locked]
        if not objs:
            if on:
                self.hint.setText("Diz: plakadaki tüm nesneler kilitli — dizmek için kilidi açın (sağ tık)")
            return False
        ids = {id(o) for o in objs}
        fixed = [self._job_copy(o) for o in self.scene.objects if id(o) not in ids]
        partial = len(objs) < len(on)
        pc, cur, vol = self.scene.plate_count, self.current_plate, self.printer.build_volume

        def compute(clones):
            index = {id(c): i for i, c in enumerate(clones)}
            if partial:      # kilitliler yerinde kalır: serbestler çevrelerine yerleşir
                pl, _count = A.place_new(clones, fixed, pc, cur, vol, base_margin=2.5, nest_shapes=True)
                plates = [p.plate for p in pl]
            else:
                pl = A.nest(clones, vol, base_margin=2.5, first_plate=cur)   # gerçek şekle göre (Formware nest)
                # yeni plaka numaralarını mevcutların sonuna kaydır
                extra = sorted({p.plate for p in pl if p.plate != cur})
                remap = {p: pc + i for i, p in enumerate(extra)}
                plates = [remap.get(p.plate, p.plate) for p in pl]
            return [(index[id(p.obj)], p.matrix, q) for p, q in zip(pl, plates)]

        return self.run_job("Diz", objs, compute, lambda out: self._apply_arrange(objs, out), block=block)

    # ------------------------------------------------------------ uzun işler
    @staticmethod
    def _job_copy(o):
        """Arka plan iş parçacığı canlı nesneye dokunmasın (mesh paylaşılır: yerinde değiştirilmez)."""
        from ..core.scene import SceneObject
        return SceneObject(o.name, o.mesh, o.matrix.copy(), o.plate, o.visible, o.supports, o.anchors,
                           locked=o.locked, no_support=o.no_support, id=o.id)

    def run_job(self, title: str, objs: list, compute, apply, fail=None, block: bool | None = None) -> bool:
        """Saniyeler süren işi pencereyi dondurmadan yapar (Diz, Yönlendir, Boşalt, Onar…).

        `compute(kopyalar)` arka planda çalışır; `apply(sonuç)` arayüz iş parçacığında, yalnız nesneler bu arada
        değişmediyse. Hatada `fail(istisna)`. `block=None` → pencereye göre (testlerde eşzamanlı).
        Döner: iş başladı mı (bir iş sürerken False)."""
        if self._job is not None:
            self.hint.setText(f"Önce süren iş bitsin: {self._job['title']}")
            return False
        copies = [self._job_copy(o) for o in objs]
        job = {"title": title, "snap": [(o, c.matrix, o.mesh) for o, c in zip(objs, copies)], "apply": apply,
               "fail": fail, "token": None, "error": None, "result": None}
        self._job = job

        def work():
            try:
                job["result"] = compute(copies)
            except Exception as e:  # noqa: BLE001 — arayüzde göster
                import traceback
                traceback.print_exc()
                job["error"] = e

        if not self.background_jobs if block is None else block:
            work()
            self._finish_job(job)
            return True
        self.hint.setText(f"{title}: hesaplanıyor… ({len(objs)} model)")
        job["token"] = self.jobs.start(title)

        import threading
        threading.Thread(target=lambda: (work(), self._job_done.emit(job)), daemon=True).start()
        return True

    def _finish_job(self, job: dict) -> None:
        self._job = None
        title, e, token = job["title"], job["error"], job["token"]
        alive = {id(o) for o in self.scene.objects}
        if e is not None:
            text = f"{title} yapılamadı: {str(e) or type(e).__name__}"
        elif any(id(o) not in alive or o.mesh is not mesh or not np.allclose(o.matrix, m) for o, m, mesh in job["snap"]):
            text = f"{title}: nesneler bu arada değişti, sonuç uygulanmadı. Yeniden deneyin"
        else:
            if token is not None:
                self.jobs.finish(token)
            self.hint.setText(f"{title} bitti")
            job["apply"](job["result"])
            return
        if token is not None:
            self.jobs.finish(token, f"{title}: uygulanmadı")
        self.hint.setText(text)
        if e is not None and job["fail"]:
            job["fail"](e)

    def wait_job(self, timeout: float = 120.0) -> bool:
        """Testler için: arka plandaki iş bitene kadar olay döngüsünü çalıştır."""
        import time
        from PySide6.QtWidgets import QApplication
        t = time.time()
        while self._job is not None and time.time() - t < timeout:
            QApplication.processEvents()
            time.sleep(0.01)
        QApplication.processEvents()
        return self._job is None

    def _apply_arrange(self, objs, out) -> None:
        objs = [objs[i] for i, _, _ in out]
        plates = [q for _, _, q in out]
        self.history.push(SetPlacements(objs, [m for _, m, _ in out], plates, "diz"))
        while self.scene.plate_count < max(plates) + 1:
            self.scene.plate_count += 1
            cur = self.current_plate
            self._add_plate_tab(self.scene.plate_count - 1)
            self.plate_group.button(cur).setChecked(True)
            self.current_plate = cur
        moved = sum(1 for p in plates if p != self.current_plate)
        self.hint.setText(f"{len(objs)} model dizildi" + (f" · {moved} model yeni plakaya taşındı" if moved else ""))
        self._history_changed()

    def auto_orient(self) -> None:
        """Plakadaki her nesneyi en iyi puanlı yöne çevirir (geri alınabilir); ipucu satırında gerekçe."""
        from ..core.orient import candidates
        objs = [o for o in self.scene.on_plate(self.current_plate) if not o.locked]
        if not objs:
            self.hint.setText("Yönlendirilecek model yok (kilitliler atlanır)")
            return

        def compute(copies):
            new, notes = [], []
            for c in copies:
                best = candidates(c.world_mesh())[0]
                c.matrix = best.rotation @ c.matrix
                new.append(T.drop_to_plate(c))
                notes.append(f"{c.name}: {best.describe()}")
            return new, notes

        def apply(res):
            new, notes = res
            self.history.push(SetMatrices(objs, new, "otomatik yönlendir"))
            self.hint.setText(notes[0] if len(notes) == 1 else f"{len(notes)} model yönlendirildi — {notes[0]}")

        self.run_job("Yönlendir", objs, compute, apply)

    def undo(self) -> None:
        if not self.history.undo():
            self.hint.setText("Geri alınacak işlem yok")

    def redo(self) -> None:
        if not self.history.redo():
            self.hint.setText("Yinelenecek işlem yok")

    # ------------------------------------------------------------ proje
    def _apply_autosave_interval(self) -> None:
        m = self.settings.autosave_minutes
        if m > 0:
            self._autosave_timer.start(m * 60_000)
        else:
            self._autosave_timer.stop()

    def _remember_recent(self, path) -> None:
        from ..core import settings as S
        self.settings.add_recent(path)
        try:
            S.save(self.settings)
        except OSError:
            pass

    @staticmethod
    def guide_path() -> Path | None:
        """Kullanım kılavuzu: pakette _MEIPASS/docs, kaynaktan çalışırken depo kökü/docs."""
        import sys
        roots = [Path(getattr(sys, "_MEIPASS", "")), Path(__file__).resolve().parents[2]]
        for r in roots:
            f = r / "docs" / "KULLANIM.md"
            if f.is_file():
                return f
        return None

    def show_help(self):
        from PySide6.QtWidgets import QDialog, QTextBrowser, QVBoxLayout as _V
        dlg = QDialog(self)
        dlg.setWindowTitle("Hephaistos — Kullanım Kılavuzu")
        dlg.resize(820, 720)
        dlg.setStyleSheet(theme.QSS + f"QDialog {{ background:{theme.CHROME}; }}"
                          f"QTextBrowser {{ background:{theme.BG}; border:0; padding:12px; }}")
        tb = QTextBrowser()
        tb.setOpenExternalLinks(True)
        f = self.guide_path()
        tb.setMarkdown(f.read_text("utf-8") if f else "Kılavuz bulunamadı (docs/KULLANIM.md).")
        _V(dlg).addWidget(tb)
        dlg.show()
        self._help_dialog = dlg
        return dlg

    def open_settings(self) -> bool:
        from ..core import settings as S
        from .settings_dialog import SettingsDialog
        dlg = SettingsDialog(self, self.settings)
        if dlg.exec() != SettingsDialog.Accepted:
            return False
        self.settings = dlg.result_settings()
        S.save(self.settings)
        self._apply_autosave_interval()
        if dlg.open_path and Path(dlg.open_path).exists():
            self.open_project(dlg.open_path)
        return True

    def export_parts(self, path, supports: bool = True) -> int:
        """Seçili nesneleri (seçim yoksa plakadakileri) dünya koordinatında kaydeder.
        .3mf: her nesne ayrı gövde; diğerleri: tek birleşik mesh. Döner: kaydedilen nesne sayısı."""
        objs = [o for o in self.selected_objects() if o.visible]
        if not objs:
            return 0
        parts = []
        for o in objs:
            parts.append(o.world_mesh())
            if supports and o.supports is not None:
                parts.append(o.supports)
        mesh_io.save(parts if Path(path).suffix.lower() == ".3mf" else trimesh.util.concatenate(parts), path)
        self.hint.setText(f"{len(objs)} parça kaydedildi: {Path(path).name}")
        return len(objs)

    def export_parts_dialog(self) -> None:
        if not self.selected_objects():
            self.hint.setText("Dışa aktarılacak nesne yok")
            return
        fn, flt = QFileDialog.getSaveFileName(
            self, "Parçayı dışa aktar", f"{self.project_name}.stl",
            "STL — destekli (*.stl);;STL — yalnız model (*.stl);;3MF — destekli (*.3mf);;OBJ — destekli (*.obj)")
        if fn:
            self.export_parts(fn, supports="yalnız model" not in flt)

    def add_calibration_part(self):
        """Pozlama kalibrasyon parçasını geçerli plakaya ekler (geri alınabilir)."""
        from ..core.calibration import calibration_part, describe
        from ..core.scene import SceneObject
        mesh, feats = calibration_part()
        o = SceneObject("Kalibrasyon", mesh, plate=self.current_plate)
        self.history.push(AddObjects(self.scene, [o], "kalibrasyon parçası"))
        self.arrange_plate()
        self.hint.setText(describe(feats))
        return o

    def open_plate_settings(self) -> bool:
        from .plate_settings import PlateSettingsDialog
        dlg = PlateSettingsDialog(self, self.printer, self.resin)
        if dlg.exec() != PlateSettingsDialog.Accepted:
            return False
        self.apply_profiles(*dlg.result_profiles())
        if dlg.calibration_requested:
            self.add_calibration_part()
        return True

    def export_ladder_dialog(self, printer=None, resin=None) -> None:
        """Plaka Tanımları'ndan da çağrılır (pencere açık kalır; o an seçili yazıcı + reçineyle). Katman başına
        pozlamaya dayandığından önce firmware riski uyarısı ve onay (PER_LAYER_RISK)."""
        from PySide6.QtWidgets import QApplication, QFileDialog
        from ..core import profiles as P
        from .plate_settings import LadderDialog, confirm_per_layer_risk
        parent = QApplication.activeModalWidget() or self
        if not confirm_per_layer_risk(parent, "Pozlama merdiveni"):
            return
        dlg = LadderDialog(parent, resin or self.resin)
        if dlg.exec() != LadderDialog.Accepted:
            return
        printer = printer or self.printer
        ext = P.output_format(printer)
        filters = "ELEGOO GOO (*.goo)" if ext == "goo" else f"{printer['name']} (*.{ext}) — UVtools ile;;ELEGOO GOO (*.goo)"
        fn, _ = QFileDialog.getSaveFileName(self, "Pozlama merdivenini kaydet", f"pozlama_merdiveni.{ext}", filters)
        if fn:
            self.export_ladder(fn, printer=printer, resin=resin, exposures=dlg.exposures())

    def _on_ladder_done(self, msg: str) -> None:
        """Sonuç ipucu satırında kaybolmasın: bant tablosu ayrı (kipsiz) pencerede de gösterilir."""
        from PySide6.QtWidgets import QApplication
        self.hint.setText(msg)
        job, self._ladder_job = getattr(self, "_ladder_job", None), None
        if job is not None:
            self.jobs.finish(job, "Pozlama merdiveni yazıldı" if "bant 1" in msg else "Pozlama merdiveni yazılamadı")
        if msg.startswith("Pozlama merdiveni ") and "bant 1" in msg:
            # Plaka Tanımları açıksa onun önünde açılsın (ana pencereye bağlı kutu modal pencerenin arkasında kalıyordu)
            parent = QApplication.activeModalWidget() or self
            box = QMessageBox(QMessageBox.Information, "Pozlama merdiveni", msg.replace(" · ", "\n").replace(
                ": bant 1", ":\n\nbant 1").replace(" — ", "\n\n"), QMessageBox.Ok, parent)
            box.setModal(False)
            box.show()
            self._ladder_box = box

    def export_dimension_dialog(self, printer=None, resin=None) -> None:
        """Ölçü kalibrasyonu testini kaydet (telafisiz .goo + yanında ölçüm kılavuzu .txt)."""
        from PySide6.QtWidgets import QFileDialog
        fn, _ = QFileDialog.getSaveFileName(self, "Ölçü testini kaydet", "olcu_testi.goo", "ELEGOO GOO (*.goo)")
        if fn:
            self.export_dimension_test(fn, printer=printer, resin=resin)

    def export_connector_dialog(self, printer=None, resin=None) -> None:
        """Kes bağlantıları oturma testini kaydet (.goo + yanında kılavuz .txt)."""
        from PySide6.QtWidgets import QFileDialog
        fn, _ = QFileDialog.getSaveFileName(self, "Bağlantı testini kaydet", "baglanti_testi.goo", "ELEGOO GOO (*.goo)")
        if fn:
            self.export_connector_test(fn, printer=printer, resin=resin)

    def export_socket_dialog(self, printer=None, resin=None) -> None:
        """Yuva yönü testini kaydet (.goo + yanında kılavuz .txt)."""
        from PySide6.QtWidgets import QFileDialog
        fn, _ = QFileDialog.getSaveFileName(self, "Yuva yönü testini kaydet", "yuva_yonu_testi.goo",
                                            "ELEGOO GOO (*.goo)")
        if fn:
            self.export_socket_test(fn, printer=printer, resin=resin)

    def export_socket_test(self, path, block: bool = False, printer=None, resin=None) -> None:
        """Yuva yönü testi .goo + kılavuz .txt — arka planda."""
        from ..core import calibration as C
        self._export_test("Yuva yönü testi", path, block, printer, resin,
                          lambda p, pr, rs: C.export_socket_test(p, pr, resin=rs)[0], C.SOCKET_GUIDE)

    def _on_dim_done(self, msg: str) -> None:
        from PySide6.QtWidgets import QApplication
        title = getattr(self, "_test_title", "Ölçü testi")
        ok = not msg.startswith(f"{title} yazılamadı")
        self.hint.setText(msg.splitlines()[0])
        job, self._dim_job = getattr(self, "_dim_job", None), None
        if job is not None:
            self.jobs.finish(job, f"{title} yazıldı" if ok else f"{title} yazılamadı")
        if ok:
            box = QMessageBox(QMessageBox.Information, title, msg, QMessageBox.Ok,
                              QApplication.activeModalWidget() or self)
            box.setModal(False)
            box.show()
            self._dim_box = box

    def export_dimension_test(self, path, block: bool = False, printer=None, resin=None) -> None:
        """Ölçü testi .goo (telafiler kapalı) + ölçüm kılavuzu .txt — arka planda."""
        from ..core import calibration as C
        self._export_test("Ölçü testi", path, block, printer, resin,
                          lambda p, pr, rs: C.export_dimension_test(p, pr, rs)[0], C.DIM_GUIDE)

    def export_connector_test(self, path, block: bool = False, printer=None, resin=None) -> None:
        """Kes bağlantıları oturma testi .goo + kılavuz .txt — arka planda."""
        from ..core import calibration as C
        self._export_test("Bağlantı testi", path, block, printer, resin,
                          lambda p, pr, rs: C.export_connector_test(p, pr, resin=rs)[0], C.CONNECTOR_GUIDE)

    def _export_test(self, title, path, block, printer, resin, make, guide) -> None:
        from ..core import journal
        printer, resin = printer or self.printer, resin or self.resin
        self._test_title = title

        def work():
            try:
                p = Path(path).with_suffix(".goo")
                g = make(p, printer, resin)
                journal.record(p, title, printer, resin, g)
                p.with_suffix(".txt").write_text(f"{p.name} — {printer['name']} · {resin['name']}\n\n"
                                                 + guide + "\n", encoding="utf-8")
                msg = (f"{title} {p.name}: {g.params['total_layers']} katman, "
                       f"{g.params['total_volume'] / 1000:.1f} ml — kılavuz {p.with_suffix('.txt').name}"
                       "\n\n" + guide)
            except Exception as e:  # noqa: BLE001 — kullanıcıya göster
                msg = f"{title} yazılamadı: {e}"
            self._dim_done.emit(msg)

        self.hint.setText(f"{title} hazırlanıyor…")
        self._dim_job = self.jobs.start(title) if hasattr(self, "jobs") and not block else None
        if block:
            work()
        else:
            import threading
            threading.Thread(target=work, daemon=True).start()

    def export_ladder(self, path, block: bool = False, printer=None, resin=None, exposures=None) -> None:
        """Pozlama merdiveni (seçili yazıcı + reçine) — arka planda. Bant tablosu ipucu satırında, ayrı pencerede
        ve dosyanın yanında .txt olarak (baskıyı incelerken hangi bandın hangi pozlama olduğu elde kalsın)."""
        from ..core import calibration as C
        from ..core import journal
        printer, resin = printer or self.printer, resin or self.resin

        def work():
            try:
                p = Path(path)
                if p.suffix.lower() in ("", ".goo"):
                    p = p.with_suffix(".goo")
                    g, bands = C.export_ladder(p, printer, resin, exposures)
                else:
                    from ..core.formats import uvtools
                    g, bands = uvtools.via_goo(p, lambda goo: C.export_ladder(goo, printer, resin, exposures))
                journal.record(p, "Pozlama merdiveni", printer, resin, g)
                msg = (f"Pozlama merdiveni {p.name}: " + C.describe_ladder(bands) + " — bantlar alttan üste; "
                       "blok 10.00 mm'den genişse fazla, kanat/delik bozuksa az pozlama")
                try:
                    p.with_suffix(".txt").write_text(
                        f"{p.name} — {printer['name']} · {resin['name']}\n\n"
                        + "\n".join(C.describe_ladder(bands).split(" · "))
                        + "\n\nBantlar alttan üste. 10.00 mm blok kumpasla ölçülür: genişse fazla, kanat/delik "
                          "bozuksa az pozlama.\n", encoding="utf-8")
                except OSError:
                    pass
            except Exception as e:  # noqa: BLE001 — kullanıcıya göster
                msg = f"Pozlama merdiveni yazılamadı: {e}"
            self._ladder_done.emit(msg)

        self.hint.setText("Pozlama merdiveni hazırlanıyor…")
        self._ladder_job = self.jobs.start("Pozlama merdiveni") if hasattr(self, "jobs") and not block else None
        if block:
            work()
        else:
            import threading
            threading.Thread(target=work, daemon=True).start()

    def apply_profiles(self, printer: profiles.Printer, resin: profiles.Resin) -> None:
        changed_printer = printer["id"] != self.printer["id"]
        self.printer, self.resin = printer, resin
        self.scene.printer = printer
        if changed_printer and self.viewport:
            self.viewport.set_volume(printer.build_volume)
        self.dirty = True
        self.refresh()
        outside = [o for o in self.scene.objects if not self.scene.fits(o)]
        if outside:
            self.hint.setText(f"Uyarı: {len(outside)} nesne {printer['name']} baskı hacmine sığmıyor")

    show_overhangs = False
    overhang_angle = 45.0

    show_thin = False
    thin_mm = 0.4

    def overhang_faces(self, o, world=None):
        """Vurgulanacak üçgenler: çıkıntı görünümü (destek isteyen) ve/veya ince duvar görünümü (< thin_mm);
        ikisi de kapalıysa None."""
        if not (self.show_overhangs or self.show_thin):
            return None
        from ..core.analysis import overhang_mask, thin_faces
        world = o.world_mesh() if world is None else world
        mask = np.zeros(len(world.faces), bool)
        if self.show_overhangs:
            mask |= overhang_mask(world, self.overhang_angle)
        if self.show_thin:
            mask |= thin_faces(world, self.thin_mm)[0]
        return mask

    def set_thin_view(self, on: bool, min_mm: float | None = None) -> None:
        """İnce duvar görünümü (Onar paneli): eşikten ince yerler vurgu renginde."""
        self.show_thin = on
        if min_mm is not None:
            self.thin_mm = float(min_mm)
        if self.viewport:
            self.viewport.clear_objects()
        dirty = self.dirty
        self._history_changed()
        self.dirty = dirty

    def set_overhang_view(self, on: bool, angle: float | None = None) -> None:
        self.show_overhangs = on
        if angle is not None:
            self.overhang_angle = angle
        if self.viewport:
            self.viewport.clear_objects()
        dirty = self.dirty
        self._history_changed()
        self.dirty = dirty  # görünüm değişikliği projeyi değiştirmez

    def _project_extra(self) -> dict:
        return {"resin_data": {k: v for k, v in self.resin.data.items() if k != "user"}}

    def save_project(self, path: str | Path) -> None:
        P.save(self.scene, path, resin_id=self.resin.get("id", "normal"), extra=self._project_extra())
        self.project_path = Path(path)
        self._remember_recent(path)
        self.project_name = self.project_path.stem
        self.dirty = False
        P.clear_recovery()
        self.refresh()

    def save_project_dialog(self) -> None:
        path = self.project_path
        if path is None:
            fn, _ = QFileDialog.getSaveFileName(self, "Projeyi kaydet", f"{self.project_name}.hep", "Hephaistos projesi (*.hep)")
            if not fn:
                return
            path = Path(fn)
        try:
            self.save_project(path)
        except (ValueError, OSError) as e:
            from PySide6.QtWidgets import QMessageBox
            msg = f"Kaydedilemedi ({e}). Var olan dosya değiştirilmedi."
            self.hint.setText(msg)
            QMessageBox.warning(self, "Kayıt doğrulanamadı", msg)
            return
        self.hint.setText(f"Kaydedildi ve doğrulandı: {path}")

    def _ask_unsaved(self) -> str:
        """Kaydedilmemiş iş sorusu → "save" | "discard" | "cancel" (düğmeler Türkçe)."""
        box = QMessageBox(QMessageBox.Question, "Kaydedilmemiş değişiklikler",
                          f"“{self.project_name}” projesindeki değişiklikler kaydedilsin mi?", parent=self)
        save = box.addButton("Kaydet", QMessageBox.AcceptRole)
        drop = box.addButton("Kaydetme", QMessageBox.DestructiveRole)
        cancel = box.addButton("Vazgeç", QMessageBox.RejectRole)
        box.setDefaultButton(save)
        box.setEscapeButton(cancel)
        box.exec()
        return {save: "save", drop: "discard"}.get(box.clickedButton(), "cancel")

    def _confirm_discard(self) -> bool:
        """Sahne bırakılmadan önce: devam edilebilir mi? Görünmeyen pencerede (selftest, betik) sorulmaz."""
        if not (self.dirty and self.scene.objects and self.isVisible()):
            return True
        answer = self._ask_unsaved()
        if answer == "save":
            self.save_project_dialog()
            return not self.dirty                    # kayıt penceresi kapatıldıysa ya da kayıt başarısızsa kal
        if answer == "discard":
            self.dirty = False
            P.clear_recovery()
        return answer == "discard"

    def open_project(self, path: str | Path, recovered: bool = False) -> bool:
        """Projeyi açar; dosya okunamazsa ya da kullanıcı vazgeçerse sahneye dokunmadan False döner."""
        try:
            scene, doc = P.load(path)
        except Exception as ex:  # noqa: BLE001 — bozuk dosya: kullanıcıya göster
            QMessageBox.warning(self, "Proje açılamadı", f"{Path(path).name}: {ex}")
            return False
        if not recovered and not self._confirm_discard():
            return False
        self.scene = scene
        self.printer = scene.printer
        rd = (doc.get("extra") or {}).get("resin_data")
        try:
            self.resin = profiles.Resin(rd) if rd else profiles.resin(doc.get("resin", "normal"),
                                                                     printer=self.printer["id"])
        except ValueError:
            self.resin = profiles.resin()
        if self.viewport:
            self.viewport.set_volume(self.printer.build_volume)
        self.history = UndoStack(on_change=self._history_changed)
        self.current_plate = 0
        self._ensure_plate_tabs()
        self.project_path = None if recovered else Path(path)
        if not recovered:
            self._remember_recent(path)
        self.project_name = "Kurtarılan proje" if recovered else Path(path).stem
        if self.viewport:
            self.viewport.clear_objects()
        self._history_changed()
        self.dirty = recovered  # yeni açılan proje temiz; kurtarılan proje kaydedilmemiş sayılır
        return True

    def autosave(self) -> None:
        if self.dirty and self.scene.objects:
            try:
                P.save(self.scene, P.autosave_path(), resin_id=self.resin.get("id", "normal"),
                       extra=self._project_extra())
            except Exception:  # otomatik kayıt asla çalışmayı bozmamalı
                pass

    def closeEvent(self, e) -> None:
        if not self._confirm_discard():
            e.ignore()
            return
        if not self.dirty:
            P.clear_recovery()
        super().closeEvent(e)

    def _section_top(self) -> float:
        """Kesit kaydırıcısının üst ucu: görünür nesnelerin (destekler dahil) en yüksek noktası."""
        top = 0.0
        for o in self.scene.objects:
            if o.visible and len(o.mesh.vertices):
                top = max(top, float(o.world_bounds()[1][2]))
                if o.supports is not None and len(o.supports.vertices):
                    top = max(top, float(o.supports.bounds[1][2]))
        return top

    def _section_changed(self) -> None:
        """Sağdaki kaydırıcı → 3B kesit yüksekliği (Lychee kesit çubuğu / PreForm kesit aracı gibi)."""
        v = self.layer_slider.value()
        top = self._section_top()
        z = None if v >= self.layer_slider.maximum() or top <= 0 else top * v / self.layer_slider.maximum()
        changed = z != self.section_z
        self.section_z = z
        if self.viewport and changed:
            self.viewport.set_section(z)
        if changed and hasattr(self, "hint"):
            self.hint.setText(f"Kesit: z = {z:.2f} mm — üstü gizli · kaydırıcı en üstte kapanır" if z is not None
                              else HINTS["default"])

    # ------------------------------------------------------------ baskı uygunluk (U-A)
    def run_fit_checks(self, block: bool = False) -> None:
        """Etkin plakanın uygunluk denetimi arka planda; sonuç rozet + listede."""
        from ..core.printability import run_checks
        self._fit_gen += 1
        gen = self._fit_gen
        objs = [o for o in self.scene.on_plate(self.current_plate) if o.visible]
        fits = [self.scene.fits(o) for o in objs]
        sp = getattr(self, "support_panel", None)
        supported = [o for o in objs if o.supports is not None]
        islands = unverified = None
        if sp is not None and supported:
            ok = {id(o) for o in supported if sp.is_verified(o)}
            islands = sum(1 for x, _ in sp.islands if id(x) in ok)
            unverified = len(supported) - len(ok)
        fresh = self.slice_report_fresh
        report = fresh[1] if fresh is not None and fresh[0] == self.current_plate else None
        thin = self.thin_mm

        def work():
            try:
                res = run_checks(objs, fits, islands, report, thin_mm=thin, unverified=unverified or 0)
            except Exception as e:  # noqa: BLE001
                from ..core.printability import Check
                res = [Check("error", False, f"Denetim yapılamadı: {e}")]
            self._fit_done.emit(gen, res)

        if block:
            work()
        else:
            import threading
            threading.Thread(target=work, daemon=True).start()

    def _on_fit_done(self, gen: int, checks) -> None:
        if gen != self._fit_gen:
            return
        from ..core.printability import summary
        self.fit_checks = checks
        state, text = summary(checks)
        self.fit_btn.setText(f"● {text}")
        color = "#8fd19e" if state == "ok" else theme.ACCENT
        self.fit_btn.setStyleSheet(f"color:{color};")
        self._place_overlays()

    def show_fit_menu(self):
        """Rozet tıklanınca kontrol listesi; satır → ilgili araç."""
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        for c in self.fit_checks:
            mark = "✓" if c.ok else ("⚠" if c.ok is False else "·")
            a = m.addAction(f"{mark}  {c.text}")
            if c.tool:
                a.triggered.connect(lambda _=False, t=c.tool: self._fit_action(t))
        if not self.fit_checks:
            m.addAction("Plaka boş").setEnabled(False)
        m.popup(self.fit_btn.mapToGlobal(self.fit_btn.rect().bottomLeft()))
        return m

    def _fit_action(self, tool: str) -> None:
        if tool == "slice":
            self.slice_view.close_goo()
            self._module_changed(1)
        elif tool == "repair":
            self.on_tool("repair")
            self.repair_panel.thin_check.setChecked(True)
        else:
            self.on_tool(tool)

    def _history_changed(self) -> None:
        """Her komuttan sonra görünümü sahneyle eşitle."""
        self.dirty = True
        self.slice_report_fresh = None
        if hasattr(self, "hint") and self.hint.text().startswith("Ada:"):
            self.hint.setText(HINTS["default"])      # ada gezgini ipucu sonraki işlemde kalmasın
        if hasattr(self, "_fit_timer"):
            self._fit_timer.start()
        if getattr(self, "section_z", None) is not None:
            self._section_changed()      # model yüksekliği değişmiş olabilir: kesit oranı korunur
        self._sync_viewport()
        if hasattr(self, "title_buttons"):
            self.title_buttons["undo"].setEnabled(self.history.can_undo)
            self.title_buttons["redo"].setEnabled(self.history.can_redo)
        if hasattr(self, "info"):
            self.refresh()

    def _object_sig(self, o) -> tuple:
        """Görünümdeki çizimin geçerli olup olmadığını belirleyen imza (değişmeyen nesne yeniden yüklenmez)."""
        sup = o.supports
        return (id(o.mesh), hash(o.mesh.vertices), hash(o.mesh.faces), o.matrix.tobytes(), o.plate,
                None if sup is None else (id(sup), hash(sup.vertices)),
                None if o.no_support is None else o.no_support.tobytes(),
                (self.show_overhangs, self.overhang_angle) if self.show_overhangs else None,
                self.thin_mm if self.show_thin else None)

    def _sync_viewport(self) -> None:
        """Tüm plakalar yan yana (Y2): plaka sayısı/etkin plaka + yalnız değişen nesneleri yeniden çiz."""
        from ..core.supports.regions import patch, to_world
        vp = self.viewport
        if not vp:
            return
        if vp.plate_count != self.scene.plate_count:
            vp.set_plates(self.scene.plate_count, self.current_plate)
        elif vp.active_plate != self.current_plate:
            vp.set_active_plate(self.current_plate, animate=False)
        present = {o.id: o for o in self.scene.objects if o.visible}
        for oid in list(vp._actors):
            if oid not in present:
                vp.remove_object(oid)
        selected = self._selected_ids()
        for o in present.values():
            sig = self._object_sig(o)
            if vp.object_sig(o.id) != sig:
                wm = o.world_mesh()
                vp.set_object(o.id, wm, o.supports, overhang=self.overhang_faces(o, wm), selected=o.id in selected,
                              plate=o.plate, sig=sig, painted=patch(wm, to_world(o.no_support, o.matrix)))
        vp.set_selected(selected)

    def _ensure_plate_tabs(self) -> None:
        """Sekme sayısını sahnedeki plaka sayısına eşitler; etkin plaka korunur."""
        cur = self.current_plate
        for i in range(self.scene.plate_count, len(self.plate_group.buttons())):
            b = self.plate_group.button(i)
            self.plate_group.removeButton(b)
            self.plate_layout.removeWidget(b)
            b.hide()
            b.deleteLater()
        while self.scene.plate_count > len(self.plate_group.buttons()):
            self._add_plate_tab(len(self.plate_group.buttons()))
        self.plate_group.button(cur).setChecked(True)
        self.current_plate = cur

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        paths = [Path(u.toLocalFile()) for u in e.mimeData().urls()]
        self.load_paths([p for p in paths if p.suffix.lower() in (*mesh_io.SUPPORTED, ".hep", ".vxp", ".goo")])

    # ------------------------------------------------------------ bilgi
    def stats(self) -> dict:
        objs = self.scene.on_plate(self.current_plate)
        vol_mm3 = 0.0
        top = 0.0
        lo = hi = None
        for o in objs:
            # her geçmiş değişikliğinde çağrılır: dünya mesh'i kopyalanmaz (D.va plakasında 1.2 s → ms)
            vol_mm3 += abs(o.world_volume())
            if o.supports is not None:
                vol_mm3 += abs(o.supports.volume)
            b = o.world_bounds()
            lo = b[0] if lo is None else np.minimum(lo, b[0])
            hi = b[1] if hi is None else np.maximum(hi, b[1])
            top = max(top, b[1][2])
        lh = self.resin["layer_thickness_mm"]
        ml = vol_mm3 / 1000.0
        size = (hi - lo) if lo is not None else [0, 0, 0]
        return {
            "machine": self.printer["name"].replace("ELEGOO ", ""), "resin": self.resin["name"],
            "layers": max(0, math.ceil(top / lh - 0.5 - 1e-9)) if top else 0,  # slicer ile aynı
            "ml": ml, "g": ml * self.resin["density_g_ml"],
            "size": size, "thickness_um": lh * 1000, "objects": len(objs),
        }

    def refresh(self) -> None:
        self.title_label.setText(f"Hephaistos - [{self.project_name}]")
        s = self.stats()
        dur = format_duration(estimate_print(s["layers"], self.resin, self.printer)) if s["layers"] else "—"
        rows = [("Makine:", "", s["machine"]), ("Reçine:", "", s["resin"]), ("Baskı süresi:", "", dur),
                ("Kalınlık:", "", f"{s['thickness_um']:.0f} µm"), ("Katman:", "", str(s["layers"])),
                ("Hacim:", "", f"{s['ml']:.2f} ml"), ("Ağırlık:", "", f"{s['g']:.2f} g"),
                ("Boyut:", "X", f"{s['size'][0]:.2f} mm"), ("", "Y", f"{s['size'][1]:.2f} mm"),
                ("", "Z", f"{s['size'][2]:.2f} mm")]
        html = "<table cellspacing=0 cellpadding=1>" + "".join(
            f"<tr><td width=84>{a}</td><td width=14 style='color:{theme.MUTED}'>{b}</td>"
            f"<td align=right width=100>{c}</td></tr>" for a, b, c in rows) + "</table>"
        self.info.setText(html)
        keep = self._selected_ids()
        self.obj_list.blockSignals(True)
        self.obj_list.clear()
        for o in self.scene.on_plate(getattr(self, "current_plate", 0)):
            # kilit adın başında (uzun adların sonundaki etiket kesiliyordu); tam ad + durum ipucunda
            tags = ("" if o.visible else "  (gizli)") + ("  (kilitli)" if o.locked else "")
            it = QListWidgetItem(("🔒 " if o.locked else "") + o.name + ("" if o.visible else "  (gizli)"),
                                 self.obj_list)
            it.setToolTip(o.name + tags)
            it.setData(Qt.UserRole, o.id)
            if not o.visible:
                it.setForeground(QColor(theme.MUTED))
            it.setSelected(o.id in keep)
        self.obj_list.blockSignals(False)
        if getattr(self, "tool_panel", None) is not None and not self.tool_panel.isHidden():
            self._panel_for(self.active_tool).sync()
        self._place_overlays()
