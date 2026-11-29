"""Dik izdüşüm görünümü (19.17, 04 #11)."""
import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

VOL = (218.88, 122.88, 260.0)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_ortho_toggle_keeps_zoom(app):
    from hephaistos.app.camera_rig import Turntable
    from hephaistos.app.viewport import Viewport
    v = Viewport(None, VOL)
    v.resize(320, 240)
    v.show()
    app.processEvents()
    try:
        v.set_ortho(True)
        assert v.camera.GetParallelProjection() and v.ortho_btn.isChecked()
        r = v.rig()
        half = math.tan(math.radians(v.camera.GetViewAngle() / 2))
        assert v.camera.GetParallelScale() == pytest.approx(r.dist * half, rel=1e-3)
        v._apply(Turntable(r.target, r.az, r.el, r.dist / 2))           # yakınlaştırma
        assert v.camera.GetParallelScale() == pytest.approx(r.dist / 2 * half, rel=1e-3)
        v.ortho_btn.click()
        assert not v.camera.GetParallelProjection()
    finally:
        v.close()
