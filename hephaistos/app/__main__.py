"""Uygulamayı başlatır: python -m hephaistos.app [model dosyaları...]"""
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

# MainWindow (ve onunla gelen trimesh / VTK / numba) açılış ekranı göründükten sonra içe aktarılır


def selftest() -> int:
    """Paket doğrulaması: arayüzü 3B olmadan kurar, profilleri ve dilimleyiciyi çalıştırır."""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import trimesh
    from ..core.slicing.slicer import rasterize, slice_mesh
    from .main_window import MainWindow
    app = QApplication(sys.argv[:1])
    # 3B görünüm zincirini içe aktar (pyvistaqt → pyvista.plotting → matplotlib …): paket eksiklerini yakalar
    from . import viewport  # noqa: F401
    w = MainWindow(use_3d=False)
    box = trimesh.creation.box((10, 10, 1))
    box.apply_translation((50, 40, 0.5))
    sr = slice_mesh(box, 0.05)
    bm = rasterize(sr.layer_segments(5), (11520, 5120), (0.019, 0.024))
    ok = sr.n_layers == 20 and bm.any() and "Saturn" in w.info.text()
    # gecikmeli içe aktarılan pencereler + ağır algoritmalar (paket eksiklerini yakalar)
    from .plate_settings import PlateSettingsDialog
    from .settings_dialog import SettingsDialog
    from ..core import settings as S
    from ..core.calibration import calibration_part
    from ..core.holes import find_traps
    from ..core.hollow import HollowSettings, hollow
    PlateSettingsDialog(w, w.printer, w.resin).close()
    SettingsDialog(w, S.Settings()).close()
    cal, _ = calibration_part()
    w.scene.objects.clear()
    o = w.add_calibration_part()
    w.support_panel.run()
    h = hollow(trimesh.creation.icosphere(subdivisions=2, radius=8), HollowSettings(wall=2, voxel=0.5))
    ok = ok and cal.is_watertight and o.supports is not None and h.cavity_volume > 0 and bool(find_traps(h.mesh))
    w.slice_view.load()
    ok = ok and w.slice_view.sr.n_layers > 100
    # Faz 19: katalog, kes (manifold + shapely), uygunluk, pozlama merdiveni, tek tık hazırla
    import tempfile
    from pathlib import Path
    from ..core import profiles
    from ..core import prepare as PR
    from ..core.calibration import export_ladder
    from ..core.cut import CutSettings, cut
    from ..core.printability import run_checks
    cyl = trimesh.creation.cylinder(radius=10, height=30)
    cyl.apply_translation((60, 60, 15))
    cr = cut(cyl, CutSettings(axis="z", offset=15.0))
    checks = run_checks([o], [True], 0, None)
    with tempfile.TemporaryDirectory() as td:
        _, bands = export_ladder(Path(td) / "m.goo", w.printer, w.resin, exposures=[3.0, 2.5])
    pr = PR.run([o], [], w.printer.build_volume, 1, 0, PR.PrepareSettings(orient=False, support=False))
    ok19 = (len(profiles.printers()) >= 15 and len(profiles.resins()) >= 21 and len(cr.parts) == 2 and cr.pins
            and len(checks) >= 5 and len(bands) == 2 and len(pr.states) == 1)
    # Faz 20: ikon, açılış ekranı, yükleniyor şeridi (paket eksiklerini yakalar)
    from .brand import app_icon
    from .splash import Splash
    ok19 = ok19 and not app_icon().isNull() and hasattr(w, "jobs")
    Splash(["a", "b"]).close()
    print("selftest faz19", "OK" if ok19 else "HATA")
    ok = ok and bool(ok19)
    print("selftest", "OK" if ok else "HATA")
    w.close()
    return 0 if ok else 1


def _install_crash_log() -> None:
    """Yakalanmamış hataları ve yerel çökmeleri %LOCALAPPDATA%\\Hephaistos\\crash.log'a yazar.

    pythonw / pencereli .exe'de konsol yok; hata başka hiçbir yerde görünmez. Python hatası uygulamayı
    kapatmaz, kullanıcıya iletiyle bildirilir."""
    import faulthandler
    import os
    import time
    import traceback
    d = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Hephaistos"
    try:
        d.mkdir(parents=True, exist_ok=True)
        log = open(d / "crash.log", "a", encoding="utf-8", buffering=1)  # noqa: SIM115 — süreç boyunca açık
    except OSError:
        return
    faulthandler.enable(log)
    if sys.stderr is None:  # konsolsuz: traceback.print_exc vb. buraya düşsün
        sys.stderr = log

    def hook(tp, val, tb):
        log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
        traceback.print_exception(tp, val, tb, file=log)
        try:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(None, "Hephaistos — hata",
                                f"Beklenmeyen hata: {tp.__name__}: {val}\n\nAyrıntı: {d / 'crash.log'}")
        except Exception:  # noqa: BLE001
            pass

    sys.excepthook = hook


def _warmup() -> None:
    """Arka planda numba çekirdeklerini derle/önbellekten yükle (ilk Otomatik Destek / dilimleme beklemesin;
    güncellemeden sonraki ilk açılışta derleme ~8 s sürer)."""
    try:
        import trimesh
        from ..core.supports.base import SupportSettings, auto_support
        box = trimesh.creation.box((6, 6, 1))
        box.apply_translation((0, 0, 6))
        auto_support(box, SupportSettings())
    except Exception:  # noqa: BLE001 — ısınma isteğe bağlı
        pass


def recovery_box(parent):
    """Kurtarma sorusu; düğmeler Türkçe (QMessageBox.question Qt çevirisi olmadan "Yes / No" gösteriyordu, #13)."""
    from PySide6.QtWidgets import QMessageBox
    box = QMessageBox(QMessageBox.Question, "Kurtarma",
                      "Önceki oturum düzgün kapanmamış. Otomatik kaydedilen proje geri yüklensin mi?", parent=parent)
    box.yes_btn = box.addButton("Evet", QMessageBox.YesRole)
    box.addButton("Hayır", QMessageBox.NoRole)
    box.setDefaultButton(box.yes_btn)
    return box


def _startup_steps():
    """Açılış ekranındaki adımlar: (etiket, iş, beklenen süre s). Ağır içe aktarmalar arka planda yapılır."""
    def settings_step():
        from ..core import profiles
        from ..core import settings as S
        S.load()
        profiles.printers()

    def mesh_step():
        import manifold3d  # noqa: F401
        import scipy.spatial  # noqa: F401
        import shapely  # noqa: F401
        import trimesh  # noqa: F401

    def vtk_step():
        import pyvista  # noqa: F401
        import pyvistaqt  # noqa: F401

    def numba_step():
        import numba  # noqa: F401
        from ..core import analysis  # noqa: F401
        from ..core.supports import base, raycast  # noqa: F401

    return [("Ayarlar ve profiller", settings_step, 0.3), ("Mesh çekirdeği (trimesh)", mesh_step, 1.5),
            ("3B motoru (VTK)", vtk_step, 3.0), ("Hızlı hesap (numba)", numba_step, 2.0)]


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    _install_crash_log()
    import threading
    app = QApplication(sys.argv)
    app.setApplicationName("Hephaistos")
    from .. import __version__
    from .brand import app_icon
    from .splash import Splash, run_steps
    app.setWindowIcon(app_icon())
    steps = _startup_steps()
    splash = Splash([label for label, _, _ in steps] + ["Pencere"], version=__version__)
    splash.show()
    app.processEvents()
    keep = {}

    def open_window():
        from PySide6.QtCore import QTimer
        from ..core import project as P
        from .main_window import MainWindow
        w = MainWindow()
        keep["w"] = w
        w.show()
        splash.finish_step(len(steps))
        QTimer.singleShot(300, splash.close)
        threading.Thread(target=_warmup, daemon=True, name="numba-warmup").start()
        if P.has_recovery():
            box = recovery_box(w)
            box.exec()
            if box.clickedButton() is box.yes_btn:
                w.open_project(P.autosave_path(), recovered=True)
            else:
                P.clear_recovery()
        if len(sys.argv) > 1:
            w.load_paths([Path(p) for p in sys.argv[1:]])

    run_steps(splash, [fn for _, fn, _ in steps], on_done=open_window, expected=[t for _, _, t in steps])
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
