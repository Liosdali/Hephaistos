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
    ("measure", "Ölç", "olc"),
    ("support", "Destek\nModülü", "destek"), ("slice", "Dilimle", "dilim"),
]
HINTS = {
    "file": "Model dosyası açın (STL, OBJ, 3MF) — dosyaları pencereye sürükleyip bırakabilirsiniz",
    "default": "Sol tık: döndür · Orta tık: kaydır · Tekerlek: yakınlaştır · 1/7 ön · 5 izometrik · 8 üst",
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
        self.body = QVBoxLayout()
        self.body.setContentsMargins(10, 0, 10, 0)
        lay.addLayout(self.body)


class MainWindow(QMainWindow):
    def __init__(self, use_3d: bool = True):
        super().__init__()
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
        self._build_shortcuts()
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
        logo = QLabel()
        logo.setFixedSize(16, 16)
        logo.setStyleSheet(f"background:{theme.LOGO}; border-radius:3px;")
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
        from .modeling_panels import BooleanPanel, LabelPanel, MeasurePanel
        self.repair_panel = RepairPanel(self)
        self.support_panel = SupportPanel(self)
        self.hollow_panel = HollowPanel(self)
        self.history_panel = HistoryPanel(self)
        self.label_panel = LabelPanel(self)
        self.boolean_panel = BooleanPanel(self)
        self.measure_panel = MeasurePanel(self)
        self.panels = {"move": self.transform_panel, "rotate": self.transform_panel, "scale": self.transform_panel,
                       "repair": self.repair_panel, "support": self.support_panel,
                       "hollow": self.hollow_panel, "hole": self.hollow_panel, "history": self.history_panel,
                       "label": self.label_panel, "boolean": self.boolean_panel, "honeycomb": self.hollow_panel,
                       "measure": self.measure_panel}
        for p in (self.repair_panel, self.support_panel, self.hollow_panel, self.history_panel, self.label_panel,
                  self.boolean_panel, self.measure_panel):
            self.tool_panel.body.addWidget(p)
            p.hide()
        self.tool_panel.closed.connect(self._tool_panel_closed)
        self.tool_panel.hide()
        self.active_tool: str | None = None

        self.info = QLabel(host, objectName="info")
        self.info.setTextFormat(Qt.RichText)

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
        self.layer_slider.setToolTip("Kesit yüksekliği")
        self.layer_slider.setRange(0, 1000)
        self.layer_slider.setValue(1000)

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
        for seq, fn in [(QKeySequence.Save, self.save_project_dialog), (QKeySequence.Open, self.open_files), (QKeySequence.Undo, self.undo),
                        (QKeySequence.Redo, self.redo), (QKeySequence("Ctrl+Y"), self.redo)]:
            a = QAction(self)
            a.setShortcut(seq)
            a.triggered.connect(fn)
            self.addAction(a)
        # araç kısayolları (metin kutuları harf tuşlarını önce kendileri alır, çakışmaz)
        self.tool_shortcuts = {"M": "move", "R": "rotate", "S": "scale", "H": "repair", "U": "support",
                               "B": "hollow", "O": "orient", "A": "arrange", "D": "measure",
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
        """Esc: açık aracı kapatır; DİLİMLEME'deyse HAZIRLIK'a döner."""
        if not self.tool_panel.isHidden():
            if getattr(self, "support_panel", None) and self.support_panel.edit_btn.isChecked():
                self.support_panel.edit_btn.setChecked(False)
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
        self.obj_panel.move(44, 18)
        self.obj_panel.adjustSize()
        if hasattr(self, "tool_panel"):
            self.tool_panel.layout().activate()
            self.tool_panel.resize(self.tool_panel.sizeHint())
            self.tool_panel.move(44 + (self.obj_panel.width() + 8 if self.obj_panel.isVisible() else 0), 18)
        self.info.adjustSize()
        self.info.move(16, r.height() - self.info.height() - 14)
        self.plate_bar.adjustSize()
        self.plate_bar.move((r.width() - self.plate_bar.width()) // 2, r.height() - self.plate_bar.height() - 10)
        self.layer_slider.setGeometry(r.width() - 30, 110, 20, max(100, r.height() - 200))
        for w in (self.list_btn, self.obj_panel, self.info, self.plate_bar, self.layer_slider,
                  *([self.tool_panel] if hasattr(self, "tool_panel") else [])):
            w.raise_()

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
            self.hint.setText("Kaydırıcı: katman seç · Dışa aktar: .goo (yazıcı) veya .zip (PNG katmanları)")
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
                     "honeycomb", "measure"):
            self.open_transform(key)
        elif key == "export":
            self.export_parts_dialog()
        elif key == "slice":
            self._module_changed(1)
        elif key == "duplicate":
            self.duplicate_last()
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

    PANEL_TITLES = {"repair": "Otomatik Onar", "support": "Destek Modülü", "hollow": "Boşalt", "history": "Geçmiş", "label": "Etiket", "boolean": "Boolean", "measure": "Ölç",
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
        self.select_object(oid, add=bool(QApplication.keyboardModifiers() & Qt.ControlModifier))

    def open_transform(self, mode: str) -> None:
        if self.active_tool == mode and not self.tool_panel.isHidden():
            self.tool_panel.hide()
            self._tool_panel_closed()
            return
        if mode != "measure":
            self._leave_measure()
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

    def _tool_panel_closed(self) -> None:
        self._leave_measure()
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

    def duplicate_selected(self) -> None:
        objs = self.explicit_selection()
        if not objs:
            return
        copies = [c for o in objs for c in A.duplicate(o, 1)]
        self.history.push(AddObjects(self.scene, copies, "çoğalt"))
        self.arrange_plate()

    def _object_menu(self, pos) -> None:
        from PySide6.QtWidgets import QMenu
        objs = self.explicit_selection()
        if not objs:
            return
        m = QMenu(self)
        m.addAction("Yeniden adlandır\tF2", self.rename_dialog).setEnabled(len(objs) == 1)
        m.addAction("Çoğalt\tCtrl+D", self.duplicate_selected)
        m.addAction("Göster" if not all(o.visible for o in objs) else "Gizle", self.toggle_visible)
        m.addSeparator()
        m.addAction("Sil\tDel", self.delete_selected)
        m.exec(self.obj_list.mapToGlobal(pos))

    def toggle_objects(self) -> None:
        self.obj_panel.setVisible(not self.obj_panel.isVisible())
        self._place_overlays()

    def add_plate(self) -> None:
        self.scene.plate_count += 1
        self._add_plate_tab(self.scene.plate_count - 1)
        self._place_overlays()
        self.refresh()

    def open_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Aç", "", "Modeller ve projeler (*.stl *.obj *.3mf *.ply *.hep *.vxp)")
        self.load_paths([Path(p) for p in paths])

    def load_paths(self, paths: list[Path]) -> None:
        heps = [p for p in paths if Path(p).suffix.lower() == ".hep"]
        if heps:
            self.open_project(heps[0])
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
        for p in paths:
            try:
                for res in mesh_io.load(p):
                    added.append(self.scene.add(res.name, res.mesh, plate=getattr(self, "current_plate", 0)))
                    warnings += [f"{res.name}: {w}" for w in res.warnings]
            except Exception as ex:  # kullanıcıya göster, uygulamayı düşürme
                warnings.append(f"{p.name}: {ex}")
        if added:
            for o in added:  # scene.add zaten ekledi; komut geri alınabilirlik için kaydedilir
                if o in self.scene.objects:
                    self.scene.objects.remove(o)
            self.history.push(AddObjects(self.scene, added, "içe aktar"))
            if not vxps and A.overlaps(self.scene.on_plate(self.current_plate)):  # Tango yerleşimini bozma
                self.arrange_plate()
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
        objs = self.scene.on_plate(self.current_plate)
        if objs:
            self.history.push(SetMatrices(objs, [T.drop_to_plate(o) for o in objs], "plakaya indir"))

    def switch_plate(self, idx: int) -> None:
        self.current_plate = idx
        self._history_changed()

    def arrange_plate(self) -> None:
        """Geçerli plakadaki nesneleri diz; sığmayanlar yeni plakalara taşar (geri alınabilir)."""
        objs = self.scene.on_plate(self.current_plate)
        if not objs:
            return
        pl = A.arrange(objs, self.printer.build_volume, base_margin=2.5, first_plate=self.current_plate)
        # yeni plaka numaralarını mevcutların sonuna kaydır
        extra = sorted({p.plate for p in pl if p.plate != self.current_plate})
        remap = {p: self.scene.plate_count + i for i, p in enumerate(extra)}
        plates = [remap.get(p.plate, p.plate) for p in pl]
        self.history.push(SetPlacements([p.obj for p in pl], [p.matrix for p in pl], plates, "diz"))
        while self.scene.plate_count < max(plates) + 1:
            self.scene.plate_count += 1
            cur = self.current_plate
            self._add_plate_tab(self.scene.plate_count - 1)
            self.plate_group.button(cur).setChecked(True)
            self.current_plate = cur
        moved = sum(1 for p in plates if p != self.current_plate)
        self.hint.setText(f"{len(pl)} model dizildi" + (f" · {moved} model yeni plakaya taşındı" if moved else ""))
        self._history_changed()

    def duplicate_last(self) -> None:
        objs = self.scene.on_plate(self.current_plate)
        if not objs:
            return
        copies = A.duplicate(objs[-1], 1)
        self.history.push(AddObjects(self.scene, copies, "çoğalt"))
        self.arrange_plate()

    def auto_orient(self) -> None:
        """Plakadaki her nesneyi en iyi puanlı yöne çevirir (geri alınabilir); ipucu satırında gerekçe."""
        from ..core.orient import candidates
        objs = self.scene.on_plate(self.current_plate)
        if not objs:
            self.hint.setText("Yönlendirilecek model yok")
            return
        new, notes = [], []
        for o in objs:
            best = candidates(o.world_mesh())[0]
            tmp_matrix = best.rotation @ o.matrix
            from ..core.scene import SceneObject
            tmp = SceneObject(o.name, o.mesh, tmp_matrix)
            new.append(T.drop_to_plate(tmp))
            notes.append(f"{o.name}: {best.describe()}")
        self.history.push(SetMatrices(objs, new, "otomatik yönlendir"))
        self.hint.setText(notes[0] if len(notes) == 1 else f"{len(notes)} model yönlendirildi — {notes[0]}")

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

    def overhang_faces(self, o, world=None):
        """Çıkıntı görünümü açıksa nesnenin destek isteyen üçgenleri (dünya konumunda), değilse None."""
        if not self.show_overhangs:
            return None
        from ..core.analysis import overhang_mask
        world = o.world_mesh() if world is None else world
        return overhang_mask(world, self.overhang_angle)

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
        self.save_project(path)
        self.hint.setText(f"Kaydedildi: {path}")

    def open_project(self, path: str | Path, recovered: bool = False) -> None:
        scene, doc = P.load(path)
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
        while self.scene.plate_count > len(self.plate_group.buttons()):
            self._add_plate_tab(len(self.plate_group.buttons()))
        self.current_plate = 0
        self.plate_group.button(0).setChecked(True)
        self.project_path = None if recovered else Path(path)
        if not recovered:
            self._remember_recent(path)
        self.project_name = "Kurtarılan proje" if recovered else Path(path).stem
        if self.viewport:
            self.viewport.clear_objects()
        self._history_changed()
        self.dirty = recovered  # yeni açılan proje temiz; kurtarılan proje kaydedilmemiş sayılır

    def autosave(self) -> None:
        if self.dirty and self.scene.objects:
            try:
                P.save(self.scene, P.autosave_path(), resin_id=self.resin.get("id", "normal"),
                       extra=self._project_extra())
            except Exception:  # otomatik kayıt asla çalışmayı bozmamalı
                pass

    def closeEvent(self, e) -> None:
        if not self.dirty:
            P.clear_recovery()
        super().closeEvent(e)

    def _history_changed(self) -> None:
        """Her komuttan sonra görünümü sahneyle eşitle."""
        self.dirty = True
        if self.viewport:
            present = {o.id for o in self.scene.objects if o.plate == self.current_plate and o.visible}
            for oid in list(self.viewport._actors):
                if oid not in present:
                    self.viewport.remove_object(oid)
            for o in self.scene.objects:
                if o.plate == self.current_plate and o.visible:
                    wm = o.world_mesh()
                    self.viewport.set_object(o.id, wm, o.supports, overhang=self.overhang_faces(o, wm),
                                             selected=o.id in self._selected_ids())
        if hasattr(self, "title_buttons"):
            self.title_buttons["undo"].setEnabled(self.history.can_undo)
            self.title_buttons["redo"].setEnabled(self.history.can_redo)
        if hasattr(self, "info"):
            self.refresh()

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        paths = [Path(u.toLocalFile()) for u in e.mimeData().urls()]
        self.load_paths([p for p in paths if p.suffix.lower() in mesh_io.SUPPORTED])

    # ------------------------------------------------------------ bilgi
    def stats(self) -> dict:
        objs = self.scene.on_plate(self.current_plate)
        vol_mm3 = 0.0
        top = 0.0
        lo = hi = None
        for o in objs:
            m = o.world_mesh()
            vol_mm3 += abs(m.volume) if m.is_watertight else abs(m.volume)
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
            it = QListWidgetItem(o.name if o.visible else f"{o.name}  (gizli)", self.obj_list)
            it.setData(Qt.UserRole, o.id)
            if not o.visible:
                it.setForeground(QColor(theme.MUTED))
            it.setSelected(o.id in keep)
        self.obj_list.blockSignals(False)
        if getattr(self, "tool_panel", None) is not None and not self.tool_panel.isHidden():
            self._panel_for(self.active_tool).sync()
        self._place_overlays()
