"""Tek Tık Hazırla paneli (19.5, tasarım A): araç çubuğu, arka planda çalıştırma, tek geri-al, ayar hatırlama."""
import os

import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.app.main_window import MainWindow  # noqa: E402
from hephaistos.core import prepare as PR  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _t_model(tmp_path):
    stem = trimesh.creation.box((4, 4, 10)); stem.apply_translation((0, 0, 5))
    top = trimesh.creation.box((16, 4, 2)); top.apply_translation((0, 0, 11))
    p = tmp_path / "t.stl"
    trimesh.util.concatenate([stem, top]).export(p)
    return p


def test_prepare_panel_runs_pipeline_as_one_undo_step(app, tmp_path, monkeypatch):
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    w = MainWindow(use_3d=False)
    w.load_paths([_t_model(tmp_path)])
    o = w.scene.objects[0]
    w.on_tool("prepare")
    pp = w.prepare_panel
    assert not pp.isHidden() and w.tool_panel.title.text() == "Tek Tık Hazırla"
    assert w.tool_buttons["prepare"].isChecked() and "1 nesne" in pp.subtitle.text()
    pp.checks["orient"].setChecked(False)        # T modeli yönlendirmeden destek ister
    pp.checks["slice"].setChecked(False)
    n_hist = len(w.history.history())
    res = pp.run()
    assert res is not None and o.supports is not None
    assert w.history.history()[n_hist:] == ["tek tık hazırla"]                 # tek geri-al adımı
    assert pp.status["support"].text().startswith("✓") and pp.status["orient"].text() == "atla"
    assert "çubuk" in pp.info.text() and pp.run_btn.text() == "Başlat"
    w.undo()
    assert o.supports is None
    # ayarlar hatırlanır: yeni pencere aynı işaretlerle açılır
    w2 = MainWindow(use_3d=False)
    assert not w2.prepare_panel.checks["orient"].isChecked() and w2.prepare_panel.checks["support"].isChecked()


def test_prepare_with_slice_opens_slicing_tab(app, tmp_path, monkeypatch):
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    w = MainWindow(use_3d=False)
    w.load_paths([_t_model(tmp_path)])
    pp = w.prepare_panel
    for k in ("repair", "orient", "support"):
        pp.checks[k].setChecked(False)           # yalnız Diz + Dilimle: hızlı
    assert pp.run() is not None
    assert w.module_group.button(1).isChecked() and pp.status["slice"].text().startswith("✓")


def test_prepare_stop_leaves_scene_unchanged(app, tmp_path, monkeypatch):
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    w = MainWindow(use_3d=False)
    w.load_paths([_t_model(tmp_path)])
    o = w.scene.objects[0]
    m0 = o.matrix.copy()

    def cancelled(*a, **k):
        raise PR.Cancelled()

    monkeypatch.setattr(PR, "run", cancelled)
    n_hist = len(w.history.history())
    assert w.prepare_panel.run() is None
    assert "Durduruldu" in w.prepare_panel.info.text() and len(w.history.history()) == n_hist
    assert (o.matrix == m0).all() and o.supports is None


def test_prepare_shortcut_and_toolbar_order(app, monkeypatch, tmp_path):
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    w = MainWindow(use_3d=False)
    keys = list(w.tool_buttons)
    assert keys.index("prepare") == keys.index("slice") - 1 == keys.index("support") + 1
    assert w.tool_shortcuts["P"] == "prepare" and "(P)" in w.tool_buttons["prepare"].toolTip()
