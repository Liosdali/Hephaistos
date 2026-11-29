"""3B kesit görünümü (19.8): sağdaki kaydırıcı modeli z'den kırpar (onaylı düzendeki kesit kaydırıcısı)."""
import os

import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

VOL = (218.88, 122.88, 260.0)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_slider_maps_to_section_height(app, tmp_path):
    from hephaistos.app.main_window import MainWindow
    b = trimesh.creation.box((10, 10, 20))
    p = tmp_path / "b.stl"
    b.export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    assert w.section_z is None
    w.layer_slider.setValue(500)
    assert w.section_z == pytest.approx(10.0, abs=0.05) and "Kesit: z = 10.00" in w.hint.text()
    o = w.scene.objects[0]
    from hephaistos.core import transform as T
    from hephaistos.core.commands import SetMatrices
    w.history.push(SetMatrices([o], [T.scale(o, 2.0)]))
    assert w.section_z == pytest.approx(w._section_top() / 2, abs=0.05)      # oran korunur
    w.layer_slider.setValue(1000)
    assert w.section_z is None and "Kesit" not in w.hint.text()


def test_viewport_clips_existing_and_new_actors(app):
    from hephaistos.app.viewport import Viewport
    v = Viewport(None, VOL)
    v.resize(320, 240)
    v.show()
    app.processEvents()
    try:
        a = trimesh.creation.box((10, 10, 20)); a.apply_translation((50, 40, 10))
        sup = trimesh.creation.box((2, 2, 5)); sup.apply_translation((50, 40, 2.5))
        v.set_object(1, a, supports=sup)
        v.set_section(5.0)
        planes = [act.GetMapper().GetNumberOfClippingPlanes() for act in v._actors[1]]
        assert planes == [1, 1] and "section_frame" in v.renderer.actors
        b = trimesh.creation.box((10, 10, 20)); b.apply_translation((90, 40, 10))
        v.set_object(2, b)                                                     # kesit açıkken eklenen
        assert v._actors[2][0].GetMapper().GetNumberOfClippingPlanes() == 1
        plane = v._actors[2][0].GetMapper().GetClippingPlanes().GetItemAsObject(0)
        assert plane.EvaluateFunction(0, 0, 4.0) > 0 > plane.EvaluateFunction(0, 0, 6.0)   # altı kalır
        v.set_section(None)
        assert all(act.GetMapper().GetNumberOfClippingPlanes() == 0 for acts in v._actors.values() for act in acts)
        assert "section_frame" not in v.renderer.actors
    finally:
        v.close()
