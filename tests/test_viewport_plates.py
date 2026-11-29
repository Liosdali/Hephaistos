"""Çoklu plaka Y2: plakalar yan yana, etkin plaka odakta (gerçek Viewport, ekransız)."""
import os

import numpy as np
import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.app import theme  # noqa: E402

VOL = (218.88, 122.88, 260.0)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def vp(app):
    from hephaistos.app.viewport import Viewport
    v = Viewport(None, VOL)
    v.resize(640, 400)
    v.show()
    app.processEvents()
    yield v
    v.close()


def _box(x=50, y=40):
    b = trimesh.creation.box((20, 20, 20))
    b.apply_translation((x, y, 10))
    return b


def _rgb(c):
    return tuple(round(v, 3) for v in QColor(c).getRgbF()[:3])


def _col(actor):
    return tuple(round(v, 3) for v in tuple(actor.prop.color)[:3])


def test_plates_side_by_side(vp):
    from hephaistos.app.viewport import PLATE_GAP
    vp.set_plates(3, 0)
    assert vp.plate_offset(2) == pytest.approx(2 * (VOL[0] + PLATE_GAP))
    for i in range(3):
        assert f"plate{i}" in vp.actors and f"volume{i}" in vp.actors
    vp.set_plates(2, 0)
    assert "plate2" not in vp.actors and "volume2" not in vp.actors


def test_objects_offset_and_dimmed_by_plate(vp):
    vp.set_plates(3, 0)
    vp.set_object(1, _box(), plate=0, sig="a")
    vp.set_object(2, _box(), plate=2, sig="b")
    assert vp.object_sig(2) == "b"
    assert vp._actors[2][0].position[0] == pytest.approx(vp.plate_offset(2))
    assert _col(vp._actors[2][0]) == _rgb(theme.MODEL_DIM)
    assert vp._actors[2][0].prop.opacity < 1
    vp.set_active_plate(2, animate=False)
    assert vp.camera.focal_point[0] == pytest.approx(vp.plate_offset(2) + VOL[0] / 2)
    assert _col(vp._actors[2][0]) == _rgb(theme.MODEL)
    assert vp._actors[1][0].prop.opacity < 1                     # plaka 1 artık soluk
    vp.set_selected({2})
    assert _col(vp._actors[2][0]) == _rgb(theme.MODEL_SELECTED)


def test_picked_points_map_back_to_active_plate(vp):
    vp.set_plates(3, 1)
    off = vp.plate_offset(1)
    assert np.allclose(vp.to_plate(np.array([off + 50, 20, 3])), [50, 20, 3])
    assert vp.to_plate(np.array([vp.plate_offset(0) + 50, 20, 3])) is None      # başka plaka: yok say
    got = []
    cb = vp._wrap_pick(got.append)
    cb(np.array([off + 10, 5, 1]))
    cb(np.array([vp.plate_offset(2) + 10, 5, 1]))
    assert len(got) == 1 and np.allclose(got[0], [10, 5, 1])


def test_measure_drawn_on_active_plate(vp):
    vp.set_plates(2, 1)
    vp.show_measure([(10, 10, 0), (30, 10, 0)])
    b = vp.actors["m_pts"].GetBounds()
    assert b[0] == pytest.approx(vp.plate_offset(1) + 10, abs=1.0)


def test_click_on_other_plate_floor_activates_it(vp, monkeypatch):
    vp.set_plates(3, 0)
    got = []
    vp.on_plate_clicked = got.append
    target = np.array([vp.plate_offset(2) + 100, 60, 0.0])
    monkeypatch.setattr(vp, "screen_ray", lambda xy: (target + [0, 0, 200], np.array([0, 0, -1.0])))
    p = QPointF(200, 200)
    vp.mousePressEvent(QMouseEvent(QEvent.MouseButtonPress, p, p, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
    vp.mouseReleaseEvent(QMouseEvent(QEvent.MouseButtonRelease, p, p, Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
    assert got == [2]


def test_frame_all_covers_every_plate(vp):
    vp.set_plates(3, 1)
    vp.frame_all(animate=False)
    span = vp.plate_offset(2) + VOL[0]
    assert vp.camera.focal_point[0] == pytest.approx(span / 2, abs=1.0)
    assert vp.rig().dist >= span


def test_views_center_on_active_plate(vp):
    vp.set_plates(2, 1)
    vp.view("front", animate=False)
    assert vp.camera.focal_point[0] == pytest.approx(vp.plate_offset(1) + VOL[0] / 2)
