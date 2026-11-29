"""Baskı simülasyonu (19.11): DİLİMLEME'de katmanları oynat."""
import os

import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_play_advances_and_stops_at_end(app, tmp_path):
    from hephaistos.app.main_window import MainWindow
    b = trimesh.creation.box((10, 10, 3))
    p = tmp_path / "b.stl"
    b.export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    w._module_changed(1)
    sv = w.slice_view
    n = sv.slider.maximum()
    assert n > 20
    sv.play_speed.setCurrentIndex(sv.play_speed.findData(20))
    sv.play_btn.setChecked(True)                      # sondaydı → baştan başlar
    assert sv.slider.value() == 0 and sv._play_timer.isActive() and "Durdur" in sv.play_btn.text()
    sv.play_step()
    assert sv.slider.value() == 20
    while sv.play_btn.isChecked():
        sv.play_step()
    assert sv.slider.value() == n and not sv._play_timer.isActive() and sv.play_btn.text() == "▶ Oynat"
    sv.play_btn.setChecked(True)
    w._module_changed(0)                              # sekmeden çıkınca durur
    assert not sv.play_btn.isChecked()
