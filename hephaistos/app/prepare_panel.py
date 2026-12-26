"""Tek Tık Hazırla paneli (onaylı tasarım A — https://claude.ai/artifact/T2Ac7Fbggv8nqZzq1JcAwZ).

Tango düzeninde yüzen panel: işaretli adımlar sırayla arka planda çalışır (pencere donmaz), her satırda durum
(✓ süre / çalışıyor k/n / sırada / atla). Bitince tek geri-al adımı "tek tık hazırla"; Durdur sahneyi değiştirmez.
Son ayarlar settings.json'da (`prepare`) hatırlanır. İşlem hattı: core/prepare.py.
"""
from __future__ import annotations

import threading
from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QRadioButton, QVBoxLayout,
    QWidget,
)

from ..core import prepare as PR
from ..core.commands import SetObjectStates
from . import theme

if TYPE_CHECKING:
    from .main_window import MainWindow

OK = "#8fd19e"          # tamamlandı (koyu zeminde 4.5:1 üstü)
OPTION_TEXT = {"repair": "otomatik", "orient": "en iyi puan", "arrange": "aralık 3 mm", "slice": "DİLİMLEME'ye geç"}


class PreparePanel(QWidget):
    _progress = Signal(str, str, str)      # adım, durum, ayrıntı
    _done = Signal(object, str)            # sonuç | None, hata ("" | "iptal" | ileti)

    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win = win
        self._busy = False
        self._cancel: threading.Event | None = None
        self._jobs: list = []
        self._steps: list[str] = []
        self._settings_used: PR.PrepareSettings | None = None
        self.last_result: PR.PrepareResult | None = None
        self._progress.connect(self._on_progress)
        self._done.connect(self._on_done)
        s = PR.PrepareSettings.from_dict(getattr(win.settings, "prepare", None))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.subtitle = QLabel()
        self.subtitle.setWordWrap(True)
        self.subtitle.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        lay.addWidget(self.subtitle)

        self.checks: dict[str, QCheckBox] = {}
        self.status: dict[str, QLabel] = {}
        self.rows: dict[str, QWidget] = {}
        for key, label in PR.STEPS:
            row = QWidget()
            col = QVBoxLayout(row)
            col.setContentsMargins(4, 3, 4, 3)
            col.setSpacing(3)
            line = QHBoxLayout()
            line.setSpacing(6)
            cb = QCheckBox(label)
            cb.setChecked(getattr(s, key))
            line.addWidget(cb, 1)
            if key == "hollow":
                self.wall = QDoubleSpinBox()
                self.wall.setRange(0.8, 6.0)
                self.wall.setDecimals(1)
                self.wall.setSingleStep(0.5)
                self.wall.setValue(s.wall)
                self.wall.setPrefix("duvar ")
                self.wall.setSuffix(" mm")
                self.wall.setFixedWidth(140)
                self.wall.setToolTip("Boşaltmada duvar kalınlığı; drenaj delikleri (2 × Ø2 mm) otomatik açılır")
                line.addWidget(self.wall)
            elif key in OPTION_TEXT:
                opt = QLabel(OPTION_TEXT[key])
                opt.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
                line.addWidget(opt)
            st = QLabel()
            st.setFixedWidth(58)
            st.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            line.addWidget(st)
            col.addLayout(line)
            if key == "support":
                sub = QHBoxLayout()
                sub.setContentsMargins(22, 0, 0, 0)
                lab = QLabel("Betik")
                lab.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
                self.preset = QComboBox()
                sub.addWidget(lab)
                sub.addWidget(self.preset, 1)
                col.addLayout(sub)
            self.checks[key], self.status[key], self.rows[key] = cb, st, row
            cb.toggled.connect(lambda _on: self._refresh_rows())
            lay.addWidget(row)
        self.reload_presets(s.support_preset)

        scope = QHBoxLayout()
        lab = QLabel("Uygula:")
        lab.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        self.scope_sel = QRadioButton("Seçili")
        self.scope_plate = QRadioButton("Plakadaki tümü")
        grp = QButtonGroup(self)
        grp.addButton(self.scope_sel)
        grp.addButton(self.scope_plate)
        (self.scope_plate if s.scope == "plate" else self.scope_sel).setChecked(True)
        self.scope_sel.toggled.connect(lambda _on: self.sync())
        for w in (lab, self.scope_sel, self.scope_plate):
            scope.addWidget(w)
        scope.addStretch(1)
        lay.addLayout(scope)

        btns = QHBoxLayout()
        self.stop_btn = QPushButton("Durdur")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop)
        self.run_btn = QPushButton("Başlat", objectName="accent")
        self.run_btn.clicked.connect(self.run_async)
        btns.addWidget(self.stop_btn, 1)
        btns.addWidget(self.run_btn, 2)
        lay.addLayout(btns)
        self.info = QLabel("Bitince tek geri-al adımı: “Tek tık hazırla”. Son ayarlar hatırlanır.")
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.RichText)
        self.info.setStyleSheet(f"color:{theme.MUTED}; font-size:11px;")
        lay.addWidget(self.info)
        self._reset_status()          # sync() panel açılınca (ana pencere henüz kurulurken plaka bilgisi yok)

    # ------------------------------------------------------------ ayarlar
    def reload_presets(self, select: str | None = None) -> None:
        from ..core.supports import presets as P
        cur = select or self.preset.currentData()
        self.preset.clear()
        for p in P.presets():
            self.preset.addItem(p["name"], p["id"])
        self.preset.setCurrentIndex(max(0, self.preset.findData(cur)))

    def settings(self) -> PR.PrepareSettings:
        d = {k: cb.isChecked() for k, cb in self.checks.items()}
        return PR.PrepareSettings(**d, wall=self.wall.value(), support_preset=self.preset.currentData() or "tango",
                                  scope="plate" if self.scope_plate.isChecked() else "selected")

    def objects(self) -> list:
        w = self.win
        return w.scene.on_plate(w.current_plate) if self.scope_plate.isChecked() else w.selected_objects()

    def sync(self) -> None:
        """Seçim/plaka değişince: alt başlık ve Başlat düğmesi (son çalıştırmanın durumları korunur)."""
        if self._busy:
            return
        n = len(self.objects())
        self.subtitle.setText(f"{n} nesne · Plaka {self.win.current_plate + 1} · işaretli adımlar sırayla çalışır"
                              if n else "Plakada nesne yok")
        self.run_btn.setEnabled(n > 0 and any(cb.isChecked() for cb in self.checks.values()))

    def _reset_status(self) -> None:
        for key, cb in self.checks.items():
            self._set_status(key, "" if cb.isChecked() else "atla", theme.MUTED)
            self.rows[key].setStyleSheet("")

    def _refresh_rows(self) -> None:
        if self._busy:
            return
        self._reset_status()
        self.sync()

    def _set_status(self, key: str, text: str, color: str) -> None:
        self.status[key].setText(text)
        self.status[key].setStyleSheet(f"color:{color}; font-size:11px;")

    def _set_enabled(self, on: bool) -> None:
        for w in (*self.checks.values(), self.wall, self.preset, self.scope_sel, self.scope_plate):
            w.setEnabled(on)

    # ------------------------------------------------------------ çalıştırma
    def run_async(self) -> None:
        """İşaretli adımları arka planda çalıştırır; sonuç _on_done'da tek komutla uygulanır."""
        if self._busy:
            return
        objs = self.objects()
        s = self.settings()
        if not objs or not s.enabled():
            return
        self._save_settings(s)
        w = self.win
        ids = {id(o) for o in objs}
        others = [o for o in w.scene.objects if id(o) not in ids]
        self._jobs = [(o, o.matrix.copy(), o.mesh) for o in objs]
        self._settings_used = s
        self._steps = [k for k in s.enabled() if k != "slice"]
        self._done_n = 0
        self._busy = True
        self._cancel = threading.Event()
        self._set_enabled(False)
        self.stop_btn.setEnabled(True)
        self.run_btn.setEnabled(False)
        for key, cb in self.checks.items():
            self._set_status(key, "sırada" if cb.isChecked() else "atla", theme.MUTED)
        self.info.setText("Çalışıyor… Durdur sahneyi değiştirmez.")       # önceki özet kalmasın
        self._update_run_text()
        strip = getattr(w, "jobs", None)
        self._job = strip.start("Tek tık hazırla", total=len(self._steps), cancel=self.stop) if strip else None
        volume, pc, active, cancel = w.printer.build_volume, w.scene.plate_count, w.current_plate, self._cancel

        def work():
            try:
                res = PR.run(objs, others, volume, pc, active, s, progress=self._progress.emit, cancel=cancel)
                self._done.emit(res, "")
            except PR.Cancelled:
                self._done.emit(None, "iptal")
            except Exception as e:  # noqa: BLE001 — kullanıcıya göster
                self._done.emit(None, str(e) or type(e).__name__)

        threading.Thread(target=work, daemon=True).start()

    def run(self) -> PR.PrepareResult | None:
        """Eşzamanlı çalıştır (testler): iş bitene kadar olay döngüsünü döndürür."""
        from PySide6.QtWidgets import QApplication
        self.run_async()
        while self._busy:
            QApplication.processEvents()
            threading.Event().wait(0.01)
        QApplication.processEvents()
        return self.last_result

    def stop(self) -> None:
        if self._cancel is not None:
            self._cancel.set()
            self.stop_btn.setEnabled(False)
            self.run_btn.setText("Durduruluyor…")

    def _update_run_text(self) -> None:
        n = max(1, len(self._steps))
        self.run_btn.setText(f"Çalışıyor… {min(self._done_n + 1, n)} / {n}")

    def _on_progress(self, step: str, state: str, detail: str) -> None:
        if step not in self.status:
            return
        for k, r in self.rows.items():
            r.setStyleSheet(f"background:{theme.BORDER}; border-radius:3px;" if (k == step and state == "run") else "")
        if state == "run":
            self._set_status(step, detail, theme.ACCENT)
        elif state == "done":
            self._set_status(step, f"✓ {detail}", OK)
            self._done_n += 1
            self._update_run_text()
            strip = getattr(self.win, "jobs", None)
            if strip is not None and getattr(self, "_job", None) is not None:
                label = dict(PR.STEPS).get(step, step)
                strip.progress(self._job, self._done_n, detail=f"{label} bitti")
        else:
            self._set_status(step, "atla", theme.MUTED)

    def _on_done(self, res, error: str) -> None:
        try:
            self._finish(res, error)
        finally:
            if hasattr(self.win, "_place_overlays"):
                self.win._place_overlays()      # özet metni paneli büyütür

    def _finish(self, res, error: str) -> None:
        strip, job = getattr(self.win, "jobs", None), getattr(self, "_job", None)
        self._job = None
        if strip is not None and job is not None:
            strip.finish(job, "Hazırlık bitti" if res is not None else
                         "Durduruldu — sahne değişmedi" if error == "iptal" else "Hazırlık yapılamadı")
        self._busy = False
        self._cancel = None
        self._set_enabled(True)
        self.stop_btn.setEnabled(False)
        self.run_btn.setText("Başlat")
        for r in self.rows.values():
            r.setStyleSheet("")
        self.last_result = res
        w = self.win
        if res is None:
            for key in self._steps:          # yarım kalan adımın "3 / 7" ilerlemesi ekranda kalmasın
                if not self.status[key].text().startswith("✓"):
                    self._set_status(key, "durdu" if error == "iptal" else "—", theme.MUTED)
            msg = "Durduruldu — sahne değişmedi" if error == "iptal" else f"Hata: {error} — sahne değişmedi"
            self.info.setText(f"<span style='color:{theme.ACCENT}'>{msg}</span>")
            w.hint.setText(msg)
            self.sync()
            return
        alive = {id(o) for o in w.scene.objects}
        if any(id(o) not in alive or o.mesh is not mesh or not np.allclose(o.matrix, m) for o, m, mesh in self._jobs):
            msg = "Hazırlık sürerken nesneler değişti — sonuç uygulanmadı, yeniden başlatın"
            self.info.setText(f"<span style='color:{theme.ACCENT}'>{msg}</span>")
            w.hint.setText(msg)
            self.last_result = None
            self.sync()
            return
        objs = [o for o, _, _ in self._jobs]
        w.history.push(SetObjectStates(objs, res.states, "tek tık hazırla"))
        self._publish_islands(objs, res)
        if res.plate_count > w.scene.plate_count:
            cur = w.current_plate
            while w.scene.plate_count < res.plate_count:
                w.scene.plate_count += 1
                w._add_plate_tab(w.scene.plate_count - 1)
            w.plate_group.button(cur).setChecked(True)
            w.current_plate = cur
            w._history_changed()
        summary = " · ".join(res.notes[k] for k, _ in PR.STEPS if k in res.notes)
        self.info.setText(f"Bitti ({sum(res.seconds.values()):.1f} s): {summary}<br>Geri almak için Ctrl+Z (tek adım).")
        w.hint.setText(f"Tek tık hazırla bitti — {summary}")
        self.sync()
        if self._settings_used.slice:
            self._set_status("slice", "✓ açıldı", OK)
            w.slice_view.close_goo()
            w._module_changed(1)

    def _publish_islands(self, objs, res: PR.PrepareResult) -> None:
        """Kalan desteksiz adalar → Destek paneli (ada gezgini + doğrulama metni) ve uygunluk rozeti."""
        sp = getattr(self.win, "support_panel", None)
        if sp is not None:          # gerçek destek yolları: elle düzenlemede tıklanan destek doğru bulunsun
            for o, paths in zip(objs, res.paths or []):
                if paths is not None:
                    sp._store_paths(o, o.anchors, paths)
        isl_all = [(o, isl) for o, isl in zip(objs, res.islands or []) if isl is not None]
        if sp is None or not isl_all:
            return
        for o, isl in isl_all:
            sp._set_islands(o, isl)
        flat = sorted((i for _, isl in isl_all for i in isl), key=lambda i: i.z)
        sp._last = f"Tek tık hazırla: {res.notes.get('support', '')}<br>" + sp._verify_text(flat)
        sp.sync()
        if hasattr(self.win, "_fit_timer"):
            self.win._fit_timer.start()        # rozet yeni ada bilgisiyle yeniden denetlesin

    def _save_settings(self, s: PR.PrepareSettings) -> None:
        from ..core import settings as S
        self.win.settings.prepare = s.to_dict()
        try:
            S.save(self.win.settings)
        except OSError:
            pass
