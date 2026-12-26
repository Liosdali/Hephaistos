"""Desteksiz bölge fırçası: işaret, otomatik destek, tek tık hazırla, kayıt, kopya."""
import os

import numpy as np
import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.app import main_window as MW  # noqa: E402
from hephaistos.core import transform as T  # noqa: E402
from hephaistos.core.commands import SetMatrices  # noqa: E402
from hephaistos.core.supports import regions as RG  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(app):
    w = MW.MainWindow(use_3d=False)
    yield w
    w.dirty = False
    w.close()


@pytest.fixture
def slab(win):
    """Alt yüzü tümüyle destek isteyen levha; sol alt yarısı boyanacak."""
    o = win.scene.add("levha", trimesh.creation.box((20, 20, 2)))
    o.matrix = T.translate(o, (0, 0, -o.world_bounds()[0][2]))
    win._history_changed()
    return o


def paint(win, o, at, r=4.0, erase=False):
    sp = win.support_panel
    sp.region_radius.setValue(r)
    sp.region_brush(np.asarray(at, float), erase, False, oid=o.id)
    sp.region_brush(None, erase, True)


def anchor_dist(o, local):
    """Temas noktalarının modeldeki (yerel) bir noktaya en kısa uzaklığı."""
    return np.linalg.norm(o.anchors.points - local, axis=1).min()


def test_painted_area_gets_no_support_and_is_undoable(win, slab):
    c = slab.world_bounds().mean(axis=0)
    p = np.array([c[0], c[1], 0])
    local = trimesh.transform_points([p], np.linalg.inv(slab.matrix))[0]
    win.support_panel.run()
    assert anchor_dist(slab, local) < 4
    win.history.undo()
    paint(win, slab, p)
    assert len(slab.no_support) == 1
    win.support_panel.run()
    assert len(slab.anchors) > 0 and anchor_dist(slab, local) > 4
    win.history.undo()
    win.history.undo()
    assert slab.no_support is None


def test_region_follows_model_and_project(win, slab, tmp_path):
    from hephaistos.core import project as P
    lo = slab.world_bounds()[0]
    paint(win, slab, lo + (3, 3, 0))
    win.history.push(SetMatrices([slab], [T.rotate(slab, "z", 180)], "döndür"))
    hi = slab.world_bounds()[1]
    P.save(win.scene, tmp_path / "a.hep")
    o = P.load(tmp_path / "a.hep")[0].objects[0]
    w = RG.to_world(o.no_support, o.matrix)
    assert w[0] == pytest.approx([hi[0] - 3, hi[1] - 3, 0, 4], abs=1e-4)
    o.matrix = T.scale(o, (2, 2, 2))
    assert RG.to_world(o.no_support, o.matrix)[0, 3] == pytest.approx(8)
    win.select_object(slab.id)
    win.duplicate_selected()
    assert all(x.no_support is not None for x in win.scene.objects) and len(win.scene.objects) == 2


def test_erase_clear_and_support_surface(win, slab):
    lo = slab.world_bounds()[0]
    paint(win, slab, lo + (3, 3, 0))
    paint(win, slab, lo + (15, 15, 0))
    paint(win, slab, lo + (15, 15, 0))                       # aynı yer yeniden: yığılmaz
    assert len(slab.no_support) == 2
    paint(win, slab, lo + (3, 3, -4))                        # modelden uzak (destek yüzeyi): yok sayılır
    assert len(slab.no_support) == 2
    paint(win, slab, lo + (3, 3, 0), erase=True)
    assert len(slab.no_support) == 1
    assert win.support_panel.region_clear.isEnabled()
    win.support_panel.clear_regions()
    assert slab.no_support is None and not win.support_panel.region_clear.isEnabled()


def test_marked_island_is_reported(win):
    o = win.scene.add("küre", trimesh.creation.icosphere(subdivisions=3, radius=8))
    o.matrix = T.translate(o, (0, 0, -o.world_bounds()[0][2]))
    win._history_changed()
    c = o.world_bounds().mean(axis=0)
    paint(win, o, (c[0], c[1], 0), r=3)
    r = win.support_panel.run()
    assert len(r["islands"]) >= 1 and "desteksiz işaretlediğiniz bölgede" in win.support_panel.info.text()


def test_one_click_prepare_respects_region(win, slab):
    from hephaistos.core import prepare as PR
    c = slab.world_bounds().mean(axis=0)
    paint(win, slab, (c[0], c[1], 0))
    s = PR.PrepareSettings(repair=False, orient=False, arrange=False)
    st = PR.run([slab], [], win.printer.build_volume, 1, 0, s).states[0]
    d = np.linalg.norm(st["anchors"].points - slab.no_support[0, :3], axis=1)
    assert len(d) and d.min() > 4


def test_cut_parts_keep_region(win, slab):
    lo = slab.world_bounds()[0]
    paint(win, slab, lo + (3, 3, 0))
    win.select_object(slab.id)
    win.open_transform("cut")
    parts = win.panels["cut"].run()
    assert parts, win.panels["cut"].info.text()
    old = [o for o in win.scene.objects if o.no_support is not None]
    assert len(old) == 2
    assert any(np.allclose(o.no_support[0, :3] - o.mesh.bounds[0], (3, 3, 0), atol=0.01) for o in old)


def test_patch_covers_disc_on_coarse_triangles():
    m = trimesh.creation.box((40, 40, 4))
    p = RG.patch(m, [[0, 0, 2, 3]])
    assert p.area == pytest.approx(np.pi * 9, rel=0.08) and p.bounds[1][2] == pytest.approx(2.04)
    assert RG.patch(m, [[0, 0, 50, 3]]) is None


def test_modes_are_exclusive(win, slab):
    sp = win.support_panel
    win.on_tool("support")
    sp.run()
    sp.region_btn.setChecked(True)
    sp.edit_btn.setChecked(True)
    assert not sp.region_btn.isChecked()
    sp.region_btn.setChecked(True)
    assert not sp.edit_btn.isChecked()
    win.on_tool("support")                                   # panel kapanınca fırça kipi biter
    assert not sp.region_btn.isChecked()
