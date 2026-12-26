"""2026-12-26 denetiminde bulunan hataların testleri (her test düzeltmeden önce kırmızıydı)."""
import os
import time

import numpy as np
import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.app import main_window as MW  # noqa: E402
from hephaistos.core import profiles  # noqa: E402
from hephaistos.core import transform as T  # noqa: E402
from hephaistos.core.commands import SetMatrices  # noqa: E402
from hephaistos.core.scene import Scene, SceneObject  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(app):
    w = MW.MainWindow(use_3d=False)
    yield w
    w.dirty = False
    w.close()


def add(w, mesh, name="k"):
    o = w.scene.add(name, mesh)
    w._history_changed()
    return o


def box_at(size, at=(0, 0, 0)):
    b = trimesh.creation.box(size)
    b.apply_translation(at)
    return b


def open_box(size=20):
    m = trimesh.creation.box((size,) * 3)
    m.update_faces(np.arange(12) != 0)
    return m


def supported_sphere(w):
    o = add(w, trimesh.creation.icosphere(subdivisions=3, radius=8))
    w.support_panel.run()
    return o


def test_rotated_part_is_sliced_again(win):
    o = add(win, trimesh.creation.box((40, 10, 1)))
    win.slice_view.load(block=True)
    win.history.push(SetMatrices([o], [T.rotate(o, "z", 90)], "döndür"))    # köşe toplamı değişmez
    win.slice_view.load(block=True)
    seg = win.slice_view.sr.layer_segments(5)
    assert np.ptp(seg[:, 0]) == pytest.approx(10, abs=0.01) and np.ptp(seg[:, 1]) == pytest.approx(40, abs=0.01)


def test_old_slice_is_not_exported_while_slicing(win, app, tmp_path):
    sv = win.slice_view
    add(win, trimesh.creation.box((10, 10, 1)))
    win.scene.plate_count = 2
    sv.load(block=True)
    add(win, trimesh.creation.box((5, 5, 2)), "k2")
    sv.load(block=False)
    assert not sv.export_btn.isEnabled() and not sv.export_all_btn.isEnabled()
    assert sv.export_jobs(tmp_path / "a.goo", only_current=True)[0][2] is None
    t0 = time.time()
    while sv.sr is None and time.time() - t0 < 30:
        app.processEvents()
        time.sleep(0.01)
    assert sv.sr.n_layers == 40 and sv.export_btn.isEnabled() and sv.export_all_btn.isEnabled()
