"""Destek seçip silme (onaylı tasarım A — https://claude.ai/artifact/41T77FTTAA8Dya8iwQbyb1).

Elle düzenle → Seç kipi: desteğe tık → seçilir, Ctrl+tık ekle/çıkar, Shift+sürükle kutu, Ctrl+A tümü,
Delete seçilenleri tek geri-al adımıyla siler, Esc seçimi bırakır. Nokta ekleme ayrı kipte.
"""
import os

import numpy as np
import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

VOL = (218.88, 122.88, 260.0)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _plank():
    """Havada duran yatay levha: altı tamamen çıkıntı → düzenli bir çubuk ızgarası."""
    m = trimesh.creation.box((12, 6, 2))
    m.apply_translation((0, 0, 8))
    return m


def _win(tmp_path, monkeypatch):
    from hephaistos.app.main_window import MainWindow
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    p = tmp_path / "plank.stl"
    _plank().export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    w.on_tool("support")
    sp = w.support_panel
    sp.run()
    sp.edit_btn.setChecked(True)
    return w, sp, w.scene.objects[0]


def test_bar_paths_follow_each_support():
    from hephaistos.core.supports.base import auto_support
    from hephaistos.core.supports.geometry import bar_paths
    lifted, res = auto_support(_plank())
    paths = bar_paths(res.structure)
    assert len(paths) == len(res.structure.bars) > 0
    for anchor, line in paths:
        assert np.allclose(line[0], anchor) and line[-1][2] < line[0][2]          # uçtan aşağı iner
        assert np.min(np.linalg.norm(res.anchors.points - anchor, axis=1)) < 1e-6   # bir temas noktasına ait


def test_edit_mode_defaults_to_select_and_click_selects_support(app, tmp_path, monkeypatch):
    w, sp, o = _win(tmp_path, monkeypatch)
    assert sp.edit_mode == "select" and not sp.select_box_widget.isHidden()
    pts = sp.world_anchors(o).points
    i = int(np.argmin(pts[:, 0] + pts[:, 1]))
    a = pts[i]
    n_before, h = len(o.anchors), len(w.history.history())
    sp.click_select(a + (0, 0, -3.0), toggle=False)            # gövdenin üstüne tık (uçtan 3 mm aşağı)
    assert sp.selected_indices() == [i] and "1 destek seçili" in sp.sel_label.text()
    assert len(o.anchors) == n_before and len(w.history.history()) == h         # seçim sahneyi değiştirmez
    j = int(np.argmax(pts[:, 0] + pts[:, 1]))
    sp.click_select(pts[j], toggle=True)                        # Ctrl+tık: ekle
    assert sp.selected_indices() == sorted([i, j])
    sp.click_select(pts[j], toggle=True)                        # Ctrl+tık: çıkar
    assert sp.selected_indices() == [i]
    sp.click_select(np.array([500.0, 500.0, 0.0]), toggle=False)  # boşluğa tık: seçim temizlenir
    assert sp.selected_indices() == []


def test_delete_selected_removes_exactly_those_in_one_step(app, tmp_path, monkeypatch):
    w, sp, o = _win(tmp_path, monkeypatch)
    pts = sp.world_anchors(o).points
    order = np.argsort(pts[:, 0])
    pick = [int(order[0]), int(order[-1])]
    for k in pick:
        sp.click_select(pts[k], toggle=True)
    gone = pts[pick]
    n_before, h = len(o.anchors), len(w.history.history())
    assert sp.delete_selected() is True
    assert sp.wait(120)
    left = sp.world_anchors(o).points
    assert len(left) == n_before - 2
    for g in gone:
        assert np.min(np.linalg.norm(left - g, axis=1)) > 1e-3
    assert w.history.history()[h:] == ["destek sil (2)"] and sp.selected_indices() == []
    w.undo()
    assert len(o.anchors) == n_before


def test_box_select_all_and_escape(app, tmp_path, monkeypatch):
    w, sp, o = _win(tmp_path, monkeypatch)
    pts = sp.world_anchors(o).points
    project = lambda p: np.asarray(p, float)[:, :2] * 10.0      # sahte ekran izdüşümü (x, y → piksel)
    mid = float(np.median(pts[:, 0]))
    sp.select_box((0, 0, mid * 10.0, 10_000), add=False, project=project)
    want = sorted(int(k) for k in np.nonzero(pts[:, 0] <= mid)[0])
    assert sp.selected_indices() == want
    sp.select_all()
    assert len(sp.selected_indices()) == len(pts)
    w.escape()                                                  # Esc önce seçimi bırakır, paneli kapatmaz
    assert sp.selected_indices() == [] and not w.tool_panel.isHidden()


def test_add_mode_keeps_old_click_behaviour(app, tmp_path, monkeypatch):
    w, sp, o = _win(tmp_path, monkeypatch)
    sp.mode_add.click()
    assert sp.edit_mode == "add" and sp.select_box_widget.isHidden()
    n = len(o.anchors)
    lo, hi = o.world_bounds()
    sp.add_point([(lo[0] + hi[0]) / 2 + 0.3, (lo[1] + hi[1]) / 2 + 0.3, lo[2]])
    assert len(o.anchors) == n + 1


def test_selection_resets_when_anchors_change(app, tmp_path, monkeypatch):
    w, sp, o = _win(tmp_path, monkeypatch)
    sp.click_select(sp.world_anchors(o).points[0], toggle=False)
    assert sp.selected_indices()
    sp.run()                                                    # destek yeniden üretildi: eski indeksler geçersiz
    assert sp.selected_indices() == []


def test_viewport_projection_and_selection_overlay(app):
    from hephaistos.app.viewport import Viewport
    v = Viewport(None, VOL)
    v.resize(400, 300)
    v.show()
    app.processEvents()
    try:
        p = np.array([[100.0, 60.0, 10.0]])
        xy = v.project_points(p)[0]
        o, d = v.screen_ray(xy)
        t = np.dot(p[0] - o, d)
        assert np.linalg.norm(o + d * t - p[0]) < 0.05                       # izdüşüm ↔ ekran ışını tutarlı
        v.show_support_selection([np.array([[1, 1, 5.0], [1, 1, 0.0]])], plate=0)
        assert "sup_sel" in v.renderer.actors
        v.clear_support_selection()
        assert "sup_sel" not in v.renderer.actors
    finally:
        v.close()
