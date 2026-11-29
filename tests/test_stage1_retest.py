"""Aşama 1 yeniden testi (f8984a3) bulguları 7–13 + onaylı tasarımlar: ikon A, açılış B (halkalı adımlar),
yükleniyor C (üst şerit) — https://claude.ai/artifact/4bogKv1Pic8yJsF8mMmJUi"""
import os
import struct

import numpy as np
import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

VOL = (218.88, 122.88, 260.0)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _plank(x=0.0):
    m = trimesh.creation.box((12, 6, 2))
    m.apply_translation((x, 0, 8))
    return m


def _win(tmp_path, monkeypatch, n=1):
    from hephaistos.app.main_window import MainWindow
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    p = tmp_path / "plank.stl"
    _plank().export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p] * n)
    return w


def _viewport(app):
    from hephaistos.app.viewport import Viewport
    v = Viewport(None, VOL)
    v.resize(500, 400)
    v.show()
    app.processEvents()
    box = trimesh.creation.box((60, 60, 60))
    box.apply_translation((109, 61, 30))
    v.set_object(7, box, None, plate=0, sig=1)
    app.processEvents()
    return v


# ---------------------------------------------------------------- 7: tıklama 3B'de gerçekten işlesin
def test_viewport_click_picks_point_and_object_without_pyvista_picking(app):
    v = _viewport(app)
    try:
        c = v.project_points(np.array([[109.0, 61.0, 60.0]]))[0]
        pt = QPoint(int(c[0]), int(c[1]))
        w = v.interactor if hasattr(v, "interactor") else v
        got = []
        v.start_picking(lambda p: got.append(p))
        QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, pt)
        app.processEvents()
        assert len(got) == 1 and abs(got[0][2] - 60.0) < 0.5 and v.last_pick_oid == 7
        v.stop_picking()
        sel = []
        v.enable_selection(lambda oid: sel.append(oid))
        QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, pt)
        app.processEvents()
        assert sel == [7]
    finally:
        v.close()


def test_click_on_other_object_switches_edit_target_and_label(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch, n=2)
    w.on_tool("support")
    sp = w.support_panel
    sp.all_plates.setChecked(True)
    sp.run()
    a, b = w.scene.objects
    sp.edit_btn.setChecked(True)
    assert sp.edit_target() is a and a.name in sp.target_label.text()
    pb = sp.world_anchors(b).points[0]
    sp.view_picked(pb, b.id)                      # 3B'de b'nin desteğine tık
    assert sp.edit_target() is b and sp.selected_indices() == [0]
    assert b.name in sp.target_label.text()


def test_card_and_hint_stay_consistent_after_list_change(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch, n=2)
    w.on_tool("support")
    sp = w.support_panel
    sp.all_plates.setChecked(True)
    sp.run()
    sp.edit_btn.setChecked(True)
    sp.select_all()
    assert "destek seçili" in sp.sel_label.text() and "destek seçili" in w.hint.text()
    sp.view_picked(np.array([900.0, 900.0, 0.0]), None)   # boşluğa tık: seçim biter
    assert sp.sel_label.text() == "Seçili destek yok" and "destek seçili" not in w.hint.text()
    sp.select_all()
    w.obj_list.clearSelection()
    w.obj_list.item(1).setSelected(True)          # liste seçimi değişti → panel eşitlenir
    sp.all_plates.setChecked(False)
    assert sp.sel_label.text() == "Seçili destek yok" and "destek seçili" not in w.hint.text()


def test_prepare_supports_keep_real_paths(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch)
    o = w.scene.objects[0]
    pp = w.prepare_panel
    for k in ("orient", "repair", "slice"):
        pp.checks[k].setChecked(False)
    assert pp.run() is not None
    cache = w.support_panel._paths.get(id(o))
    assert cache is not None and cache[0]() is o.anchors and len(cache[1]) > 0


# ---------------------------------------------------------------- 8: ada gezgininde plaka adayı kapatmasın
def test_island_focus_makes_plate_translucent_and_restores(app):
    v = _viewport(app)
    try:
        v.focus_point((10, 20, 5), plate=0, animate=False)
        assert v.renderer.actors["plate0"].prop.opacity < 0.5
        v.clear_marker()
        assert v.renderer.actors["plate0"].prop.opacity == pytest.approx(1.0)
    finally:
        v.close()


# ---------------------------------------------------------------- 10: bant penceresi modal pencerenin önünde
def test_ladder_box_is_parented_to_active_modal(app, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QDialog
    w = _win(tmp_path, monkeypatch)
    d = QDialog(w)
    monkeypatch.setattr(QApplication, "activeModalWidget", staticmethod(lambda: d))
    w._on_ladder_done("Pozlama merdiveni l.goo: bant 1 (0–3 mm): 3 s · bant 2 (3–6 mm): 2.5 s — notlar")
    assert w._ladder_box.parent() is d


# ---------------------------------------------------------------- 11 + 12: panel pencereye sığar, kaydırılır
def test_tool_panel_scrolls_within_window_and_clears_info_overlay(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch)
    w.resize(1200, 620)
    w.show()
    app.processEvents()
    w.on_tool("support")
    w.support_panel.run()
    w.support_panel.edit_btn.setChecked(True)
    w._place_overlays()
    app.processEvents()
    tp = w.tool_panel
    assert tp.geometry().bottom() <= w.fit_btn.geometry().top()      # bilgi kaplamasının üstüne binmez
    assert tp.scroll.verticalScrollBar().maximum() > 0                # sığmayan kısım kaydırılır
    w.resize(1400, 1400)
    app.processEvents()
    w.on_tool("prepare")
    w.prepare_panel.info.setText("Bitti (12.3 s): " + "uzun özet metni " * 40 + "<br>Geri almak için Ctrl+Z (tek adım).")
    w._place_overlays()
    app.processEvents()
    assert tp.scroll.verticalScrollBar().maximum() == 0                # yer varken özet kesilmeden tam görünür


# ---------------------------------------------------------------- 13: kurtarma penceresi Türkçe
def test_recovery_box_buttons_are_turkish(app):
    from hephaistos.app.__main__ import recovery_box
    box = recovery_box(None)
    texts = sorted(b.text().replace("&", "") for b in box.buttons())
    assert texts == ["Evet", "Hayır"]


# ---------------------------------------------------------------- ikon A
def test_app_icon_sizes_and_ico_file(app, tmp_path):
    from hephaistos.app import brand
    ic = brand.app_icon()
    sizes = {s.width() for s in ic.availableSizes()}
    assert {16, 32, 48, 256} <= sizes
    p = brand.write_ico(tmp_path / "h.ico")
    raw = p.read_bytes()
    reserved, kind, count = struct.unpack("<HHH", raw[:6])
    assert (reserved, kind) == (0, 1) and count >= 6
    img = brand.render(64)
    assert img.pixelColor(32, 48).red() > 200                        # örs gövdesi kırmızı


# ---------------------------------------------------------------- açılış B: halkalı adımlar
def test_splash_steps_ring_then_tick(app):
    from hephaistos.app.splash import Splash, run_steps
    sp = Splash(["Ayarlar ve profiller", "Mesh çekirdeği", "Pencere"])
    sp.show()
    sp.set_progress(0, 0.4)
    assert sp.states == ["active", "pending", "pending"] and sp.ring[0] == pytest.approx(0.4)
    done = []
    run_steps(sp, [lambda: None, lambda: None], on_done=lambda: done.append(True), block=True)
    assert sp.states[:2] == ["done", "done"] and sp.states[2] == "active" and done == [True]
    sp.finish_step(2)
    assert sp.states == ["done", "done", "done"] and sp.overall() == pytest.approx(1.0)
    sp.grab()                                                         # çizim hatasız
    sp.close()


# ---------------------------------------------------------------- yükleniyor C: üst şerit
def test_job_strip_progress_cancel_and_finish(app):
    from PySide6.QtWidgets import QWidget
    from hephaistos.app.job_strip import JobStrip
    host = QWidget()
    host.resize(900, 600)
    js = JobStrip(host)
    stopped = []
    t = js.start("Otomatik destek", total=7, cancel=lambda: stopped.append(1))
    js.progress(t, 3, detail="meka-right-leg")
    assert not js.pill.isHidden() and "3 / 7" in js.text.text() and js.fraction() == pytest.approx(3 / 7)
    js.stop_btn.click()
    assert stopped == [1]
    js.finish(t, "Destek hazır")
    assert "Destek hazır" in js.text.text() and js.stop_btn.isHidden()
    t2 = js.start("Diz")                                              # süresiz iş: belirsiz çizgi
    assert js.fraction() is None and js.stop_btn.isHidden()
    js.finish(t2)
    js.hide_now()
    assert js.pill.isHidden()


def test_auto_support_can_be_stopped_and_reports_on_strip(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch, n=2)
    o = w.scene.objects[0]
    w.on_tool("support")
    sp = w.support_panel
    sp.all_plates.setChecked(True)
    m0 = o.matrix.copy()
    assert sp.run_async()
    assert not w.jobs.pill.isHidden() and "Otomatik destek" in w.jobs.text.text()
    w.jobs.stop_btn.click()
    assert sp.wait(60)
    assert o.supports is None and np.allclose(o.matrix, m0) and "Durduruldu" in sp.info.text()
