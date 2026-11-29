"""Fırçayla destek boyama (19.20, 04 #4) ve toplu destek (19.21, 04 #17)."""
import os

import numpy as np
import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _t(tmp_path):
    stem = trimesh.creation.box((4, 4, 10)); stem.apply_translation((0, 0, 5))
    top = trimesh.creation.box((16, 4, 2)); top.apply_translation((0, 0, 11))
    p = tmp_path / "t.stl"
    trimesh.util.concatenate([stem, top]).export(p)
    return p


def test_brush_stroke_is_one_undo_step(app, tmp_path):
    from hephaistos.app.main_window import MainWindow
    w = MainWindow(use_3d=False)
    w.load_paths([_t(tmp_path)])
    o = w.scene.objects[0]
    sp = w.support_panel
    sp.run()
    n0, h = len(o.anchors), len(w.history.history())
    lo, hi = o.world_bounds()
    z = float(hi[2] - 2.0)                                   # kanat alt yüzü
    y = float((lo[1] + hi[1]) / 2)
    xs = np.linspace(lo[0] + 0.5, hi[0] - 0.5, 30)
    for x in xs:
        sp.brush((x, y, z), False, False)
    assert 2 <= len(sp._stroke) < len(xs)                    # aralıkla seyreltildi
    sp.brush(None, False, True)
    assert sp.wait()
    assert len(o.anchors) > n0 and w.history.history()[h:] == ["fırça: temas noktası ekle"]
    n1 = len(o.anchors)
    for x in xs:
        sp.brush((x, y, z), True, False)
    sp.brush(None, True, True)
    assert sp.wait() and len(o.anchors) < n1 and w.history.history()[-1] == "fırça: temas noktası sil"


def test_batch_support_all_plates(app, tmp_path):
    from hephaistos.app.main_window import MainWindow
    from hephaistos.core.commands import SetPlacements
    w = MainWindow(use_3d=False)
    p = _t(tmp_path)
    w.load_paths([p, p])
    a, b = w.scene.objects
    w.add_plate()
    w.history.push(SetPlacements([b], [b.matrix], [1]))
    w.switch_plate(0)
    sp = w.support_panel
    assert sp.objects() == [a]
    sp.all_plates.setChecked(True)
    assert len(sp.objects()) == 2
    sp.run()
    assert a.supports is not None and b.supports is not None
