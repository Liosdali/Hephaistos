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
import trimesh.transformations as tf
from PySide6.QtCore import Qt, Signal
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

from ..core.supports.points import transform_anchors  # noqa: E402,F401 — çekirdeğe taşındı (19.5)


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
        self.base_kind.setFixedWidth(86)
        for key, text in BASES:
            self.base_kind.addItem(text, key)
        self.base_thick = _spin(0.2, 3.0, base.thickness, 2, " mm")
        for label, w in [("Ankraj aralığı", self.spacing), ("Kritik açı", self.angle), ("Uç genişliği", self.tip),
                         ("Gövde genişliği", self.body), ("Z kaldırma", self.lift), ("Taban", self.base_kind),
                         ("Taban kalınlığı", self.base_thick)]:
            form.addRow(label, w)
        lay.addLayout(form)
        self.braces = QCheckBox("Çapraz bağlantı (≥ 10 mm uzun çubuklar)")
        self.braces.setToolTip("Uzun dikey çubukları komşularına zikzak çaprazla bağlar; ayrılma sırasında eğilme ve "
                               "kopmayı azaltır (Lychee bracing)")
        lay.addWidget(self.braces)
        self.all_plates = QCheckBox("Tüm plakalardaki nesneler (toplu destek)")
        self.all_plates.setToolTip("Otomatik Destek seçim yerine tüm plakalardaki görünür nesnelere uygulanır")
        self.all_plates.toggled.connect(lambda _on: self.sync())
        lay.addWidget(self.all_plates)
        self.show_oh = QCheckBox("Çıkıntıları göster (kritik açıya göre)")
        self.show_oh.toggled.connect(lambda on: self.win.set_overhang_view(on, self.angle.value()))
        self.angle.valueChanged.connect(lambda v: self.show_oh.isChecked() and self.win.set_overhang_view(True, v))
        lay.addWidget(self.show_oh)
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
        lay.addWidget(self.clear_btn)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.RichText)
        self.info.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        lay.addWidget(self.info)
        # ada gezgini (Lychee Island Detector / CHITUBOX ada konumları): kalan desteksiz adalar → tıkla, git, ekle
        from PySide6.QtWidgets import QListWidget
        self.islands: list[tuple] = []          # (nesne, Island) — z artan
        self.island_list = QListWidget()
        self.island_list.setMaximumHeight(110)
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
                "base_kind": self.base_kind.currentData(), "base_thickness": self.base_thick.value(),
                "braces": self.braces.isChecked()}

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
            anchors=AnchorSettings(spacing=self.spacing.value(), critical_angle=self.angle.value()),
            bars=BarSettings(tip_top_width=self.tip.value(), body_width=self.body.value(),
                             braces=self.braces.isChecked()),
            base=BaseSettings(kind=self.base_kind.currentData(), thickness=self.base_thick.value()))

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
        state = f"{len(objs)} nesne seçili, {n} tanesi destekli" if objs else "Nesne yok"
        self.info.setText(state + (f"<br>{self._last}" if self._last else ""))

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
    def _compute(jobs: list[tuple], s: SupportSettings, progress=None) -> list[dict]:
        """Ağır kısım (arayüze dokunmaz): destek üretimi + kalan ada doğrulaması."""
        from ..core.supports.base import verify_support
        out = []
        for k, (_, _, base_m, world) in enumerate(jobs):
            if progress is not None:
                progress(k, len(jobs))
            lifted, res = auto_support(world, s)
            new_m = tf.translation_matrix((0, 0, res.lift)) @ base_m
            sup = res.mesh()
            if sup is not None:  # bilgi paneli hacmi ana iş parçacığında hesaplamasın (önbelleğe alınır)
                _ = sup.volume, sup.bounds
            out.append({"matrix": new_m, "mesh": sup,
                        "anchors": transform_anchors(res.anchors, np.linalg.inv(new_m)),
                        "n_anchors": len(res.anchors), "n_bars": len(res.structure.bars),
                        # üretim zaten doğruladı; yalnızca doğrulanmadıysa yeniden hesapla
                        "islands": (res.islands if res.islands is not None
                                    else verify_support(lifted, sup) if sup is not None else [])})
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
            self._set_islands(o, r["islands"])
        if objs:
            self.win.history.push(SetSupports(objs, mats, sups, "otomatik destek", new_anchors=ancs))
        anchors = sum(r["n_anchors"] for r in results)
        bars = sum(r["n_bars"] for r in results)
        isl.sort(key=lambda i: i.z)
        stats = {"anchors": anchors, "bars": bars, "seconds": seconds, "islands": isl, "stale": stale}
        self._last = (f"Son üretim: {anchors} temas noktası, {bars} çubuk · {seconds:.1f} s<br>"
                      + self._verify_text(isl)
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

        def work():
            try:
                res = self._compute(jobs, s, progress=lambda k, n: self._progress.emit(gen, k, n))
                self._done.emit(gen, jobs, res, time.time() - t0, "")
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

    def _on_progress(self, gen: int, k: int, n: int) -> None:
        if gen == self._gen and self._busy:
            txt = f"Destek hesaplanıyor… ({k + 1}/{n} nesne)"
            self.info.setText(txt)
            self.win.hint.setText(txt)

    def _on_done(self, gen: int, jobs, results, seconds: float, error: str) -> None:
        if gen != self._gen:
            return
        self._busy = False
        self._set_busy_ui(False)
        if error:
            self._last = f"<span style='color:{theme.ACCENT}'>Destek üretilemedi: {error}</span>"
            self.win.hint.setText(f"Destek üretilemedi: {error}")
            self.sync()
            return
        self.done_stats = self._apply_results(jobs, results, seconds)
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
    def _edit_compute(job: dict) -> dict | None:
        """Yeni temas noktaları + yeniden kurulmuş destek + doğrulama. Değişiklik yoksa None."""
        from ..core.supports.base import verify_support
        a = job["anchors"]
        if job["op"] == "add":
            b, text = add_anchor(job["current"], a, job["point"]), "temas noktası ekle"
        elif job["op"] == "add_many":                       # fırça darbesi: tek geri-al adımı
            b = a
            for p in np.asarray(job["point"], float).reshape(-1, 3):
                b = add_anchor(job["current"], b, p)
            text = "fırça: temas noktası ekle"
            if len(b) == len(a):
                return None
        elif job["op"] == "remove_many":
            b = a
            for p in np.asarray(job["point"], float).reshape(-1, 3):
                b = remove_near(b, p, job["radius"])
            text = "fırça: temas noktası sil"
            if len(b) == len(a):
                return None
        else:
            b, text = remove_near(a, job["point"], job["radius"]), "temas noktası sil"
            if len(b) == len(a):
                return None
        lifted, res = auto_support(job["world"], job["settings"], anchors=b)
        new_m = tf.translation_matrix((0, 0, res.lift)) @ job["base_m"]
        sup = res.mesh()
        if sup is not None:
            _ = sup.volume, sup.bounds
        return {"anchors": b, "text": text, "matrix": new_m, "mesh": sup, "bars": len(res.structure.bars),
                "local": transform_anchors(b, np.linalg.inv(new_m)),
                "islands": verify_support(lifted, sup) if sup is not None else []}

    def _edit_apply(self, job: dict, r: dict | None) -> int:
        o = job["o"]
        if r is None:
            return len(job["anchors"])
        if not any(x is o for x in self.win.scene.objects) or not np.allclose(o.matrix, job["matrix"]):
            return len(job["anchors"])  # hesaplama sürerken nesne değişti: eski sonucu uygulama
        self.win.history.push(SetSupports([o], [r["matrix"]], [r["mesh"]], r["text"], new_anchors=[r["local"]]))
        self._set_islands(o, r["islands"])
        self._last = (f"Elle düzenleme: {len(r['anchors'])} temas noktası, {r['bars']} çubuk<br>"
                      + self._verify_text(r["islands"]))
        self.sync()
        return len(r["anchors"])

    # ------------------------------------------------------------ ada gezgini
    def _set_islands(self, o, isl) -> None:
        """Nesnenin kalan adalarını listede günceller (diğer nesnelerinkiler korunur)."""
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
        op, point, radius = self._edits.pop(0)
        o = self.edit_target()
        if o is None:
            self._edits.clear()
            return
        job = self._edit_job(o, op, point, radius)
        self._busy = True
        self._gen += 1
        gen = self._gen
        self.run_btn.setEnabled(False)
        self.win.hint.setText("Destek güncelleniyor…" + (f" ({len(self._edits)} bekliyor)" if self._edits else ""))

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
        vp = self.win.viewport
        if vp is None:
            return
        if on:
            vp.start_picking(self._picked)
            vp.brush_cb = self.brush
            self.win.hint.setText("Elle düzenleme: tık → nokta ekle · Shift+tık → sil · Ctrl+sürükle → fırçayla ekle "
                                  "· Ctrl+Shift+sürükle → fırçayla sil")
        else:
            vp.stop_picking()
            vp.brush_cb = None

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
        from PySide6.QtCore import Qt as _Qt
        from PySide6.QtWidgets import QApplication
        if point is None:
            return
        if QApplication.keyboardModifiers() & _Qt.ShiftModifier:
            self.queue_edit("remove", point, radius=1.5)
        else:
            self.queue_edit("add", point)
