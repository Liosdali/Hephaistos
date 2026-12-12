"""Baskı uygunluk denetimi (19.19, onaylı tasarım U-A)."""
import os

import trimesh

from hephaistos.core.printability import run_checks, summary
from hephaistos.core.scene import SceneObject

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _cup():
    """Ağzı yukarı bakan kase: tabanı kapalı cep ters baskıda FEP'e açılır → vantuz."""
    outer = trimesh.creation.box((20, 20, 15)); outer.apply_translation((0, 0, 7.5))
    inner = trimesh.creation.box((14, 14, 14)); inner.apply_translation((0, 0, 3 + 7))
    return outer.difference(inner)


def test_checks_and_summary():
    box = trimesh.creation.box((10, 10, 10)); box.apply_translation((50, 50, 5))
    c = {x.key: x for x in run_checks([SceneObject("k", box)], [True], None, None)}
    assert c["support"].ok is False and c["traps"].ok and c["volume"].ok and c["thin"].ok
    assert c["jumps"].ok is None and "islands" not in c
    assert summary(list(c.values())) == ("warn", "1 uyarı ▾")
    cup = SceneObject("kap", _cup())
    c2 = {x.key: x for x in run_checks([cup], [False], 2, {"jumps": [(412, 20.6, 900.0, 100.0, 9.0)]})}
    assert not c2["traps"].ok and "vantuz" in c2["traps"].text and c2["traps"].tool == "hole"
    assert not c2["volume"].ok and not c2["islands"].ok and "katman 412" in c2["jumps"].text
    assert summary([]) == ("ok", "Plaka boş")


def test_badge_and_menu(tmp_path):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from hephaistos.app.main_window import MainWindow
    p = tmp_path / "b.stl"
    trimesh.creation.box((10, 10, 10)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    w.run_fit_checks(block=True)
    app.processEvents()
    assert "1 uyarı" in w.fit_btn.text() and len(w.fit_checks) >= 5
    m = w.show_fit_menu()
    assert any("Desteksiz nesne" in a.text() for a in m.actions())
    m.close()
    w._fit_action("repair")
    assert w.show_thin and w.tool_panel.title.text() == "Otomatik Onar"


def test_collision_uses_true_footprint():
    import numpy as np
    from hephaistos.core.printability import colliding_pairs
    ring = trimesh.creation.annulus(r_min=8, r_max=12, height=3)
    ring.apply_translation((50, 50, 1.5))
    inner = trimesh.creation.box((6, 6, 6)); inner.apply_translation((50, 50, 3))      # delikte: çakışmaz
    hit = trimesh.creation.box((6, 6, 6)); hit.apply_translation((60, 50, 3))          # halka duvarında
    far = trimesh.creation.box((6, 6, 6)); far.apply_translation((90, 50, 3))
    objs = [SceneObject("halka", ring), SceneObject("iç", inner), SceneObject("duvar", hit), SceneObject("uzak", far)]
    assert colliding_pairs(objs) == [("halka", "duvar")]
    other = SceneObject("öbür plaka", hit.copy(), np.eye(4), plate=1)
    assert colliding_pairs([objs[0], other]) == []                                     # farklı plaka
    c = {x.key: x for x in run_checks(objs, [True] * 4, None, None)}
    assert c["collision"].ok is False and "halka ↔ duvar" in c["collision"].text and c["collision"].tool == "arrange"


def test_large_cross_section_check():
    box = trimesh.creation.box((10, 10, 10)); box.apply_translation((50, 50, 5))
    o = [SceneObject("k", box)]
    big = {x.key: x for x in run_checks(o, [True], None, {"jumps": [], "max_area_mm2": 9000.0, "max_layer": 12})}
    assert big["large_area"].ok is False and "katman 12" in big["large_area"].text and big["large_area"].tool == "orient"
    ok = {x.key: x for x in run_checks(o, [True], None, {"jumps": [], "max_area_mm2": 900.0, "max_layer": 3})}
    assert ok["large_area"].ok and "large_area" not in {x.key for x in run_checks(o, [True], None, None)}
