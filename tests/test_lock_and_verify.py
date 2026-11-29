"""Nesne kilitleme (19.12) ve kayıt sonrası proje doğrulaması (19.13)."""
import os
import zipfile

import numpy as np
import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.core import prepare as PR  # noqa: E402
from hephaistos.core import project  # noqa: E402

VOL = (218.88, 122.88, 260.0)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _win(tmp_path):
    from hephaistos.app.main_window import MainWindow
    p = tmp_path / "b.stl"
    trimesh.creation.box((10, 10, 10)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p, p])
    return w


def test_locked_object_stays_put(app, tmp_path):
    w = _win(tmp_path)
    a, b = w.scene.objects
    w.obj_list.item(0).setSelected(True)
    w.toggle_locked()
    assert a.locked and not b.locked and w.obj_list.item(0).text().startswith("🔒")
    m = a.matrix.copy()
    w.arrange_plate()
    w.auto_orient()
    w.drop_selected_to_plate()
    w.on_tool("move")
    assert all(o is not a for o in w.transform_panel.objects())
    assert np.allclose(a.matrix, m)
    lo_a, hi_a = a.world_bounds()
    lo_b, hi_b = b.world_bounds()
    assert hi_b[0] <= lo_a[0] or hi_a[0] <= lo_b[0] or hi_b[1] <= lo_a[1] or hi_a[1] <= lo_b[1]   # çakışma yok
    w.undo(); w.undo(); w.undo(); w.undo()
    assert not a.locked                                                     # kilit de geri alınır
    path = tmp_path / "p.hep"
    a.locked = True
    project.save(w.scene, path)
    sc, _ = project.load(path)
    assert [o.locked for o in sc.objects] == [True, False]


def test_prepare_keeps_locked_position():
    from hephaistos.core.scene import SceneObject
    box = trimesh.creation.box((10, 10, 10))
    box.apply_translation((0, 0, 5))
    a = SceneObject("a", box, np.array(trimesh.transformations.translation_matrix((60, 60, 0))), locked=True)
    b = SceneObject("b", box, np.array(trimesh.transformations.translation_matrix((62, 60, 0))))
    res = PR.run([a, b], [], VOL, 1, 0, PR.PrepareSettings(repair=False, support=False))
    assert np.allclose(res.states[0]["matrix"], a.matrix)
    xb = trimesh.transform_points(box.vertices, res.states[1]["matrix"])[:, 0]
    assert xb.min() >= 65 + 2 * PR.BASE_MARGIN - 1e-6 or xb.max() <= 55 - 2 * PR.BASE_MARGIN + 1e-6


def test_save_verifies_and_keeps_old_file_on_corruption(tmp_path, monkeypatch):
    from hephaistos.core.scene import Scene
    from hephaistos.core import profiles
    sc = Scene(profiles.printer())
    sc.add("k", trimesh.creation.box((5, 5, 5)))
    path = tmp_path / "x.hep"
    project.save(sc, path)
    assert project.verify(path) == 1
    old = path.read_bytes()
    bad = tmp_path / "bad.hep"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("project.json", '{"objects":[{"mesh":"meshes/0.npz"}]}')
    with pytest.raises(ValueError, match="eksik"):
        project.verify(bad)

    def broken(p):
        raise ValueError("bozuk kayıt: test")

    monkeypatch.setattr(project, "verify", broken)
    sc.add("k2", trimesh.creation.box((5, 5, 5)))
    with pytest.raises(ValueError):
        project.save(sc, path)
    assert path.read_bytes() == old and not list(tmp_path.glob("*.tmp"))       # eski dosya korunur
