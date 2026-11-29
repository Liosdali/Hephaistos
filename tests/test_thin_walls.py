"""İnce duvar analizi (19.15): içe ışınla yerel kalınlık, Onar panelinde görünüm + rapor."""
import os

import numpy as np
import trimesh

from hephaistos.core.analysis import thin_faces


def _plate_with_fin(t=0.3):
    a = trimesh.creation.box((20, 20, 2)); a.apply_translation((0, 0, 1))
    fin = trimesh.creation.box((t, 8, 6)); fin.apply_translation((0, 0, 5))
    return trimesh.util.concatenate([a, fin])


def test_thin_faces_find_fin_only():
    m = _plate_with_fin(0.3)
    mask, d = thin_faces(m, 0.4)
    assert mask.sum() == 4 and np.all(np.abs(m.triangles_center[mask][:, 0]) <= 0.16)
    assert np.allclose(d[mask], 0.3, atol=0.01)
    assert not thin_faces(_plate_with_fin(0.6), 0.4)[0].any()
    assert not thin_faces(trimesh.creation.icosphere(subdivisions=4, radius=10), 0.4)[0].any()


def test_repair_panel_thin_view(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hephaistos.app.main_window import MainWindow
    p = tmp_path / "f.stl"
    _plate_with_fin(0.3).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    o = w.scene.objects[0]
    w.on_tool("repair")
    rp = w.repair_panel
    rp.thin_check.setChecked(True)
    assert w.show_thin and w.thin_mm == 0.4
    assert "en ince 0.30" in rp.thin_info.text()
    assert w.overhang_faces(o).sum() == 4
    rp.thin_mm.setValue(0.2)
    assert "ince yer yok" in rp.thin_info.text()
    rp.thin_check.setChecked(False)
    assert not w.show_thin and w.overhang_faces(o) is None
