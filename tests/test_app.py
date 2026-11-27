import os

import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.app.main_window import MainWindow, TOOLS  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_window_layout(app):
    w = MainWindow(use_3d=False)
    w.show()
    assert w.windowTitle() == "Hephaistos"
    assert list(w.tool_buttons) == [k for k, _, _ in TOOLS]
    assert w.module_group.button(0).isChecked()
    assert "Saturn 3 Ultra" in w.info.text()
    w.close()


def test_load_and_stats(app, tmp_path):
    p = tmp_path / "kup.stl"
    trimesh.creation.box((20, 20, 20)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    s = w.stats()
    assert s["objects"] == 1
    assert s["ml"] == pytest.approx(8.0)
    assert s["layers"] == 400  # 20 mm / 0.05 = 400 (ceil(400 - 0.5))
    assert w.obj_list.count() == 1
    assert "kup" in w.title_label.text()
    w.close()


def test_multiple_objects_stats(app, tmp_path):
    paths = []
    for i, size in enumerate([(10, 10, 10), (20, 5, 30)]):
        p = tmp_path / f"m{i}.stl"
        trimesh.creation.box(size).export(p)
        paths.append(p)
    w = MainWindow(use_3d=False)
    w.load_paths(paths)
    s = w.stats()
    assert s["objects"] == 2
    assert s["ml"] == pytest.approx(4.0)
    assert s["size"][2] == pytest.approx(30)
    w.close()


def test_undo_import_and_drop(app, tmp_path):
    p = tmp_path / "k.stl"
    trimesh.creation.box((10, 10, 10)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    o = w.scene.objects[0]
    o.matrix[2, 3] += 15  # havaya kaldır
    w.on_tool("onplate")
    assert o.world_bounds()[0][2] == pytest.approx(0)
    w.undo()
    assert o.world_bounds()[0][2] == pytest.approx(15)
    w.undo()
    assert w.scene.objects == []
    w.redo()
    assert w.scene.objects == [o]
    w.close()


def test_auto_orient_tool(app, tmp_path):
    p = tmp_path / "levha.stl"
    trimesh.creation.box((30, 30, 1.5)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    o = w.scene.objects[0]
    h0 = o.world_bounds()[1][2]
    w.on_tool("orient")
    lo, hi = o.world_bounds()
    assert hi[2] > h0 * 3 and lo[2] == pytest.approx(0, abs=1e-6)  # dik/eğik konuma geçti
    assert "puan" in w.hint.text()
    w.undo()
    assert o.world_bounds()[1][2] == pytest.approx(h0)
    w.close()


def test_plates(app):
    w = MainWindow(use_3d=False)
    w.add_plate()
    assert w.scene.plate_count == 2 and w.current_plate == 1
    w.close()


def test_import_arranges_and_duplicate(app, tmp_path):
    from hephaistos.core.arrange import overlaps
    paths = []
    for i in range(3):
        p = tmp_path / f"k{i}.stl"
        trimesh.creation.box((20, 20, 5)).export(p)
        paths.append(p)
    w = MainWindow(use_3d=False)
    w.load_paths(paths)
    assert not overlaps(w.scene.objects)
    w.on_tool("duplicate")
    assert len(w.scene.objects) == 4 and not overlaps(w.scene.objects)
    w.close()


def test_arrange_overflow_creates_plate_tabs(app, tmp_path):
    p = tmp_path / "b.stl"
    trimesh.creation.box((70, 55, 5)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p] * 8)
    assert w.scene.plate_count >= 2
    assert w.plate_group.button(1) is not None
    w.close()


def test_switch_plate_filters_objects(app, tmp_path):
    p = tmp_path / "b.stl"
    trimesh.creation.box((70, 55, 5)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p] * 8)
    n0 = w.obj_list.count()
    w.switch_plate(1)
    assert w.current_plate == 1 and w.obj_list.count() == len(w.scene.on_plate(1))
    assert n0 + w.obj_list.count() <= 8
    w.close()


def test_save_open_project_and_autosave(app, tmp_path, monkeypatch):
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    from hephaistos.core import project as P
    p = tmp_path / "k.stl"
    trimesh.creation.box((10, 10, 10)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p, p])
    assert w.dirty
    w.autosave()
    assert P.has_recovery()
    out = tmp_path / "proje.hep"
    w.save_project(out)
    assert not w.dirty and not P.has_recovery()
    w.close()
    w2 = MainWindow(use_3d=False)
    w2.load_paths([out])
    assert len(w2.scene.objects) == 2 and "proje" in w2.title_label.text()
    assert not w2.dirty
    w2.close()
