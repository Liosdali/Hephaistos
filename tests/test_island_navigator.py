"""Ada gezgini (19.10): kalan desteksiz adalar listesi → git, işaretle, buraya destek ekle."""
import os

import numpy as np
import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.core.analysis import Island  # noqa: E402

VOL = (218.88, 122.88, 260.0)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_island_list_focus_and_support(app, tmp_path):
    from hephaistos.app.main_window import MainWindow
    stem = trimesh.creation.box((4, 4, 10)); stem.apply_translation((0, 0, 5))
    top = trimesh.creation.box((16, 4, 2)); top.apply_translation((0, 0, 11))
    p = tmp_path / "t.stl"
    trimesh.util.concatenate([stem, top]).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    o = w.scene.objects[0]
    w.on_tool("support")
    sp = w.support_panel
    sp.run()
    assert sp.island_list.isHidden() == (not sp.islands)
    lo, hi = o.world_bounds()
    # kanadın ucunda bir ada varsay (kanat alt yüzü, uca yakın)
    tip = Island(layer=0, z=float(hi[2] - 2.0), x=float(hi[0] - 0.5), y=float((lo[1] + hi[1]) / 2), area_mm2=0.4,
                 px=float(hi[0] - 0.5), py=float((lo[1] + hi[1]) / 2))
    sp._set_islands(o, [tip])
    assert not sp.island_list.isHidden() and sp.island_list.count() == 1 and "0.40 mm²" in sp.island_list.item(0).text()
    pt = sp.focus_island(0)
    assert np.allclose(pt, [tip.px, tip.py, tip.z]) and "Ada:" in w.hint.text()
    n_before, h = len(o.anchors), len(w.history.history())
    n_after = sp.support_island(0)
    assert n_after == n_before + 1 and w.history.history()[h:] == ["temas noktası ekle"]
    sp.clear()
    assert sp.islands == [] and sp.island_list.isHidden()


def test_viewport_focus_point_marker(app):
    from hephaistos.app.viewport import Viewport
    v = Viewport(None, VOL)
    v.resize(320, 240)
    v.show()
    app.processEvents()
    try:
        v.set_plates(2, 1)
        v.focus_point((10, 20, 5), plate=1, animate=False)
        assert "focus_marker" in v.renderer.actors
        assert np.allclose(v.rig().target, (v.plate_offset(1) + 10, 20, 5)) and v.rig().dist <= 60
        v.clear_marker()
        assert "focus_marker" not in v.renderer.actors
    finally:
        v.close()
