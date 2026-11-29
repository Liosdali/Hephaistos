"""3B görünümün döner tabla davranışı (gerçek Viewport, ekransız)."""
import math
import os
import time

import numpy as np
import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent, QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.app.camera_rig import EL_LIMIT  # noqa: E402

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


def _mouse(kind, x, y, button=Qt.LeftButton, buttons=Qt.LeftButton, mods=Qt.NoModifier):
    p = QPointF(x, y)
    return QMouseEvent(kind, p, p, button, buttons, mods)


def _drag(v, path, button=Qt.LeftButton, mods=Qt.NoModifier):
    v.mousePressEvent(_mouse(QEvent.MouseButtonPress, *path[0], button, button, mods))
    for x, y in path[1:]:
        v.mouseMoveEvent(_mouse(QEvent.MouseMove, x, y, Qt.NoButton, button, mods))
    v.mouseReleaseEvent(_mouse(QEvent.MouseButtonRelease, *path[-1], button, Qt.NoButton, mods))


def _wait_anim(app, v, timeout=2.0):
    t = time.time()
    while v.animating() and time.time() - t < timeout:
        app.processEvents()
        time.sleep(0.01)


def _dir(v):
    p, f = np.array(v.camera.position), np.array(v.camera.focal_point)
    return (p - f) / np.linalg.norm(p - f)


def test_style_stays_turntable_through_picking_modes(vp):
    vp.enable_selection(lambda oid: None)
    vp.start_picking(lambda pt: None)
    vp.stop_picking()
    assert vp.iren.interactor.GetInteractorStyle().GetClassName() == "vtkInteractorStyleUser"


def test_diagonal_drags_never_roll_the_plate(vp):
    for _ in range(4):
        _drag(vp, [(300, 200), (360, 260), (420, 140), (250, 330)])
    assert np.allclose(vp.camera.up, (0, 0, 1), atol=1e-9)
    assert abs(math.asin(_dir(vp)[2])) <= EL_LIMIT + 1e-9


def test_shift_drag_snaps_to_15_degrees(vp):
    _drag(vp, [(300, 200), (337, 189)], mods=Qt.ShiftModifier)
    r = vp.rig()
    assert math.degrees(r.az) / 15 == pytest.approx(round(math.degrees(r.az) / 15), abs=1e-6)
    assert math.degrees(r.el) / 15 == pytest.approx(round(math.degrees(r.el) / 15), abs=1e-6)


def test_right_drag_pans_and_wheel_zooms(vp):
    f0 = np.array(vp.camera.focal_point)
    _drag(vp, [(300, 200), (340, 220)], button=Qt.RightButton)
    assert np.linalg.norm(np.array(vp.camera.focal_point) - f0) > 1
    d0 = vp.rig().dist
    ev = QWheelEvent(QPointF(320, 200), QPointF(320, 200), QPoint(0, 0), QPoint(0, 120), Qt.NoButton,
                     Qt.NoModifier, Qt.NoScrollPhase, False)
    vp.wheelEvent(ev)
    assert vp.rig().dist < d0


def test_views_and_cube_animate_to_direction(app, vp):
    vp.view("top", animate=False)
    assert _dir(vp)[2] == pytest.approx(math.sin(EL_LIMIT))
    vp.cube.face_clicked.emit("right")
    assert vp.animating()
    _wait_anim(app, vp)
    d = _dir(vp)
    assert d[0] > 0.9 and abs(d[1]) < 1e-6 and np.allclose(vp.camera.up, (0, 0, 1))


def test_double_click_moves_pivot_to_model(app, vp):
    box = trimesh.creation.box((40, 40, 40))
    box.apply_translation((VOL[0] / 2, VOL[1] / 2, 20))
    vp.set_object(1, box)
    vp.view("iso", animate=False)
    app.processEvents()
    f0 = np.array(vp.camera.focal_point)
    assert vp.set_pivot_at((vp.width() / 2, vp.height() / 2))
    _wait_anim(app, vp)
    f1 = np.array(vp.camera.focal_point)
    assert not np.allclose(f0, f1)
    # yeni merkez kutunun yüzeyinde
    lo, hi = box.bounds
    assert np.all(f1 >= lo - 0.5) and np.all(f1 <= hi + 0.5)
    assert not vp.set_pivot_at((2, 2))                # boşluğa çift tık: değişmez


def test_real_double_click_event_starts_pivot_animation(app, vp):
    """Qt çift tıkta basma olayını da çağırır; basma işleyicisi geçişi durdurmamalı."""
    box = trimesh.creation.box((40, 40, 40))
    box.apply_translation((VOL[0] / 2, VOL[1] / 2, 20))
    vp.set_object(1, box)
    vp.view("iso", animate=False)
    x, y = vp.width() / 2, vp.height() / 2
    vp.mouseDoubleClickEvent(_mouse(QEvent.MouseButtonDblClick, x, y))
    vp.mouseReleaseEvent(_mouse(QEvent.MouseButtonRelease, x, y, Qt.LeftButton, Qt.NoButton))
    assert vp.animating()
    _wait_anim(app, vp)
    lo, hi = box.bounds
    f = np.array(vp.camera.focal_point)
    assert np.all(f >= lo - 0.5) and np.all(f <= hi + 0.5)
