import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.app.camera_rig import DIRS, EL_LIMIT  # noqa: E402
from hephaistos.app.view_cube import ViewCube, visible_faces  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _angles(name):
    x, y, z = DIRS[name]
    n = math.sqrt(x * x + y * y + z * z)
    return math.atan2(y, x), max(-EL_LIMIT, min(EL_LIMIT, math.asin(z / n)))


def test_iso_shows_top_front_right():
    faces = visible_faces(*_angles("iso"), 96)
    assert {f[0] for f in faces} == {"top", "front", "right"}
    depths = [f[2] for f in faces]
    assert depths == sorted(depths)                     # arkadan öne çizim sırası


def test_center_of_top_view_is_top(app):
    c = ViewCube()
    c.resize(96, 96)
    c.set_orientation(*_angles("top"))
    assert c.face_at(QPointF(48, 48)) == "top"
    assert c.face_at(QPointF(1, 1)) is None              # boş köşe


def test_click_emits_face_name(app):
    c = ViewCube()
    c.resize(96, 96)
    c.set_orientation(*_angles("front"))
    got = []
    c.face_clicked.connect(got.append)
    QTest.mouseClick(c, Qt.LeftButton, pos=c.rect().center())
    assert got == ["front"]
    c.grab()                                             # çizim hatasız (offscreen)
