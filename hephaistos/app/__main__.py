"""Uygulamayı başlatır: python -m hephaistos.app [model dosyaları...]"""
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from .main_window import MainWindow


def selftest() -> int:
    """Paket doğrulaması: arayüzü 3B olmadan kurar, profilleri ve dilimleyiciyi çalıştırır."""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import trimesh
    from ..core.slicing.slicer import rasterize, slice_mesh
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
    print("selftest", "OK" if ok else "HATA")
    w.close()
    return 0 if ok else 1


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    app = QApplication(sys.argv)
    app.setApplicationName("Hephaistos")
    w = MainWindow()
    w.show()
    from PySide6.QtWidgets import QMessageBox
    from ..core import project as P
    if P.has_recovery():
        r = QMessageBox.question(w, "Kurtarma", "Önceki oturum düzgün kapanmamış. Otomatik kaydedilen proje geri yüklensin mi?")
        if r == QMessageBox.Yes:
            w.open_project(P.autosave_path(), recovered=True)
        else:
            P.clear_recovery()
    if len(sys.argv) > 1:
        w.load_paths([Path(p) for p in sys.argv[1:]])
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
