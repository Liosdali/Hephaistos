"""Aşama 1 ekran denemesinde bulunan hatalar (Hata Düzeltme Listesi, 2026-11-29)."""
import os

import numpy as np
import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.core import prepare as PR  # noqa: E402
from hephaistos.core.analysis import Island  # noqa: E402
from hephaistos.core.scene import SceneObject  # noqa: E402

VOL = (218.88, 122.88, 260.0)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _t_mesh():
    stem = trimesh.creation.box((4, 4, 10)); stem.apply_translation((0, 0, 5))
    top = trimesh.creation.box((16, 4, 2)); top.apply_translation((0, 0, 11))
    return trimesh.util.concatenate([stem, top])


def _win(tmp_path, monkeypatch, n=1, mesh=None):
    from hephaistos.app.main_window import MainWindow
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    p = tmp_path / "m.stl"
    (mesh if mesh is not None else _t_mesh()).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p] * n)
    return w


# ---------------------------------------------------------------- Hata 1: Hazırla'nın kalan adaları
def test_prepare_result_carries_islands_per_object():
    a = SceneObject("a", _t_mesh(), np.array(trimesh.transformations.translation_matrix((60, 60, 0))))
    res = PR.run([a], [], VOL, 1, 0, PR.PrepareSettings(orient=False, repair=False))
    assert len(res.islands) == 1 and isinstance(res.islands[0], list)
    res2 = PR.run([a], [], VOL, 1, 0, PR.PrepareSettings(orient=False, repair=False, support=False))
    assert res2.islands == [None]                       # destek adımı çalışmadı: bilinmiyor


def test_prepare_islands_reach_navigator_and_badge(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch)
    o = w.scene.objects[0]
    real = PR.run

    def with_island(objs, *a, **k):
        res = real(objs, *a, **k)
        res.islands = [[Island(layer=3, z=1.0, x=1.0, y=2.0, area_mm2=0.3)] for _ in objs]
        return res

    monkeypatch.setattr(PR, "run", with_island)
    pp = w.prepare_panel
    w.on_tool("prepare")
    for k in ("orient", "repair", "slice"):
        pp.checks[k].setChecked(False)
    assert pp.run() is not None and o.supports is not None
    sp = w.support_panel
    assert [x for x, _ in sp.islands] == [o] and sp.island_list.count() == 1
    assert "1 desteksiz ada" in sp._last                    # Destek paneli eski 'Son üretim' metnini göstermez
    w.run_fit_checks(block=True)
    isl = [c for c in w.fit_checks if c.key == "islands"][0]
    assert isl.ok is False and "1" in isl.text


def test_badge_does_not_claim_no_islands_for_unverified_supports(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch)
    o = w.scene.objects[0]
    o.supports = trimesh.creation.box((1, 1, 1))          # Tango'dan gelen, doğrulanmamış destek
    w.run_fit_checks(block=True)
    isl = [c for c in w.fit_checks if c.key == "islands"][0]
    assert isl.ok is None and "doğrulanmadı" in isl.text


# ---------------------------------------------------------------- Hata 3: Hazırla kilitliye dokunmasın
def test_prepare_keeps_locked_supports_and_counts_only_changed():
    m = _t_mesh()
    a = SceneObject("a", m, np.array(trimesh.transformations.translation_matrix((60, 60, 0))))
    b = SceneObject("b", m, np.array(trimesh.transformations.translation_matrix((120, 60, 0))))
    first = PR.run([a], [], VOL, 1, 0, PR.PrepareSettings(orient=False, repair=False))
    for k in ("mesh", "matrix", "supports", "anchors"):
        setattr(a, k, first.states[0][k])
    a.locked = True
    sup, mat = a.supports, a.matrix.copy()
    res = PR.run([a, b], [], VOL, 1, 0, PR.PrepareSettings(repair=False))
    assert res.states[0]["supports"] is sup and np.allclose(res.states[0]["matrix"], mat)
    assert res.states[1]["supports"] is not None
    assert res.notes["orient"].startswith("1 model") and "1 kilitli" in res.notes["orient"]
    assert res.islands[0] is None                         # kilitli nesnenin adaları yeniden hesaplanmadı


# ---------------------------------------------------------------- Hata 2: Kes pimi sessizce atlamasın
def _ring():
    outer = trimesh.creation.cylinder(radius=12, height=40)
    inner = trimesh.creation.cylinder(radius=10, height=36)
    r = outer.difference(inner)
    r.apply_translation((100, 60, 20))
    return r


def test_cut_with_pin_on_thin_wall_raises_clear_error():
    from hephaistos.core.cut import CutSettings, cut
    with pytest.raises(ValueError, match="pim"):
        cut(_ring(), CutSettings(axis="z", offset=20.0, connector="pin", pin_d=3.0))
    r = cut(_ring(), CutSettings(axis="z", offset=20.0, connector="none"))
    assert len(r.parts) == 2


def test_cut_panel_reports_pin_problem_and_keeps_object(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch, mesh=_ring())
    w.on_tool("cut")
    cp = w.cut_panel
    cp.pos.setValue(500)
    h = len(w.history.history())
    assert cp.run() == []
    assert len(w.scene.objects) == 1 and len(w.history.history()) == h
    assert "pim" in cp.info.text().lower() and "Yok" in cp.info.text()


# ---------------------------------------------------------------- Hata 4: kilit menüsü
def test_right_click_selects_item_under_cursor_and_menu_shows_count(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch, n=3)
    w.obj_panel.show()
    for i in range(3):
        w.obj_list.item(i).setSelected(True)
    m = w._build_object_menu(w.explicit_selection())
    assert "Kilitle (3 nesne)" in [a.text() for a in m.actions()]
    pos = w.obj_list.visualItemRect(w.obj_list.item(1)).center()
    w._select_item_at(QPoint(pos))                        # seçimin içindeki satır: seçim korunur
    assert len(w.explicit_selection()) == 3
    w.obj_list.clearSelection()
    w.obj_list.item(0).setSelected(True)
    w._select_item_at(QPoint(pos))                        # seçim dışındaki satır: yalnız o seçilir
    sel = w.explicit_selection()
    assert len(sel) == 1 and sel[0] is w.scene.objects[1]
    w.toggle_locked()
    it = w.obj_list.item(1)
    assert it.text().startswith("🔒") and not w.obj_list.item(0).text().startswith("🔒")
    assert it.toolTip().endswith("(kilitli)")


def test_arrange_with_everything_locked_says_why(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch, n=2)
    for o in w.scene.objects:
        o.locked = True
    w.arrange_plate()
    assert "kilitli" in w.hint.text()


# ---------------------------------------------------------------- Hata 5: Diz arka planda, tıklamalar birleşir
def test_arrange_async_does_not_block_and_applies_one_step(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch, n=3)
    for o in w.scene.objects:                              # hepsi üst üste
        o.matrix = np.array(trimesh.transformations.translation_matrix((100, 60, 0)))
    h = len(w.history.history())
    assert w.arrange_plate(block=False) is True
    assert w.arrange_plate(block=False) is False          # sürerken ikinci istek yok sayılır
    assert w.wait_arrange()
    assert w.history.history()[h:] == ["diz"]
    xs = sorted(float(o.world_bounds()[0][0]) for o in w.scene.objects)
    assert xs[1] - xs[0] > 1 and xs[2] - xs[1] > 1


def test_queued_edits_are_merged_into_one_step(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch)
    o = w.scene.objects[0]
    w.obj_list.item(0).setSelected(True)
    w.on_tool("support")
    sp = w.support_panel
    sp.run()
    n0, h = len(o.anchors), len(w.history.history())
    lo, hi = o.world_bounds()
    sp._busy = True                                       # önceki iş sürüyormuş gibi: tıklamalar birikir
    for dx in (1.0, 3.0, 5.0):
        sp.queue_edit("add", [lo[0] + dx, (lo[1] + hi[1]) / 2, hi[2] - 2.0])
    sp._busy = False
    sp._pump()
    assert sp.wait()
    assert len(w.history.history()) - h == 1 and len(o.anchors) > n0


# ---------------------------------------------------------------- Hata 6: geri-al belleği
def test_command_bytes_counts_trimesh_caches_and_redo():
    from hephaistos.core.commands import SetMeshes, UndoStack, command_bytes
    o = SceneObject("k", trimesh.creation.icosphere(subdivisions=5))
    new = trimesh.creation.icosphere(subdivisions=5)
    bare = command_bytes(SetMeshes([o], [new]))
    _ = new.face_normals, new.vertex_normals, new.face_adjacency
    assert command_bytes(SetMeshes([o], [new])) > bare * 1.5
    h = UndoStack()
    h.push(SetMeshes([o], [trimesh.creation.icosphere(subdivisions=5)]))
    held = h.held_bytes
    h.undo()
    assert h.held_bytes == held                            # geri alınan adım yinele yığınında hâlâ bellekte


def test_old_steps_release_trimesh_caches():
    from hephaistos.core.commands import SetMeshes, UndoStack
    o = SceneObject("k", trimesh.creation.icosphere(subdivisions=4))
    h = UndoStack()
    meshes = []
    for _ in range(6):
        m = trimesh.creation.icosphere(subdivisions=4)
        _ = m.face_normals, m.face_adjacency
        meshes.append(m)
        h.push(SetMeshes([o], [m]))
    assert len(meshes[0]._cache.cache) == 0               # eski adımın önbelleği boşaltıldı
    assert len(meshes[-1]._cache.cache) > 0               # son adımlar dokunulmadı
    assert h.held_bytes == sum(h._sizes)


# ---------------------------------------------------------------- küçük arayüz kusurları
def test_badge_checks_on_startup(app, tmp_path, monkeypatch):
    from hephaistos.app.main_window import MainWindow
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    w = MainWindow(use_3d=False)
    assert w._fit_timer.isActive()                        # boş açılışta "Denetleniyor…" takılı kalmasın


def test_tool_panel_grows_with_wrapped_summary(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch)
    w.on_tool("prepare")
    w.prepare_panel.info.setText("Bitti (12.3 s): " + "uzun özet metni " * 30)
    w._place_overlays()
    lay = w.tool_panel.layout()
    assert w.tool_panel.height() >= lay.totalHeightForWidth(w.tool_panel.width())


def test_orient_candidates_can_be_stopped():
    from hephaistos.core.orient import candidates
    calls = []

    def stop():
        calls.append(1)
        if len(calls) > 3:
            raise PR.Cancelled()

    with pytest.raises(PR.Cancelled):
        candidates(_t_mesh(), should_stop=stop)


def test_support_panel_widgets_are_wide_enough_and_edit_mode_ends_with_panel(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch)
    w.on_tool("support")
    sp = w.support_panel
    assert sp.spacing.width() >= 100 and sp.island_list.minimumHeight() >= 90
    sp.run()
    sp.edit_btn.setChecked(True)
    w.on_tool("move")                                     # başka araca geçince elle düzenleme kapanır
    assert not sp.edit_btn.isChecked()
    sp.edit_btn.setChecked(True)
    w.tool_panel.hide(); w._tool_panel_closed()
    assert not sp.edit_btn.isChecked()


def test_island_hint_does_not_linger(app, tmp_path, monkeypatch):
    w = _win(tmp_path, monkeypatch)
    from hephaistos.core.commands import SetAttribute
    w.hint.setText("Ada: x · z 1.00 mm — 'Buraya destek ekle'")
    w.history.push(SetAttribute(w.scene.objects, "name", ["yeni"], "ad"))   # sonraki herhangi bir işlem
    assert not w.hint.text().startswith("Ada:")


def test_ladder_keeps_dialog_open_and_writes_band_table(app, tmp_path, monkeypatch):
    from hephaistos.app.plate_settings import PlateSettingsDialog
    w = _win(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr(w, "export_ladder_dialog", lambda *a: calls.append(a))
    d = PlateSettingsDialog(w, w.printer, w.resin)
    d.ladder_btn.click()
    assert calls and len(calls[0]) == 2 and d.result() != PlateSettingsDialog.Accepted
    w.export_ladder(tmp_path / "l.goo", block=True)
    app.processEvents()
    txt = (tmp_path / "l.txt").read_text(encoding="utf-8")
    assert "bant 1" in txt and "mm" in txt


def test_viewport_island_label_anchor_points_and_selection_glow(app):
    from hephaistos.app.viewport import Viewport
    v = Viewport(None, VOL)
    v.resize(320, 240)
    v.show()
    app.processEvents()
    try:
        v.focus_point((10, 20, 5), plate=0, animate=False)
        assert "focus_label-labels" in v.renderer.actors                         # etiket her zaman önde
        assert v.rig().el <= -np.radians(25) + 1e-6                               # ada alttan görünür
        v.clear_marker()
        assert not any(k.startswith("focus_") for k in v.renderer.actors)
        v.show_anchor_points([[1, 2, 3], [4, 5, 6]], plate=0)
        assert "anchor_pts" in v.renderer.actors
        v.clear_anchor_points()
        assert "anchor_pts" not in v.renderer.actors
        box = trimesh.creation.box((5, 5, 5))
        v.set_object(1, box, None, plate=0, sig=1)
        v.set_selected({1})
        assert v._actors[1][0].prop.ambient > 0.2
        v.set_selected(set())
        assert v._actors[1][0].prop.ambient == 0.0
    finally:
        v.close()
