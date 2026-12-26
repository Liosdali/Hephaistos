"""Diskteki .goo dosyasını DİLİMLEME ekranında gezme (salt okunur)."""
import os
import time

import numpy as np
import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.app import main_window as MW  # noqa: E402
from hephaistos.core import profiles  # noqa: E402
from hephaistos.core.formats import goo as G  # noqa: E402
from hephaistos.core.slicing.export_goo import export_goo  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def box_goo(tmp_path_factory):
    m = trimesh.creation.box((40, 10, 1))
    m.apply_translation((60, 30, 0.5))                       # plakanın sol ön çeyreği: ters görüntü fark edilir
    p = tmp_path_factory.mktemp("g") / "kutu.goo"
    export_goo(m, p, profiles.printer(), profiles.resin())
    return p


@pytest.fixture
def win(app):
    w = MW.MainWindow(use_3d=False)
    yield w
    w.dirty = False
    w.close()


def test_lit_pixels_matches_bitmap(box_goo):
    g = G.GooFile.read(box_goo)
    for i in (0, 10, 19):
        assert G.lit_pixels(g.layers[i].data) == np.count_nonzero(g.layer_bitmap(i)) > 0


def test_goo_file_is_browsed_without_touching_scene(win, box_goo):
    win.scene.add("k", trimesh.creation.box((5, 5, 2)))
    win._history_changed()
    dirty, sv = win.dirty, win.slice_view
    sv.open_goo(box_goo, block=True)
    assert not sv.isHidden() and not sv.file_back.isHidden() and "kutu.goo" in sv.file_label.text()
    assert sv.export_btn.isHidden() and sv.slider.maximum() == 19 and not sv.export_btn.isEnabled() and not sv.export_all_btn.isEnabled()
    assert sv.areas[5] == pytest.approx(400, rel=0.01) and "Boş katman" not in sv.warnings.text()
    sv.slider.setValue(0)
    assert "1 / 20" in sv.layer_info.text() and "0.050 mm" in sv.layer_info.text()
    ys, xs = np.nonzero(sv.goo_image(5)[2:-2, 2:-2, 0] > 200)
    h, w = sv.goo_image(5).shape[:2]
    vol = win.printer.build_volume
    assert xs.mean() / w * vol[0] == pytest.approx(60, abs=1) and (1 - ys.mean() / h) * vol[1] == pytest.approx(30, abs=1)
    win._module_changed(0)
    win._module_changed(1)
    assert sv.goo is not None                                # sekme değişince dosya kapanmaz
    assert win.dirty == dirty and len(win.scene.objects) == 1
    sv.close_goo()
    assert sv.sr.n_layers == 40 and sv.export_btn.isEnabled() and not sv.export_btn.isHidden() and sv.file_back.isHidden()


def test_blank_layer_is_reported(win, box_goo, tmp_path):
    g = G.GooFile.read(box_goo)
    g.layers[7].data = G.encode_layer(np.zeros((g.height, g.width), np.uint8))
    g.write(tmp_path / "bos.goo")
    win.slice_view.open_goo(tmp_path / "bos.goo", block=True)
    assert "Boş katman: 1 (ilk: 8)" in win.slice_view.warnings.text()


def test_broken_goo_shows_message_and_returns_to_scene(win, tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(MW.QMessageBox, "warning", lambda *a: seen.append(a[2]))
    (tmp_path / "bozuk.goo").write_bytes(b"xx" * 500)
    win.slice_view.open_goo(tmp_path / "bozuk.goo", block=True)
    assert "bozuk.goo" in seen[0] and win.slice_view.goo_path is None and win.slice_view.file_back.isHidden()


def test_dropped_goo_opens_in_background(win, app, box_goo):
    win.load_paths([box_goo])
    sv, t0 = win.slice_view, time.time()
    while sv.goo is None and time.time() - t0 < 30:
        app.processEvents()
        time.sleep(0.01)
    assert sv.goo is not None and not win.scene.objects
    win.on_tool("slice")                                     # Dilimle: dosyadan çıkar, sahneye döner
    assert sv.goo_path is None
