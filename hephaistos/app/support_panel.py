"""Destek Modülü paneli (Tango 'Support Module' düzeni: biçim seçimi + temel parametreler + tek düğme).

Biçim: Çubuk / Ağaç. Parametreler: ankraj aralığı, kritik açı, uç genişliği, gövde genişliği, Z kaldırma,
taban (izdüşüm / dışbükey / yok) ve kalınlığı. "Otomatik Destek" seçili nesnelere uygular (tek geri-al
adımı); "Desteği kaldır" modeli plakaya geri indirir. Varsayılanlar kullanıcının başarılı Tango baskılarına
kalibre (docs/DEVLOG 4.4).
"""
from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

import numpy as np
import trimesh
import trimesh.transformations as tf
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QPushButton,
    QRadioButton, QVBoxLayout, QWidget,
)

from ..core import transform as T
from ..core.commands import SetAttribute, SetSupports
from ..core.supports.base import BaseSettings, SupportSettings, auto_support
from ..core.supports import regions as RG
from ..core.supports.geometry import BarSettings
from ..core.supports.points import AnchorSettings, Anchors, _snap, add_anchor, remove_near
from . import theme

if TYPE_CHECKING:
    from .main_window import MainWindow

from ..core.supports.points import transform_anchors  # noqa: E402,F401 — çekirdeğe taşındı (19.5)


BASES = [("projected", "İzdüşüm"), ("convex", "Dışbükey"), ("none", "Yok")]
ARRAY_SHAPES = [("single", "Dizi: tek nokta"), ("line", "Dizi: çizgi (2 tık)"), ("arc", "Dizi: yay (3 tık)"),
                ("circle", "Dizi: çember (3 tık)")]
FEET_LINKS = [("none", "Yok"), ("minimal", "En kısa ağ"), ("grid", "Üçgen ağ")]


class _Stopped(Exception):
    """Otomatik destek kullanıcı tarafından durduruldu."""


def _spin(lo, hi, val, dec, suffix):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setValue(val)
    s.setSuffix(suffix)
    s.setFixedWidth(104)          # 86 px'te birim kesiliyordu ("2,00 r")
    return s


class SupportPanel(QWidget):
    _progress = Signal(int, int, int)                    # nesil, nesne, nesne sayısı
    _done = Signal(int, object, object, float, str)      # nesil, işler, sonuçlar, süre, hata
    _edit_done = Signal(int, object, object, str)        # nesil, iş, sonuç, hata

    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self._busy = False
        self._gen = 0
        self._edits: list = []
        self.done_stats: dict | None = None
        # destek seçimi (onaylı tasarım A): seçim hangi temas noktası kümesine aitse ona bağlı (küme değişince düşer)
        self._sel: set[int] = set()
        self._sel_ref = None
        self._sel_oid = None
        # destek yolları (tıklanan desteği bulmak / vurgulamak için): id(nesne) → (zayıf başvuru temas noktaları,
        # [(yerel temas noktası, yerel çoklu çizgi)]); yol bilinmeyen destek için temas noktasından dikey çizgi
        self._paths: dict[int, tuple] = {}
        self._edit_obj = None                    # 3B'de tıklanarak seçilen düzenleme hedefi (yoksa ilk uygun)
        self._cancel_ev: threading.Event | None = None
        self._job = None                         # yükleniyor şeridindeki iş
        self._progress.connect(self._on_progress)
        self._done.connect(self._on_done)
        self._edit_done.connect(self._on_edit_done)
        a, b, base = AnchorSettings(), BarSettings(), BaseSettings()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        script_row = QHBoxLayout()
        self.script = QComboBox()
        self.script.setToolTip("Destek betiği: aşağıdaki değerleri tek seçimde doldurur (Tango 'Run Support Script')")
        self.script_save = QPushButton("Kaydet")
        self.script_save.setToolTip("Aşağıdaki değerleri yeni destek betiği olarak kaydet")
        self.script_save.clicked.connect(self.save_preset_dialog)
        script_row.addWidget(QLabel("Betik"))
        script_row.addWidget(self.script, 1)
        script_row.addWidget(self.script_save)
        lay.addLayout(script_row)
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
        self.base_kind.setFixedWidth(104)
        for key, text in BASES:
            self.base_kind.addItem(text, key)
        self.base_thick = _spin(0.2, 3.0, base.thickness, 2, " mm")
        self.feet_link = QComboBox()
        self.feet_link.setFixedWidth(104)
        for key, text in FEET_LINKS:
            self.feet_link.addItem(text, key)
        self.feet_link.setToolTip("Taban Yok iken çubuk ayaklarını plakada raylarla bağlar: En kısa ağ (az reçine) / "
                                  "Üçgen ağ (rijit). 12 mm'den uzun ray atılır (Formware feet connector).")
        self.flat_factor = _spin(0.3, 1.0, a.critical_spacing_factor, 2, " ×")
        self.flat_factor.setToolTip(f"Neredeyse düz tavanlarda (yataydan < {a.critical_flat_angle:.0f}°) ankraj aralığı "
                                    "bu çarpanla küçülür → daha sık destek. 1 = ayrım yok.")
        for label, w in [("Ankraj aralığı", self.spacing), ("Tavan sıklığı", self.flat_factor),
                         ("Kritik açı", self.angle), ("Uç genişliği", self.tip),
                         ("Gövde genişliği", self.body), ("Z kaldırma", self.lift), ("Taban", self.base_kind),
                         ("Taban kalınlığı", self.base_thick), ("Ayak bağlantısı", self.feet_link)]:
            form.addRow(label, w)
        lay.addLayout(form)
        self.braces = QCheckBox("Çapraz bağlantı (≥ 10 mm uzun çubuklar)")
        self.braces.setToolTip("Uzun dikey çubukları komşularına zikzak çaprazla bağlar; ayrılma sırasında eğilme ve "
                               "kopmayı azaltır (Lychee bracing)")
        lay.addWidget(self.braces)
        self.lattice = QCheckBox("Kafes (tüm gövdeler sık bağlı)")
        self.lattice.setToolTip("≥ 3 mm dikey gövdeleri 6 mm içindeki komşularına (gövde başına en çok 4) zikzakla "
                                "bağlar; büyük düz parçalarda rijit iskele (Formware Lattice). Reçine tüketimi artar.")
        lay.addWidget(self.lattice)
        self.creases = QCheckBox("Keskin alt kenarlar (bıçak sırtı)")
        self.creases.setChecked(a.creases)
        self.creases.setToolTip("Yan yüzleri dik olduğu için çıkıntı sayılmayan, aşağı bakan keskin sırtlar boyunca "
                                "destek ekler (Formware 'crease')")
        lay.addWidget(self.creases)
        self.link_copies = QCheckBox("Elle düzenlemeyi kopyalara da uygula")
        self.link_copies.setToolTip("Çoğaltılmış (aynı modeli paylaşan, aynı yönde) nesnelere aynı destek ötelenerek "
                                    "uygulanır; onların kendi desteğinin üzerine yazar (Formware linked copy)")
        lay.addWidget(self.link_copies)
        self.all_plates = QCheckBox("Tüm plakalardaki nesneler (toplu destek)")
        self.all_plates.setToolTip("Otomatik Destek seçim yerine tüm plakalardaki görünür nesnelere uygulanır")
        self.all_plates.toggled.connect(lambda _on: self.sync())
        lay.addWidget(self.all_plates)
        self.show_oh = QCheckBox("Çıkıntıları göster (kritik açıya göre)")
        self.show_oh.toggled.connect(lambda on: self.win.set_overhang_view(on, self.angle.value()))
        self.angle.valueChanged.connect(lambda v: self.show_oh.isChecked() and self.win.set_overhang_view(True, v))
        lay.addWidget(self.show_oh)
        self._build_region_ui(lay)
        self.run_btn = QPushButton("Otomatik Destek", objectName="accent")
        self.run_btn.clicked.connect(self.run_async)
        self.clear_btn = QPushButton("Desteği kaldır")
        self.clear_btn.clicked.connect(self.clear)
        self.edit_btn = QPushButton("Elle düzenle")
        self.edit_btn.setCheckable(True)
        self.edit_btn.setToolTip("Açıkken: modele tıkla → temas noktası ekle · Shift+tık → yakındaki noktayı sil")
        self.edit_btn.toggled.connect(self._edit_toggled)
        lay.addWidget(self.run_btn)
        lay.addWidget(self.edit_btn)
        self._build_select_ui(lay)
        lay.addWidget(self.clear_btn)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.RichText)
        self.info.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        lay.addWidget(self.info)
        # ada gezgini (Lychee Island Detector / CHITUBOX ada konumları): kalan desteksiz adalar → tıkla, git, ekle
        from PySide6.QtWidgets import QListWidget
        self.islands: list[tuple] = []          # (nesne, Island) — z artan
        # adaları hesaplanmış nesneler: id(nesne) → zayıf başvuru (temas noktaları). Destek yeniden üretilince
        # temas noktası nesnesi değişir → eski doğrulama geçersiz (rozet "doğrulanmadı" der)
        self._verified: dict[int, object] = {}
        self.island_list = QListWidget()
        self.island_list.setMinimumHeight(96)      # en az ~5 satır görünsün
        self.island_list.setMaximumHeight(150)
        self.island_list.setToolTip("Kalan desteksiz ada: tıkla → kamera adaya gider")
        self.island_list.currentRowChanged.connect(self.focus_island)
        self.island_add = QPushButton("Buraya destek ekle")
        self.island_add.setToolTip("Seçili adanın üzerine temas noktası ekler (elle düzenlemeyle aynı, geri alınabilir)")
        self.island_add.clicked.connect(lambda: self.support_island(self.island_list.currentRow()))
        lay.addWidget(self.island_list)
        lay.addWidget(self.island_add)
        self.island_list.hide()
        self.island_add.hide()
        self._last = ""
        self.reload_presets("tango")
        self.script.activated.connect(lambda _i: self.apply_preset(self.script.currentData()))

    # ------------------------------------------------------------ betikler (ön ayarlar)
    def reload_presets(self, select: str | None = None) -> None:
        from ..core.supports import presets as P
        cur = select or self.script.currentData()
        self.script.blockSignals(True)
        self.script.clear()
        for p in P.presets():
            self.script.addItem(p["name"] + ("  ·  kullanıcı" if p.get("user") else ""), p["id"])
        self.script.setCurrentIndex(max(0, self.script.findData(cur)))
        self.script.blockSignals(False)

    def preset_values(self) -> dict:
        return {"style": self.style_group.checkedButton().property("style"), "spacing": self.spacing.value(),
                "critical_angle": self.angle.value(), "tip_top_width": self.tip.value(),
                "body_width": self.body.value(), "z_lift": self.lift.value(),
                "base_kind": self.base_kind.currentData(), "base_thickness": self.base_thick.value(), "feet_connect": self.feet_link.currentData(),
                "braces": self.braces.isChecked(), "lattice": self.lattice.isChecked(), "creases": self.creases.isChecked(),
                "critical_spacing_factor": self.flat_factor.value()}

    def apply_preset(self, pid: str) -> None:
        from ..core.supports import presets as P
        d = P.get(pid)
        for b in self.style_group.buttons():
            b.setChecked(b.property("style") == d["style"])
        self.spacing.setValue(d["spacing"])
        self.angle.setValue(d["critical_angle"])
        self.tip.setValue(d["tip_top_width"])
        self.body.setValue(d["body_width"])
        self.lift.setValue(d["z_lift"])
        self.base_kind.setCurrentIndex(max(0, self.base_kind.findData(d["base_kind"])))
        self.base_thick.setValue(d["base_thickness"])
        self.braces.setChecked(bool(d.get("braces", False)))
        self.lattice.setChecked(bool(d.get("lattice", False)))
        self.feet_link.setCurrentIndex(max(0, self.feet_link.findData(d.get("feet_connect", "none"))))
        self.creases.setChecked(bool(d.get("creases", AnchorSettings.creases)))
        self.flat_factor.setValue(float(d.get("critical_spacing_factor", AnchorSettings.critical_spacing_factor)))
        self.script.setCurrentIndex(max(0, self.script.findData(pid)))

    def save_preset(self, name: str) -> str:
        """Geçerli değerleri kullanıcı betiği olarak kaydeder; id adından türetilir. Dönüş: id."""
        import re
        from ..core.supports import presets as P
        pid = "u_" + (re.sub(r"[^a-z0-9_-]+", "_", name.lower()).strip("_")[:38] or "betik")
        P.save_user(dict(self.preset_values(), id=pid, name=name))
        self.reload_presets(pid)
        return pid

    def save_preset_dialog(self) -> None:
        from PySide6.QtWidgets import QInputDialog, QMessageBox
        name, ok = QInputDialog.getText(self, "Destek betiğini kaydet", "Betik adı (ör. Büst · orta):")
        if ok and name.strip():
            try:
                self.save_preset(name.strip())
            except ValueError as e:
                QMessageBox.warning(self, "Kaydedilemedi", str(e))

    def objects(self):
        if self.all_plates.isChecked():         # toplu destek (CHITUBOX Batch Support): tüm plakalar
            return [o for o in self.win.scene.objects if o.visible]
        return self.win.selected_objects()

    def settings(self) -> SupportSettings:
        style = self.style_group.checkedButton().property("style")
        return SupportSettings(
            z_lift=self.lift.value(), style=style,
            anchors=AnchorSettings(spacing=self.spacing.value(), critical_angle=self.angle.value(),
                                   creases=self.creases.isChecked(),
                                   critical_spacing_factor=self.flat_factor.value()),
            bars=BarSettings(tip_top_width=self.tip.value(), body_width=self.body.value(),
                             braces=self.braces.isChecked(), lattice=self.lattice.isChecked()),
            base=BaseSettings(kind=self.base_kind.currentData(), thickness=self.base_thick.value(),
                              feet_connect=self.feet_link.currentData()))

    def sync(self) -> None:
        if self._busy:  # hesaplama sürerken düğmeler kapalı, ilerleme metni korunur
            return
        objs = self.objects()
        self.setEnabled(bool(objs))
        n = sum(o.supports is not None for o in objs)
        self.clear_btn.setEnabled(n > 0)
        self.edit_btn.setEnabled(any(o.anchors is not None for o in objs))
        if not self.edit_btn.isEnabled() and self.edit_btn.isChecked():
            self.edit_btn.setChecked(False)
        n_reg = sum(o.no_support is not None for o in objs)
        self.region_clear.setEnabled(n_reg > 0)
        state = (f"{len(objs)} nesne seçili, {n} tanesi destekli" if objs else "Nesne yok") \
            + (f" · {n_reg} nesnede desteksiz bölge" if n_reg else "")
        self.info.setText(state + (f"<br>{self._last}" if self._last else ""))
        if hasattr(self, "target_label"):     # seçim kartı, hedef etiketi, temas noktaları hep güncel (#7, #9)
            self._update_target_label()
            if self.edit_btn.isChecked():
                self._show_anchor_points()
            self._refresh_selection()

    # ------------------------------------------------------------ otomatik destek
    def _snapshot(self, objs) -> list[tuple]:
        """Ana iş parçacığında: her nesnenin desteksiz, plakaya oturmuş dünya mesh'i (iş parçacığına verilir)."""
        jobs = []
        for o in objs:
            # desteksiz, plakaya oturmuş hâli temel alınır (yeniden desteklemede eski kaldırma birikmesin)
            base_m = T.drop_to_plate(o)
            keep, o.matrix = o.matrix, base_m
            world = o.world_mesh()
            o.matrix = keep
            jobs.append((o, np.array(o.matrix, float), base_m, world))
        return jobs

    @staticmethod
    def _compute(jobs: list[tuple], s: SupportSettings, progress=None, cancel=None) -> list[dict]:
        """Ağır kısım (arayüze dokunmaz): destek üretimi + kalan ada doğrulaması. `cancel` ayarlanırsa nesneler
        arasında durur (_Stopped) — sonuç uygulanmaz, sahne değişmez."""
        from ..core.supports.base import verify_support
        out = []
        for k, (o, _, base_m, world) in enumerate(jobs):
            if cancel is not None and cancel.is_set():
                raise _Stopped()
            if progress is not None:
                progress(k, len(jobs))
            so = RG.exclude(s, o.no_support, base_m, world)
            lifted, res = auto_support(world, so)
            new_m = tf.translation_matrix((0, 0, res.lift)) @ base_m
            sup = res.mesh()
            if sup is not None:  # bilgi paneli hacmi ana iş parçacığında hesaplamasın (önbelleğe alınır)
                _ = sup.volume, sup.bounds
            isl = (res.islands if res.islands is not None        # üretim zaten doğruladı
                   else verify_support(lifted, sup) if sup is not None else [])
            out.append({"matrix": new_m, "mesh": sup, "paths": SupportPanel._local_paths(res, new_m),
                        "anchors": transform_anchors(res.anchors, np.linalg.inv(new_m)),
                        "n_anchors": len(res.anchors), "n_bars": len(res.structure.bars),
                        "islands": isl, "in_region": RG.count_inside(isl, so)})
        return out

    def _apply_results(self, jobs, results, seconds: float) -> dict:
        objs, mats, sups, ancs, isl, stale = [], [], [], [], [], 0
        alive = {id(o) for o in self.win.scene.objects}
        for (o, matrix_then, _, _), r in zip(jobs, results):
            # hesaplama sürerken silinen ya da taşınan nesneye eski sonucu uygulama
            if id(o) not in alive or not np.allclose(o.matrix, matrix_then):
                stale += 1
                continue
            objs.append(o)
            mats.append(r["matrix"])
            sups.append(r["mesh"])
            ancs.append(r["anchors"])
            isl += r["islands"]
            self._set_islands(o, r["islands"], anchors=r["anchors"])
            self._store_paths(o, r["anchors"], r.get("paths"))
        if objs:
            self.win.history.push(SetSupports(objs, mats, sups, "otomatik destek", new_anchors=ancs))
        anchors = sum(r["n_anchors"] for r in results)
        bars = sum(r["n_bars"] for r in results)
        isl.sort(key=lambda i: i.z)
        marked = sum(r.get("in_region", 0) for r in results)
        stats = {"anchors": anchors, "bars": bars, "seconds": seconds, "islands": isl, "stale": stale}
        self._refresh_selection()
        self._last = (f"Son üretim: {anchors} temas noktası, {bars} çubuk · {seconds:.1f} s<br>"
                      + self._verify_text(isl)
                      + (f"<br><span style='color:{theme.ACCENT}'>{marked} ada desteksiz işaretlediğiniz bölgede: "
                         "destek eklenmedi, baskı bozulabilir</span>" if marked else "")
                      + (f"<br>{stale} nesne hesaplama sırasında değiştiği için atlandı" if stale else ""))
        self.sync()
        return stats

    def run(self) -> dict:
        """Eşzamanlı üretim (testler, selftest). Arayüz düğmesi run_async kullanır."""
        objs = self.objects()
        if not objs:
            return {}
        t0 = time.time()
        jobs = self._snapshot(objs)
        return self._apply_results(jobs, self._compute(jobs, self.settings()), time.time() - t0)

    def run_async(self) -> bool:
        """Arka planda üretir; arayüz donmaz (büyük parçalar onlarca saniye sürebilir)."""
        objs = self.objects()
        if not objs or self._busy:
            return False
        self._busy = True
        self._gen += 1
        gen, t0 = self._gen, time.time()
        jobs = self._snapshot(objs)
        s = self.settings()
        self._set_busy_ui(True, f"Destek hesaplanıyor… (1/{len(jobs)} nesne)")
        self._cancel_ev = cancel = threading.Event()
        strip = getattr(self.win, "jobs", None)
        self._job = strip.start("Otomatik destek", total=len(jobs), cancel=self.cancel_run) if strip else None
        self._job_names = [j[0].name for j in jobs]

        def work():
            try:
                res = self._compute(jobs, s, progress=lambda k, n: self._progress.emit(gen, k, n), cancel=cancel)
                self._done.emit(gen, jobs, res, time.time() - t0, "")
            except _Stopped:
                self._done.emit(gen, jobs, None, time.time() - t0, "iptal")
            except Exception as e:  # noqa: BLE001 — arayüzde göster, uygulamayı düşürme
                import traceback
                traceback.print_exc()
                self._done.emit(gen, jobs, None, time.time() - t0, f"{type(e).__name__}: {e}")

        threading.Thread(target=work, daemon=True).start()
        return True

    def _set_busy_ui(self, on: bool, text: str = "") -> None:
        self.run_btn.setEnabled(not on)
        self.run_btn.setText("Hesaplanıyor…" if on else "Otomatik Destek")
        if on:
            self.clear_btn.setEnabled(False)
            self.edit_btn.setEnabled(False)
            self.info.setText(text)
            self.win.hint.setText(text)

    def cancel_run(self) -> None:
        """Otomatik desteği durdur (sıradaki nesneden önce; sahne değişmez)."""
        if self._cancel_ev is not None:
            self._cancel_ev.set()

    def _on_progress(self, gen: int, k: int, n: int) -> None:
        if gen == self._gen and self._busy:
            txt = f"Destek hesaplanıyor… ({k + 1}/{n} nesne)"
            self.info.setText(txt)
            self.win.hint.setText(txt)
            strip = getattr(self.win, "jobs", None)
            if strip is not None and self._job is not None:
                names = getattr(self, "_job_names", [])
                strip.progress(self._job, k, n, names[k] if k < len(names) else "")

    def _on_done(self, gen: int, jobs, results, seconds: float, error: str) -> None:
        if gen != self._gen:
            return
        self._busy = False
        self._set_busy_ui(False)
        self._cancel_ev = None
        strip, job, self._job = getattr(self.win, "jobs", None), self._job, None
        if error == "iptal":
            self._last = f"<span style='color:{theme.ACCENT}'>Durduruldu — sahne değişmedi</span>"
            self.win.hint.setText("Otomatik destek durduruldu — sahne değişmedi")
            if strip is not None and job is not None:
                strip.finish(job, "Durduruldu — sahne değişmedi")
            self.sync()
            return
        if error:
            self._last = f"<span style='color:{theme.ACCENT}'>Destek üretilemedi: {error}</span>"
            self.win.hint.setText(f"Destek üretilemedi: {error}")
            if strip is not None and job is not None:
                strip.finish(job, "Destek üretilemedi")
            self.sync()
            return
        self.done_stats = self._apply_results(jobs, results, seconds)
        if strip is not None and job is not None:
            strip.finish(job, f"Destek hazır · {self.done_stats['anchors']} temas noktası · {seconds:.1f} s")
        self.win.hint.setText(f"Destek hazır: {self.done_stats['anchors']} temas noktası · {seconds:.1f} s")
        self._pump()  # hesaplama sürerken yapılan tıklamalar

    def wait(self, timeout: float = 600.0) -> bool:
        """Testler için: arka plan işi bitene kadar olay döngüsünü çalıştır."""
        from PySide6.QtWidgets import QApplication
        t = time.time()
        while self._busy and time.time() - t < timeout:
            QApplication.processEvents()
            time.sleep(0.01)
        QApplication.processEvents()
        return not self._busy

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
            for o in objs:
                self._set_islands(o, [])
            self._last = ""
            self.sync()

    # ------------------------------------------------------------ elle düzenleme
    def edit_target(self):
        """Elle düzenlenen nesne: 3B'de tıklananı (plakada ve temas noktalı ise), yoksa seçimdeki ilk uygun."""
        t = self._edit_obj
        if (t is not None and t.anchors is not None and any(t is o for o in self.win.scene.objects)
                and t.plate == self.win.current_plate):
            return t
        objs = [o for o in self.objects() if o.anchors is not None]
        return objs[0] if objs else None

    # Bir düzenleme üç adımdır: _edit_job (ana iş parçacığı: anlık görüntü) → _edit_compute (ağır, arayüze
    # dokunmaz) → _edit_apply (ana iş parçacığı: tek geri-al adımı). Eşzamanlı yol (add_point/remove_point,
    # testler) üçünü art arda çağırır; tıklamalar sıraya alınıp arka planda işlenir (arayüz donmaz).
    def _edit_job(self, o, op: str, point, radius: float = 1.0) -> dict:
        s = self.settings()
        base_m = T.drop_to_plate(o)
        s.z_lift = float(T._bounds(o)[0][2])
        keep, o.matrix = o.matrix, base_m
        world = o.world_mesh()
        o.matrix = keep
        return {"o": o, "matrix": np.array(o.matrix, float), "op": op, "point": np.asarray(point, float),
                "radius": radius, "settings": s, "base_m": base_m, "world": world,
                "current": o.world_mesh(), "anchors": self.world_anchors(o)}

    @staticmethod
    def _apply_op(current, a, op: str, point, radius: float):
        """Tek düzenleme işlemi temas noktalarına: (yeni noktalar, geri-al metni)."""
        if op == "add":
            return add_anchor(current, a, point), "temas noktası ekle"
        if op == "add_many":                                # fırça darbesi: tek geri-al adımı
            b = a
            for p in np.asarray(point, float).reshape(-1, 3):
                b = add_anchor(current, b, p)
            return b, "fırça: temas noktası ekle"
        if op == "add_array":                               # dizi (çizgi/yay/çember): tek geri-al adımı
            pts = np.asarray(point, float).reshape(-1, 3)
            b = a
            for p in pts:
                b = add_anchor(current, b, p)
            return b, f"dizi: temas noktası ekle ({len(pts)})"
        if op == "remove_many":
            b = a
            for p in np.asarray(point, float).reshape(-1, 3):
                b = remove_near(b, p, radius)
            return b, "fırça: temas noktası sil"
        if op == "remove_pts":                              # seçili destekler (konumla: sıra kaymasından etkilenmez)
            pts = np.asarray(point, float).reshape(-1, 3)
            if not len(a) or not len(pts):
                return a, "destek sil (0)"
            d = np.linalg.norm(a.points[:, None, :] - pts[None, :, :], axis=2).min(axis=1)
            keep = d > 1e-4
            return Anchors(a.points[keep], a.normals[keep], a.kinds[keep]), f"destek sil ({len(pts)})"
        return remove_near(a, point, radius), "temas noktası sil"

    @staticmethod
    def _edit_compute(job: dict) -> dict | None:
        """Yeni temas noktaları + yeniden kurulmuş destek + doğrulama. Değişiklik yoksa None.
        `job["ops"]` varsa (hesaplama sürerken biriken tıklamalar) hepsi sırayla uygulanır, destek bir kez
        kurulur ve tek geri-al adımı olur — her tıklama için ayrı yeniden kurma + çizim pencereyi donduruyordu."""
        from ..core.supports.base import verify_support
        a = job["anchors"]
        ops = job.get("ops") or [(job["op"], job["point"], job["radius"])]
        b, texts = a, []
        for op, point, radius in ops:
            b, text = SupportPanel._apply_op(job["current"], b, op, point, radius)
            texts.append(text)
        if len(b) == len(a) and np.array_equal(b.points, a.points):
            return None
        if len(texts) == 1:
            text = texts[0]
        elif len(set(texts)) == 1:
            text = f"{texts[0]} ({len(texts)} tık)"
        else:
            text = f"elle düzenleme ({len(texts)} işlem)"
        lifted, res = auto_support(job["world"], job["settings"], anchors=b)
        new_m = tf.translation_matrix((0, 0, res.lift)) @ job["base_m"]
        sup = res.mesh()
        if sup is not None:
            _ = sup.volume, sup.bounds
        return {"anchors": b, "text": text, "matrix": new_m, "mesh": sup, "bars": len(res.structure.bars),
                "paths": SupportPanel._local_paths(res, new_m),
                "local": transform_anchors(b, np.linalg.inv(new_m)),
                "islands": verify_support(lifted, sup) if sup is not None else []}

    def _edit_apply(self, job: dict, r: dict | None) -> int:
        o = job["o"]
        if r is None:
            return len(job["anchors"])
        if not any(x is o for x in self.win.scene.objects) or not np.allclose(o.matrix, job["matrix"]):
            return len(job["anchors"])  # hesaplama sürerken nesne değişti: eski sonucu uygulama
        objs, mats, sups, ancs = [o], [r["matrix"]], [r["mesh"]], [r["local"]]
        links = []
        if self.link_copies.isChecked():     # bağlı kopyalar: aynı destek, ötelenerek (tek geri-al adımı)
            from ..core.arrange import linked_copies
            links = linked_copies(o, self.win.scene.objects)
            for x, D in links:
                objs.append(x)
                mats.append(D @ r["matrix"])
                sups.append(None if r["mesh"] is None else r["mesh"].copy().apply_transform(D))
                ancs.append(r["local"])
        text = r["text"] + (f" (+{len(links)} kopya)" if links else "")
        self.win.history.push(SetSupports(objs, mats, sups, text, new_anchors=ancs))
        self._set_islands(o, r["islands"])
        for x, _ in links:               # adaları o'nun dünya konumunda: kopyalar doğrulanmamış kalır
            self._store_paths(x, x.anchors, r.get("paths"))
        self._store_paths(o, o.anchors, r.get("paths"))
        self._show_anchor_points()
        self._refresh_selection()
        self._last = (f"Elle düzenleme: {len(r['anchors'])} temas noktası, {r['bars']} çubuk<br>"
                      + self._verify_text(r["islands"]))
        self.sync()
        return len(r["anchors"])

    # ------------------------------------------------------------ ada gezgini
    def is_verified(self, o) -> bool:
        """Nesnenin şimdiki destekleri için ada doğrulaması yapıldı mı?"""
        ref = self._verified.get(id(o))
        return ref is not None and o.anchors is not None and ref() is o.anchors

    def _set_islands(self, o, isl, anchors=None) -> None:
        """Nesnenin kalan adalarını listede günceller (diğer nesnelerinkiler korunur). `anchors`: adaların
        hesaplandığı temas noktaları (verilmezse nesnenin şimdiki temas noktaları)."""
        import weakref
        a = anchors if anchors is not None else o.anchors
        if a is not None:
            self._verified[id(o)] = weakref.ref(a)
        else:
            self._verified.pop(id(o), None)
        self.islands = [(x, i) for x, i in self.islands if x is not o and any(x is y for y in self.win.scene.objects)]
        self.islands += [(o, i) for i in isl]
        self.islands.sort(key=lambda p: p[1].z)
        self.island_list.blockSignals(True)
        self.island_list.clear()
        for x, i in self.islands:
            self.island_list.addItem(f"z {i.z:.2f} mm · {i.area_mm2:.2f} mm² · {x.name}")
        self.island_list.blockSignals(False)
        for w in (self.island_list, self.island_add):
            w.setVisible(bool(self.islands))
        if not self.islands and self.win.viewport:
            self.win.viewport.clear_marker()

    @staticmethod
    def island_point(i) -> np.ndarray:
        """Adanın üzerindeki güvenli nokta (yoksa ağırlık merkezi), ada başlangıç z'sinde."""
        x, y = (i.px, i.py) if np.isfinite(i.px) and np.isfinite(i.py) else (i.x, i.y)
        return np.array([x, y, i.z], float)

    def focus_island(self, row: int) -> np.ndarray | None:
        if not 0 <= row < len(self.islands):
            return None
        o, i = self.islands[row]
        p = self.island_point(i)
        if o.plate != self.win.current_plate:
            self.win.switch_plate(o.plate)
        if self.win.viewport:
            self.win.viewport.focus_point(p, o.plate)
        self.win.hint.setText(f"Ada: {o.name} · z {i.z:.2f} mm · {i.area_mm2:.2f} mm² — 'Buraya destek ekle' ya da "
                              "Elle düzenle ile tıklayın")
        return p

    def support_island(self, row: int) -> int:
        """Adanın üzerine temas noktası ekle (eşzamanlı; geri alınabilir). Döner: yeni temas noktası sayısı."""
        if not 0 <= row < len(self.islands) or self._busy:
            return 0
        o, i = self.islands[row]
        if o.anchors is None:
            return 0
        job = self._edit_job(o, "add", self.island_point(i))
        return self._edit_apply(job, self._edit_compute(job))

    def _show_anchor_points(self) -> None:
        """Elle düzenlemede temas noktaları 3B'de görünür (neyin silineceği belli olsun)."""
        vp = self.win.viewport
        o = self.edit_target()
        if vp is None or not self.edit_btn.isChecked() or o is None:
            return
        vp.show_anchor_points(self.world_anchors(o).points, o.plate)

    def world_anchors(self, o) -> Anchors:
        return transform_anchors(o.anchors, o.matrix)

    def add_point(self, world_point) -> int:
        o = self.edit_target()
        if o is None:
            return 0
        job = self._edit_job(o, "add", world_point)
        return self._edit_apply(job, self._edit_compute(job))

    def remove_point(self, world_point, radius: float = 1.0) -> int:
        o = self.edit_target()
        if o is None:
            return 0
        job = self._edit_job(o, "remove", world_point, radius)
        return self._edit_apply(job, self._edit_compute(job))

    def queue_edit(self, op: str, point, radius: float = 1.5) -> None:
        """Tıklamayı sıraya al; sıradakiler bir öncekinin sonucuna uygulanır."""
        self._edits.append((op, point, radius))
        self._pump()

    def _pump(self) -> None:
        if self._busy or not self._edits:
            return
        ops, self._edits = self._edits, []        # biriken tıklamaların hepsi tek hesaplamada
        o = self.edit_target()
        if o is None:
            return
        op, point, radius = ops[0]
        job = self._edit_job(o, op, point, radius)
        job["ops"] = ops
        self._busy = True
        self._gen += 1
        gen = self._gen
        self.run_btn.setEnabled(False)
        self.win.hint.setText("Destek güncelleniyor…" + (f" ({len(self._edits)} bekliyor)" if self._edits else ""))
        strip = getattr(self.win, "jobs", None)
        self._job = strip.start("Destek güncelleniyor") if strip is not None else None

        def work():
            try:
                self._edit_done.emit(gen, job, self._edit_compute(job), "")
            except Exception as e:  # noqa: BLE001 — arayüzde göster
                import traceback
                traceback.print_exc()
                self._edit_done.emit(gen, job, None, f"{type(e).__name__}: {e}")

        threading.Thread(target=work, daemon=True).start()

    def _on_edit_done(self, gen: int, job, result, error: str) -> None:
        if gen != self._gen:
            return
        self._busy = False
        strip, tok, self._job = getattr(self.win, "jobs", None), self._job, None
        if strip is not None and tok is not None:
            strip.finish(tok, quiet=True)
        self.run_btn.setEnabled(True)
        if error:
            self._edits.clear()
            self._last = f"<span style='color:{theme.ACCENT}'>Düzenleme uygulanamadı: {error}</span>"
            self.win.hint.setText(f"Düzenleme uygulanamadı: {error}")
            self.sync()
            return
        n = self._edit_apply(job, result)
        self.win.hint.setText(f"Elle düzenleme: {n} temas noktası" if not self._edits else "Destek güncelleniyor…")
        self._pump()

    def _edit_toggled(self, on: bool) -> None:
        if on:
            self.region_btn.setChecked(False)
        self.target_label.setVisible(on)
        self._update_target_label()
        self.mode_row.setVisible(on)
        self.array_shape.setVisible(on and self.edit_mode == "add")
        self._reset_array()
        self.select_box_widget.setVisible(on and self.edit_mode == "select")
        if not on:
            self.clear_selection()
        vp = self.win.viewport
        if vp is not None:
            if on:
                vp.start_picking(self._picked)
                self._apply_mode_to_viewport()
                self._show_anchor_points()
            else:
                vp.stop_picking()
                vp.brush_cb = vp.box_cb = vp.key_cb = None
                vp.clear_anchor_points()
                vp.clear_support_selection()
        if hasattr(self.win, "_place_overlays"):
            self.win._place_overlays()

    # ------------------------------------------------------------ destek seçimi (onaylı tasarım A)
    def _build_select_ui(self, lay) -> None:
        """Elle düzenle altında: Seç / Nokta ekle düğmeleri + seçim kartı (yalnız kip açıkken görünür)."""
        self.mode_row = QWidget()
        mr = QHBoxLayout(self.mode_row)
        mr.setContentsMargins(0, 0, 0, 0)
        mr.setSpacing(0)
        self.mode_row.setStyleSheet(
            f"QPushButton {{ background:{theme.BG}; border:1px solid {theme.BORDER2}; padding:5px; }}"
            f"QPushButton:checked {{ background:{theme.ACCENT}; color:{theme.ACCENT_TEXT}; font-weight:700;"
            f" border-color:{theme.ACCENT}; }}")
        self.mode_select = QPushButton("Seç")
        self.mode_add = QPushButton("Nokta ekle")
        self.mode_select.setToolTip("Tık: destek seç · Ctrl+tık: seçime ekle/çıkar · Shift+sürükle: kutuyla seç")
        self.mode_add.setToolTip("Tık: temas noktası ekle · Shift+tık: sil · Ctrl+sürükle: fırça")
        grp = QButtonGroup(self)
        for b in (self.mode_select, self.mode_add):
            b.setCheckable(True)
            grp.addButton(b)
            mr.addWidget(b, 1)
        self.mode_select.setChecked(True)
        self.mode_select.toggled.connect(lambda _on: self._mode_changed())
        self.array_shape = QComboBox()
        for key, text in ARRAY_SHAPES:
            self.array_shape.addItem(text, key)
        self.array_shape.setToolTip("Nokta ekle kipinde dizi: tıklanan noktalar arasına ankraj aralığıyla toplu "
                                    "destek (tek geri-al adımı). Esc: yarım diziyi iptal")
        self.array_shape.currentIndexChanged.connect(lambda _i: self._reset_array())
        self.target_label = QLabel("")
        self.target_label.setWordWrap(True)
        self.target_label.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")

        self.select_box_widget = QWidget()
        col = QVBoxLayout(self.select_box_widget)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(5)
        card = QFrame()
        card.setObjectName("selCard")
        card.setStyleSheet(f"QFrame#selCard {{ background:{theme.BG}; border:1px solid {theme.SUPPORT_SELECTED};"
                           " border-radius:4px; }")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(9, 7, 9, 8)
        cl.setSpacing(6)
        top = QHBoxLayout()
        self.sel_label = QLabel("Seçili destek yok")
        self.sel_label.setStyleSheet(f"color:{theme.SUPPORT_SELECTED}; font-weight:700; border:0;")
        self.sel_range = QLabel("")
        self.sel_range.setStyleSheet(f"color:{theme.MUTED}; border:0;")
        top.addWidget(self.sel_label, 1)
        top.addWidget(self.sel_range)
        cl.addLayout(top)
        btns = QHBoxLayout()
        self.sel_delete_btn = QPushButton("Seçileni sil · Del")
        self.sel_delete_btn.clicked.connect(self.delete_selected)
        self.sel_clear_btn = QPushButton("Bırak · Esc")
        self.sel_clear_btn.clicked.connect(self.clear_selection)
        btns.addWidget(self.sel_delete_btn, 1)
        btns.addWidget(self.sel_clear_btn)
        cl.addLayout(btns)
        col.addWidget(card)
        help_ = QLabel("Tık: destek seç · Ctrl+tık: seçime ekle/çıkar\nShift+sürükle: kutuyla seç · Ctrl+A: tümü")
        help_.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        col.addWidget(help_)
        lay.addWidget(self.target_label)
        lay.addWidget(self.mode_row)
        lay.addWidget(self.array_shape)
        lay.addWidget(self.select_box_widget)
        self.target_label.hide()
        self.mode_row.hide()
        self.array_shape.hide()
        self.select_box_widget.hide()
        self._refresh_selection()

    def _update_target_label(self) -> None:
        o = self.edit_target() if self.edit_btn.isChecked() else None
        cands = [x for x in self.objects() if x.anchors is not None]
        if o is None:
            self.target_label.setText("Düzenlenecek destekli nesne yok")
        else:
            self.target_label.setText(f"Düzenlenen: <b style='color:{theme.TEXT}'>{o.name}</b>"
                                      + (" · başka nesne için 3B'de onun desteğine tıkla" if len(cands) > 1 else ""))

    def view_picked(self, point, oid=None) -> None:
        """3B'de tık (görünüm nokta + nesne kimliği verir). Tıklanan destekli nesne düzenleme hedefi olur (#9)."""
        from PySide6.QtCore import Qt as _Qt
        from PySide6.QtWidgets import QApplication
        if oid is not None:
            o = next((x for x in self.win.scene.objects if x.id == oid), None)
            if o is not None and o.anchors is not None and o is not self.edit_target():
                self._edit_obj = o
                self.clear_selection()
                self._update_target_label()
                self._show_anchor_points()
        if point is None:
            if self.edit_mode == "select":
                self.click_select(np.array([np.inf, np.inf, np.inf]))
            return
        mods = QApplication.keyboardModifiers()
        if self.edit_mode == "select":
            self.click_select(point, toggle=bool(mods & _Qt.ControlModifier))
        elif mods & _Qt.ShiftModifier:
            self.queue_edit("remove", point, radius=1.5)
        elif self.array_shape.currentData() != "single":
            self.array_click(point)
        else:
            self.queue_edit("add", point)

    # ------------------------------------------------------------ dizi (Formware array place)
    _array: list | None = None

    def _reset_array(self) -> None:
        self._array = None

    def array_click(self, point) -> None:
        """Dizi tıkı: gereken sayıda nokta toplanınca ankraj aralığıyla toplu ekler (fırçayla aynı yol)."""
        from ..core.supports.points import ARRAY_CLICKS, array_points
        shape = self.array_shape.currentData()
        self._array = (self._array or []) + [np.asarray(point, float)]
        need = ARRAY_CLICKS[shape]
        if len(self._array) < need:
            self.win.hint.setText(f"{self.array_shape.currentText()}: {len(self._array)}/{need} nokta")
            return
        pts, self._array = array_points(shape, self._array, self.spacing.value()), None
        self.win.hint.setText(f"{self.array_shape.currentText()}: {len(pts)} temas noktası")
        self.queue_edit("add_array", pts)

    def _mode_hint(self) -> str:
        if self.edit_mode == "select":
            return ("Seç: tık → destek seç · Ctrl+tık → seçime ekle/çıkar · Shift+sürükle → kutuyla seç "
                    "· Ctrl+A → tümü · Delete → sil · Esc → bırak")
        return ("Nokta ekle: tık → nokta ekle · Shift+tık → sil · Ctrl+sürükle → fırçayla ekle "
                "· Ctrl+Shift+sürükle → fırçayla sil")

    @property
    def edit_mode(self) -> str:
        return "select" if self.mode_select.isChecked() else "add"

    def _mode_changed(self) -> None:
        on = self.edit_btn.isChecked()
        self.select_box_widget.setVisible(on and self.edit_mode == "select")
        self.array_shape.setVisible(on and self.edit_mode == "add")
        self._reset_array()
        if self.edit_mode != "select":
            self.clear_selection()
        if on and self.win.viewport is not None:
            self._apply_mode_to_viewport()
        if hasattr(self.win, "_place_overlays"):
            self.win._place_overlays()

    def _apply_mode_to_viewport(self) -> None:
        vp = self.win.viewport
        if self.edit_mode == "select":
            vp.brush_cb = None                 # Ctrl+tık seçime ekler (fırça Nokta ekle kipinde)
            vp.box_cb = lambda rect, add: self.select_box(rect, add)
            vp.key_cb = self._key
        else:
            vp.brush_cb = self.brush
            vp.box_cb = None
            vp.key_cb = self._add_key
        self.win.hint.setText(self._mode_hint())

    def _add_key(self, key, mods) -> bool:
        """Nokta ekle kipi: Esc yarım diziyi iptal eder."""
        if key == Qt.Key_Escape and self._array:
            self._reset_array()
            self.win.hint.setText("Dizi iptal edildi")
            return True
        return False

    def _key(self, key, mods) -> bool:
        if key in (Qt.Key_Delete, Qt.Key_Backspace):
            return self.delete_selected()
        if key == Qt.Key_A and mods & Qt.ControlModifier:
            self.select_all()
            return True
        return False

    @staticmethod
    def _local_paths(res, new_m) -> list:
        """Üretim sonucundaki çubuk yolları → nesnenin yerel koordinatı (taşınınca da geçerli kalsın)."""
        from ..core.supports.geometry import local_bar_paths
        return local_bar_paths(res.structure, new_m)

    def _store_paths(self, o, anchors, paths) -> None:
        import weakref
        if anchors is None or paths is None:
            self._paths.pop(id(o), None)
        else:
            self._paths[id(o)] = (weakref.ref(anchors), paths)

    def support_paths(self, o) -> list:
        """Her temas noktasının desteği (plaka koordinatında çoklu çizgi), temas noktalarıyla aynı sırada."""
        if o.anchors is None or not len(o.anchors):
            return []
        wa = self.world_anchors(o).points
        lines = [None] * len(wa)
        cache = self._paths.get(id(o))
        if cache is not None and cache[0]() is o.anchors:
            loc = o.anchors.points
            for a, line in cache[1]:
                k = int(np.argmin(np.linalg.norm(loc - a, axis=1)))
                if np.linalg.norm(loc[k] - a) < 1e-4:
                    lines[k] = trimesh.transform_points(line, o.matrix)
        normals = self.world_anchors(o).normals
        for k, line in enumerate(lines):
            if line is None:              # yol bilinmiyor (ör. ağaç gövdeleri): uç normal yönünde, sonra dikey
                p, n = wa[k], normals[k]
                tip = p + n * 1.5 if n[2] < -0.3 else p - np.array([0.0, 0.0, 1.5])
                lines[k] = np.array([p, tip, [tip[0], tip[1], 0.0]])
        return lines

    @staticmethod
    def _dist_to_line(p, line) -> float:
        a, b = line[:-1], line[1:]
        ab = b - a
        L = np.maximum((ab * ab).sum(1), 1e-12)
        t = np.clip(((p - a) * ab).sum(1) / L, 0.0, 1.0)
        return float(np.linalg.norm(a + ab * t[:, None] - p, axis=1).min())

    def pick_support(self, o, point, radius: float = 1.5) -> int | None:
        """Tıklanan noktaya en yakın destek (yolu `radius` mm içinde) → temas noktası indeksi."""
        p = np.asarray(point, float)
        best, idx = radius, None
        for k, line in enumerate(self.support_paths(o)):
            d = self._dist_to_line(p, line)
            if d < best:
                best, idx = d, k
        return idx

    def selected_indices(self) -> list[int]:
        if self._sel_ref is None or not self._sel:
            return []
        o = self.edit_target()
        if o is None or self._sel_oid != id(o) or self._sel_ref() is not o.anchors:
            return []
        return sorted(self._sel)

    def _set_selection(self, o, idx) -> None:
        import weakref
        self._sel = set(int(i) for i in idx)
        self._sel_oid = id(o) if o is not None else None
        self._sel_ref = weakref.ref(o.anchors) if (o is not None and o.anchors is not None) else None
        self._refresh_selection()

    def click_select(self, point, toggle: bool = False) -> None:
        o = self.edit_target()
        if o is None:
            return
        vp = self.win.viewport
        ok = bool(np.all(np.isfinite(point)))
        radius = 1.5
        if vp is not None and ok:          # tolerans ekrana göre: ~10 piksel (uzaktan bakınca da tutsun)
            radius = max(1.5, 10 * vp.pixel_size_at(np.asarray(point, float) + (vp.plate_offset(o.plate), 0, 0)))
        k = self.pick_support(o, point, radius=radius) if ok else None
        cur = set(self.selected_indices())
        if k is None:
            if not toggle:
                cur = set()
        elif toggle:
            cur ^= {k}
        else:
            cur = {k}
        self._set_selection(o, cur)

    def select_box(self, rect, add: bool = False, project=None) -> None:
        """Ekran dikdörtgeni (x0, y0, x1, y1) içinde izdüşen temas noktalarının destekleri seçilir."""
        o = self.edit_target()
        if o is None or o.anchors is None:
            return
        pts = self.world_anchors(o).points
        if project is None:
            vp = self.win.viewport
            if vp is None:
                return
            off = np.array([vp.plate_offset(o.plate), 0.0, 0.0])
            project = lambda P: vp.project_points(np.asarray(P, float) + off)  # noqa: E731
        xy = np.asarray(project(pts), float)
        x0, y0, x1, y1 = rect
        inside = (xy[:, 0] >= x0) & (xy[:, 0] <= x1) & (xy[:, 1] >= y0) & (xy[:, 1] <= y1)
        new = set(int(i) for i in np.nonzero(inside)[0])
        self._set_selection(o, new | set(self.selected_indices()) if add else new)

    def select_all(self) -> None:
        o = self.edit_target()
        if o is not None and o.anchors is not None:
            self._set_selection(o, range(len(o.anchors)))

    def clear_selection(self) -> None:
        self._sel, self._sel_ref, self._sel_oid = set(), None, None
        self._refresh_selection()

    def delete_selected(self) -> bool:
        """Seçili destekleri sil (temas noktaları çıkarılır, destek yeniden kurulur): tek geri-al adımı."""
        o = self.edit_target()
        idx = self.selected_indices()
        if o is None or not idx:
            return False
        pts = self.world_anchors(o).points[idx]
        self.clear_selection()
        self.queue_edit("remove_pts", pts)
        return True

    def _refresh_selection(self) -> None:
        if not hasattr(self, "sel_label"):
            return
        idx = self.selected_indices()
        n = len(idx)
        o = self.edit_target() if n else None
        self.sel_label.setText(f"{n} destek seçili" if n else "Seçili destek yok")
        if n and o is not None:
            z = self.world_anchors(o).points[idx][:, 2]
            self.sel_range.setText(f"z {z.min():.1f} mm" if np.ptp(z) < 0.05 else f"z {z.min():.1f}–{z.max():.1f} mm")
        else:
            self.sel_range.setText("")
        self.sel_delete_btn.setEnabled(n > 0)
        self.sel_clear_btn.setEnabled(n > 0)
        vp = self.win.viewport
        if vp is not None:
            if n and o is not None:
                lines = self.support_paths(o)
                vp.show_support_selection([lines[k] for k in idx], o.plate)
            else:
                vp.clear_support_selection()
        if n:
            self.win.hint.setText(f"{n} destek seçili — Delete: sil (tek geri-al adımı) · Ctrl+tık: seçime ekle/çıkar "
                                  "· Esc: seçimi bırak · Ctrl+Z: geri al")
        elif "destek seçili" in self.win.hint.text():   # seçim bitince eski sayı ipucunda kalmasın (#7)
            self.win.hint.setText(self._mode_hint() if self.edit_btn.isChecked() else "")

    # ------------------------------------------------------------ desteksiz bölge fırçası
    _region: dict | None = None        # süren darbe: nesne kimliği → {"o", "mesh", "pts"}

    def _build_region_ui(self, lay) -> None:
        row = QHBoxLayout()
        self.region_btn = QPushButton("Desteksiz bölge")
        self.region_btn.setCheckable(True)
        self.region_btn.setToolTip("Ctrl+sürükle: boya · Ctrl+Shift+sürükle: sil\n"
                                   "Otomatik Destek ve Tek tık hazırla boyalı yere destek koymaz")
        self.region_btn.setStyleSheet(f"QPushButton:checked {{ background:{theme.NO_SUPPORT}; color:{theme.ACCENT_TEXT};"
                                      " font-weight:700; }")
        self.region_btn.toggled.connect(self._region_toggled)
        self.region_radius = _spin(0.5, 30, 3.0, 1, " mm")
        self.region_radius.setToolTip("Fırça yarıçapı")
        self.region_clear = QPushButton("Temizle")
        self.region_clear.setToolTip("Seçili nesnelerdeki bütün desteksiz bölge işaretlerini kaldırır")
        self.region_clear.clicked.connect(self.clear_regions)
        row.addWidget(self.region_btn, 1)
        row.addWidget(self.region_radius)
        row.addWidget(self.region_clear)
        lay.addLayout(row)

    def _region_toggled(self, on: bool) -> None:
        if on:
            self.edit_btn.setChecked(False)
        vp = self.win.viewport
        if vp is not None:
            vp.brush_cb = self.region_brush if on else None
        self._region = None
        self.win.hint.setText("Desteksiz bölge: Ctrl+sürükle → boya · Ctrl+Shift+sürükle → sil" if on else "")

    def region_brush(self, point, erase: bool, done: bool, oid: int | None = None) -> None:
        """Darbe örnekleri toplanır; bırakınca (`done`) tek geri-al adımı olur. `oid`: testler için hedef."""
        vp, r = self.win.viewport, self.region_radius.value()
        if self._region is None:
            self._region = {}
        if point is not None:
            oid = vp.last_pick_oid if oid is None else oid
            o = next((x for x in self.win.scene.objects if x.id == oid), None)
            if o is not None:
                st = self._region.get(oid) or self._region.setdefault(oid, {"o": o, "mesh": o.world_mesh(), "pts": []})
                p = np.asarray(point, float)
                q, _ = _snap(st["mesh"], p)
                # desteğe değen örnek modelin yüzeyinden uzaktır: boyanmaz
                if np.linalg.norm(q - p) < 0.5 and all(np.linalg.norm(p - x) >= r / 2 for x in st["pts"]):
                    st["pts"].append(p)
                    if vp is not None and not erase:
                        vp.show_region_stroke(RG.patch(st["mesh"], np.c_[st["pts"], np.full(len(st["pts"]), r)]),
                                              o.plate)
        if done:
            stroke, self._region = self._region, None
            if vp is not None:
                vp.show_region_stroke(None)
            objs, vals = [], []
            for st in stroke.values():
                if not st["pts"]:
                    continue
                o, pts = st["o"], np.array(st["pts"])
                old = RG.to_world(o.no_support, o.matrix)
                if erase:
                    far = np.linalg.norm(old[:, None, :3] - pts[None], axis=2).min(axis=1) > r if len(old) else []
                    new = old[far] if len(old) else old
                    if len(new) == len(old):
                        continue
                else:
                    if len(old):                # zaten boyalı yere aynı küre yığılmasın
                        near = np.linalg.norm(old[:, None, :3] - pts[None], axis=2) < r / 2
                        pts = pts[~(near & (old[:, 3:] >= r - 1e-6)).any(axis=0)]
                        if not len(pts):
                            continue
                    new = np.vstack([old, np.c_[pts, np.full(len(pts), r)]])
                objs.append(o)
                vals.append(RG.to_local(new, o.matrix) if len(new) else None)
            self._set_regions(objs, vals, "desteksiz bölge sil" if erase else "desteksiz bölge boya")

    def clear_regions(self) -> None:
        objs = [o for o in self.objects() if o.no_support is not None]
        self._set_regions(objs, [None] * len(objs), "desteksiz bölgeleri temizle")

    def _set_regions(self, objs, vals, text: str) -> None:
        if not objs:
            return
        self.win.history.push(SetAttribute(objs, "no_support", vals, text))
        self.sync()
        if any(o.supports is not None for o in objs):
            self.win.hint.setText("Bölge değişti: mevcut desteği güncellemek için Otomatik Destek'e yeniden basın")

    # ------------------------------------------------------------ fırça (Lychee support painting)
    _stroke: list | None = None

    def brush(self, point, erase: bool, done: bool) -> None:
        """Fırça darbesi: noktalar ankraj aralığından seyrek toplanır, bırakınca tek düzenleme olarak uygulanır."""
        if self._stroke is None:
            self._stroke = []
        if point is not None:
            p = np.asarray(point, float)
            gap = self.spacing.value() * (0.75 if erase else 1.0)
            if all(np.linalg.norm(p - q) >= gap for q in self._stroke):
                self._stroke.append(p)
                self.win.hint.setText(f"Fırça: {len(self._stroke)} nokta" + (" (silinecek)" if erase else ""))
        if done:
            pts, self._stroke = self._stroke, None
            if pts:
                self.queue_edit("remove_many" if erase else "add_many", np.array(pts),
                                radius=self.spacing.value() * 0.75)

    def _picked(self, point) -> None:
        vp = self.win.viewport
        self.view_picked(point, vp.last_pick_oid if vp is not None else None)
