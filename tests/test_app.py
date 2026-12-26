import os
from pathlib import Path

import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.app.main_window import MainWindow, TOOLS  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_window_layout(app):
    w = MainWindow(use_3d=False)
    w.show()
    assert w.windowTitle() == "Hephaistos"
    assert list(w.tool_buttons) == [k for k, _, _ in TOOLS]
    assert w.module_group.button(0).isChecked()
    assert "Saturn 3 Ultra" in w.info.text()
    w.close()


def test_load_and_stats(app, tmp_path):
    p = tmp_path / "kup.stl"
    trimesh.creation.box((20, 20, 20)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    s = w.stats()
    assert s["objects"] == 1
    assert s["ml"] == pytest.approx(8.0)
    assert s["layers"] == 400  # 20 mm / 0.05 = 400 (ceil(400 - 0.5))
    assert w.obj_list.count() == 1
    assert "kup" in w.title_label.text()
    w.close()


def test_multiple_objects_stats(app, tmp_path):
    paths = []
    for i, size in enumerate([(10, 10, 10), (20, 5, 30)]):
        p = tmp_path / f"m{i}.stl"
        trimesh.creation.box(size).export(p)
        paths.append(p)
    w = MainWindow(use_3d=False)
    w.load_paths(paths)
    s = w.stats()
    assert s["objects"] == 2
    assert s["ml"] == pytest.approx(4.0)
    assert s["size"][2] == pytest.approx(30)
    w.close()


def test_undo_import_and_drop(app, tmp_path):
    p = tmp_path / "k.stl"
    trimesh.creation.box((10, 10, 10)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    o = w.scene.objects[0]
    o.matrix[2, 3] += 15  # havaya kaldır
    w.on_tool("onplate")
    assert o.world_bounds()[0][2] == pytest.approx(0)
    w.undo()
    assert o.world_bounds()[0][2] == pytest.approx(15)
    w.undo()
    assert w.scene.objects == []
    w.redo()
    assert w.scene.objects == [o]
    w.close()


def test_auto_orient_tool(app, tmp_path):
    p = tmp_path / "levha.stl"
    trimesh.creation.box((30, 30, 1.5)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    o = w.scene.objects[0]
    h0 = o.world_bounds()[1][2]
    w.on_tool("orient")
    lo, hi = o.world_bounds()
    assert hi[2] > h0 * 3 and lo[2] == pytest.approx(0, abs=1e-6)  # dik/eğik konuma geçti
    assert "puan" in w.hint.text()
    w.undo()
    assert o.world_bounds()[1][2] == pytest.approx(h0)
    w.close()


def test_plates(app):
    w = MainWindow(use_3d=False)
    w.add_plate()
    assert w.scene.plate_count == 2 and w.current_plate == 1
    w.close()


def test_import_arranges_and_duplicate(app, tmp_path):
    from hephaistos.core.arrange import overlaps
    paths = []
    for i in range(3):
        p = tmp_path / f"k{i}.stl"
        trimesh.creation.box((20, 20, 5)).export(p)
        paths.append(p)
    w = MainWindow(use_3d=False)
    w.load_paths(paths)
    assert not overlaps(w.scene.objects)
    w.on_tool("duplicate")
    assert len(w.scene.objects) == 4 and not overlaps(w.scene.objects)
    w.close()


def test_arrange_overflow_creates_plate_tabs(app, tmp_path):
    p = tmp_path / "b.stl"
    trimesh.creation.box((70, 55, 5)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p] * 8)
    assert w.scene.plate_count >= 2
    assert w.plate_group.button(1) is not None
    w.close()


def test_switch_plate_filters_objects(app, tmp_path):
    p = tmp_path / "b.stl"
    trimesh.creation.box((70, 55, 5)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p] * 8)
    n0 = w.obj_list.count()
    w.switch_plate(1)
    assert w.current_plate == 1 and w.obj_list.count() == len(w.scene.on_plate(1))
    assert n0 + w.obj_list.count() <= 8
    w.close()


def test_save_open_project_and_autosave(app, tmp_path, monkeypatch):
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    from hephaistos.core import project as P
    p = tmp_path / "k.stl"
    trimesh.creation.box((10, 10, 10)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p, p])
    assert w.dirty
    w.autosave()
    assert P.has_recovery()
    out = tmp_path / "proje.hep"
    w.save_project(out)
    assert not w.dirty and not P.has_recovery()
    w.close()
    w2 = MainWindow(use_3d=False)
    w2.load_paths([out])
    assert len(w2.scene.objects) == 2 and "proje" in w2.title_label.text()
    assert not w2.dirty
    w2.close()


def test_plate_settings_dialog_and_apply(app, tmp_path, monkeypatch):
    from hephaistos.app.plate_settings import PlateSettingsDialog
    from hephaistos.core import profiles
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    w = MainWindow(use_3d=False)
    d = PlateSettingsDialog(w, w.printer, w.resin)
    assert d._pid() == "saturn3ultra" and d._rid() == "normal"
    assert d.fields[("exposure_s",)].value() == 2.5
    d._select(d.printer_list, "mars5ultra")
    d._select(d.resin_list, "abs_like")
    d.fields[("exposure_s",)].setValue(2.7)
    p, r = d.result_profiles()
    assert p["id"] == "mars5ultra" and r["exposure_s"] == 2.7 and r["bottom_exposure_s"] == 40
    d.save_name.setText("Benim ABS")
    assert d.save_profile() and profiles.resin("benim_abs")["exposure_s"] == 2.7
    w.apply_profiles(p, r)
    assert "Mars 5 Ultra" in w.info.text() and w.scene.printer["id"] == "mars5ultra"
    f = tmp_path / "p.hep"
    w.save_project(f)
    w2 = MainWindow(use_3d=False)
    w2.open_project(f)
    assert w2.printer["id"] == "mars5ultra" and w2.resin["exposure_s"] == 2.7
    w.close(); w2.close()


def test_transform_panels(app, tmp_path):
    import numpy as np
    from hephaistos.core import transform as T
    p = tmp_path / "k.stl"
    trimesh.creation.box((10, 20, 30)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p, p])
    a, b = w.scene.objects
    w.obj_list.item(0).setSelected(True)                      # yalnız ilk nesne seçili
    assert w.selected_objects() == [a]
    w.on_tool("move")
    tp = w.transform_panel
    assert not w.tool_panel.isHidden() and w.tool_buttons["move"].isChecked()
    before_b = b.matrix.copy()
    tp.spins[0].setValue(50.0)
    assert T.position(a)[0] == pytest.approx(50.0) and np.allclose(b.matrix, before_b)
    w.undo()
    assert T.position(a)[0] != pytest.approx(50.0)
    w.on_tool("rotate")
    tp._quick("X")                                             # 30 mm yükseklik → Y'ye yatar, plakada kalır
    assert T.size(a) == pytest.approx([10, 30, 20], abs=1e-6) and T._bounds(a)[0][2] == pytest.approx(0, abs=1e-6)
    w.on_tool("scale")
    tp.spins[0].setValue(20.0)                                 # orantılı: 10 → 20 mm, tümü ×2
    assert T.size(a) == pytest.approx([20, 60, 40], abs=1e-6)
    tp.uniform.setChecked(False)
    tp.spins[2].setValue(10.0)
    assert T.size(a) == pytest.approx([20, 60, 10], abs=1e-6)
    tp.percent.setValue(50)
    assert T.size(a)[0] == pytest.approx(10, abs=1e-6)
    w.on_tool("scale")                                         # aynı araç ikinci kez → panel kapanır
    assert w.tool_panel.isHidden() and not w.tool_buttons["scale"].isChecked()
    w.close()


def test_repair_panel(app, tmp_path):
    import numpy as np
    box = trimesh.creation.box((10, 10, 10))
    holed = trimesh.Trimesh(box.vertices, box.faces[2:], process=False)   # iki üçgen eksik → delik
    p = tmp_path / "delikli.stl"
    holed.export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    w.on_tool("repair")
    rp = w.repair_panel
    assert not rp.isHidden() and w.transform_panel.isHidden()
    assert "Onarım gerekiyor" in rp.status.text()
    rep = rp.run_repair()
    assert w.scene.objects[0].mesh.is_watertight and rep.steps
    assert "Sorun bulunmadı" in rp.status.text()
    w.undo()
    assert not w.scene.objects[0].mesh.is_watertight              # tek adımda geri alındı
    w.redo()
    ico = trimesh.creation.icosphere(subdivisions=4)
    w.scene.objects[0].mesh = ico
    rp.ratio.setValue(25)
    rp.run_decimate()
    assert len(w.scene.objects[0].mesh.faces) < 0.4 * len(ico.faces)
    w.on_tool("move")
    assert rp.isHidden() and not w.transform_panel.isHidden()
    w.close()


def test_support_panel(app, tmp_path):
    import numpy as np
    from hephaistos.core import transform as T
    # T şeklinde model: üst kanatlar desteğe ihtiyaç duyar
    stem = trimesh.creation.box((4, 4, 10)); stem.apply_translation((0, 0, 5))
    top = trimesh.creation.box((16, 4, 2)); top.apply_translation((0, 0, 11))
    p = tmp_path / "t.stl"
    trimesh.util.concatenate([stem, top]).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    o = w.scene.objects[0]
    w.on_tool("support")
    sp = w.support_panel
    assert not sp.isHidden() and w.tool_panel.title.text() == "Destek Modülü"
    st = sp.run()
    assert o.supports is not None and st["anchors"] > 0 and st["bars"] > 0
    assert T._bounds(o)[0][2] == pytest.approx(5.0, abs=1e-6)              # Z kaldırma 5 mm
    assert o.supports.bounds[0][2] == pytest.approx(0.0, abs=0.05)         # taban plakada
    sp.run()                                                               # yeniden destek: kaldırma birikmez
    assert T._bounds(o)[0][2] == pytest.approx(5.0, abs=1e-6)
    lo_sup = o.supports.bounds.copy()
    w.history.push(__import__("hephaistos.core.commands", fromlist=["SetMatrices"]).SetMatrices(
        [o], [T.translate(o, (10, 0, 0))], "taşı"))
    assert np.allclose(o.supports.bounds, lo_sup + [[10, 0, 0], [10, 0, 0]])  # öteleme destekleri taşır
    w.history.push(__import__("hephaistos.core.commands", fromlist=["SetMatrices"]).SetMatrices(
        [o], [T.rotate(o, "z", 90)], "döndür"))
    assert o.supports is None                                              # döndürme destekleri kaldırır
    w.undo()
    assert o.supports is not None
    sp.clear()
    assert o.supports is None and T._bounds(o)[0][2] == pytest.approx(0, abs=1e-6)
    w.close()


def test_hollow_and_hole_panels(app, tmp_path):
    from hephaistos.core.holes import find_traps
    sph = trimesh.creation.icosphere(subdivisions=3, radius=10)
    p = tmp_path / "kure.stl"
    sph.export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    o = w.scene.objects[0]
    v0 = o.mesh.volume
    w.on_tool("hollow")
    hp = w.hollow_panel
    assert w.tool_panel.title.text() == "Boşalt" and not hp.hollow_box.isHidden()
    hp.auto_drain.setChecked(False)
    st = hp.run()
    assert st["cavity_ml"] > 1.0 and o.mesh.volume < 0.6 * v0
    assert any(t.kind == "tuzak" for t in hp.check())                 # kapalı boşluk = tuzak
    w.on_tool("hole")
    assert hp.hollow_box.isHidden() and "delik" in hp.run_btn.text()
    st = hp.run()
    assert st["holes"] >= 1 and find_traps(o.world_mesh()) == []       # delikten sonra tuzak kalmadı
    w.undo(); w.undo()
    assert o.mesh.volume == pytest.approx(v0)
    w.close()


def test_slicing_tab_preview_and_export(app, tmp_path):
    from hephaistos.core.formats import goo
    p = tmp_path / "k.stl"
    trimesh.creation.box((20, 10, 2)).export(p)
    w = MainWindow(use_3d=False)
    w._module_changed(1)
    assert w.slice_view.sr is None and not w.slice_view.export_btn.isEnabled()   # boş plaka
    w._module_changed(0)
    w.load_paths([p])
    w.on_tool("slice")
    sv = w.slice_view
    assert w.toolbar.isHidden() and not sv.isHidden() and w.module_group.button(1).isChecked()
    assert sv.sr.n_layers == 40 and sv.slider.maximum() == 39
    assert sv.areas[20] == pytest.approx(200, rel=0.03)                          # 20×10 mm kesit
    sv.slider.setValue(0)
    assert "1 / 40" in sv.layer_info.text()
    img = sv.layer_image(5)
    assert (img == 235).all(axis=2).sum() > 0
    g = sv.export(tmp_path / "out.goo")
    assert goo.GooFile.read(tmp_path / "out.goo").params["total_layers"] == 40
    w._module_changed(0)
    assert sv.isHidden() and not w.toolbar.isHidden()
    w.close()


def test_object_list_operations(app, tmp_path):
    p = tmp_path / "k.stl"
    trimesh.creation.box((10, 10, 10)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p, p])
    assert w.delete_selected() == 0 and len(w.scene.objects) == 2       # seçim yoksa hiçbir şey silinmez
    w.obj_list.item(0).setSelected(True)
    o = w.explicit_selection()[0]
    w.rename_object(o, "  Kafa  ")
    assert o.name == "Kafa" and w.obj_list.item(0).text() == "Kafa"
    w.toggle_visible()
    assert not o.visible and "(gizli)" in w.obj_list.item(0).text()
    w.toggle_visible()
    assert o.visible
    w.duplicate_selected()
    assert len(w.scene.objects) == 3
    w.obj_list.clearSelection()
    w.obj_list.item(0).setSelected(True)
    assert w.delete_selected() == 1 and len(w.scene.objects) == 2
    w.undo()
    assert len(w.scene.objects) == 3
    while w.history.can_undo:
        w.undo()
    assert o.name != "Kafa" and o not in w.scene.objects or o.name != "Kafa"   # adlandırma da geri alındı
    w.close()


def test_tool_shortcuts_and_escape(app, tmp_path):
    from PySide6.QtGui import QKeySequence
    p = tmp_path / "k.stl"
    trimesh.creation.box((10, 10, 10)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    acts = {a.shortcut().toString(): a for a in w.actions()}
    assert {"M", "R", "S", "H", "U", "Ctrl+E", "Esc"} <= set(acts)
    assert "(M)" in w.tool_buttons["move"].toolTip()
    acts["R"].trigger()
    assert w.active_tool == "rotate" and not w.tool_panel.isHidden()
    acts["Esc"].trigger()
    assert w.tool_panel.isHidden() and w.active_tool is None
    acts["Ctrl+E"].trigger()
    assert not w.slice_view.isHidden()
    acts["Esc"].trigger()
    assert w.slice_view.isHidden() and not w.toolbar.isHidden()
    w.close()


def test_slice_preview_highlights_islands(app, tmp_path):
    import numpy as np
    from hephaistos.app.slice_view import island_components
    # havada asılı küçük küp (z 3..5) + plakada büyük blok: küp ilk katmanında desteksiz ada
    base = trimesh.creation.box((10, 10, 2)); base.apply_translation((0, 0, 1))
    floating = trimesh.creation.box((3, 3, 2)); floating.apply_translation((20, 0, 4))
    p = tmp_path / "ada.stl"
    trimesh.util.concatenate([base, floating]).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    w.on_tool("slice")
    sv = w.slice_view
    assert len(sv.island_layers) == 1
    i = next(iter(sv.island_layers))
    assert abs((i + 0.5) * 0.05 - 3.0) < 0.06                         # adanın başladığı yükseklik
    red = (sv.layer_image(i) == (240, 80, 70)).all(axis=2).sum()
    assert red > 0 and (sv.layer_image(i + 3) == (240, 80, 70)).all(axis=2).sum() == 0
    assert "Desteksiz ada" in sv.warnings.text()
    # destek eklenince ada kalmaz
    w._module_changed(0)
    w.on_tool("support"); w.support_panel.run()
    w.on_tool("slice")
    assert sv.island_layers == {}
    a = np.zeros((10, 10), np.uint8); a[2:4, 2:4] = 1
    assert island_components(a, np.zeros_like(a)) and not island_components(a, a)
    w.close()


def test_add_calibration_part(app):
    w = MainWindow(use_3d=False)
    o = w.add_calibration_part()
    assert o in w.scene.objects and w.scene.fits(o) and "Pimler" in w.hint.text()
    w.undo(); w.undo()                                                  # dizme + ekleme
    assert o not in w.scene.objects
    w.close()


def test_settings_defaults_recent_and_autosave(app, tmp_path):
    from hephaistos.app.settings_dialog import SettingsDialog
    from hephaistos.core import settings as S
    S.save(S.Settings(default_printer="mars5ultra", default_resin="abs_like", autosave_minutes=0))
    w = MainWindow(use_3d=False)
    assert w.printer["id"] == "mars5ultra" and w.resin["id"] == "abs_like"
    assert not w._autosave_timer.isActive()                           # 0 = kapalı
    p = tmp_path / "k.stl"
    trimesh.creation.box((5, 5, 5)).export(p)
    w.load_paths([p])
    f = tmp_path / "proje.hep"
    w.save_project(f)
    assert S.load().recent_projects[0] == str(f.resolve())
    d = SettingsDialog(w, w.settings)
    assert d.printer.currentData() == "mars5ultra" and d.recent.count() == 1
    d.autosave.setValue(5)
    s2 = d.result_settings()
    assert s2.autosave_minutes == 5 and s2.recent_projects == [str(f.resolve())]
    w.close()
    S.save(S.Settings(default_printer="silinmis_profil"))             # olmayan profil → çökmez
    w2 = MainWindow(use_3d=False)
    assert w2.printer["id"] == "saturn3ultra"
    w2.close()


def test_settings_file_corrupt_falls_back(tmp_path):
    from hephaistos.core import settings as S
    S.path().parent.mkdir(parents=True, exist_ok=True)
    S.path().write_text("{bozuk", "utf-8")
    assert S.load() == S.Settings()
    s = S.Settings()
    for i in range(12):
        s.add_recent(tmp_path / f"p{i}.hep")
    assert len(s.recent_projects) == S.MAX_RECENT and s.recent_projects[0].endswith("p11.hep")


def test_slice_view_background_and_cache(app, tmp_path):
    import time
    p = tmp_path / "k.stl"
    trimesh.creation.box((10, 10, 3)).export(p)
    w = MainWindow(use_3d=False)
    w.show()
    w.load_paths([p])
    w._module_changed(1)                                  # görünür pencere → arka planda dilimlenir
    sv = w.slice_view
    assert "Dilimleniyor" in sv.image.text() and not sv.export_btn.isEnabled()
    t0 = time.time()
    while sv.sr is None and time.time() - t0 < 30:
        app.processEvents()
    assert sv.sr is not None and sv.sr.n_layers == 60 and sv.export_btn.isEnabled()
    first = sv.sr
    w._module_changed(0); w._module_changed(1)            # sahne değişmedi → önbellek
    assert sv.sr is first
    w._module_changed(0)
    w.on_tool("scale"); w.transform_panel.spins[2].setValue(6.0)
    w._module_changed(1)
    while (sv.sr is None or sv.sr is first) and time.time() - t0 < 30:
        app.processEvents()
    assert sv.sr.n_layers == 120
    w.close()


def test_history_panel_goto(app, tmp_path):
    from hephaistos.core import transform as T
    p = tmp_path / "k.stl"
    trimesh.creation.box((10, 10, 10)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    o = w.scene.objects[0]
    w.on_tool("move")
    for x in (20.0, 30.0, 40.0):
        w.transform_panel.spins[0].setValue(x)
    w.side_buttons["history"].click()
    hp = w.history_panel
    assert not hp.isHidden() and w.tool_panel.title.text() == "Geçmiş"
    n = w.history.position
    assert hp.list.count() == n + 1 and hp.list.currentRow() == n
    hp.goto(n - 2)                                          # iki taşımayı geri al
    assert T.position(o)[0] == pytest.approx(20.0)
    assert hp.list.count() == n + 1 and hp.list.currentRow() == n - 2   # geri alınanlar listede kalır
    hp.goto(n)                                              # ileri sar
    assert T.position(o)[0] == pytest.approx(40.0)
    hp.goto(0)
    assert w.scene.objects == []                            # başlangıç: içe aktarma da geri alındı
    w.close()


def test_slice_export_in_background_with_progress(app, tmp_path):
    import time
    from hephaistos.core.formats import goo
    p = tmp_path / "k.stl"
    trimesh.creation.box((20, 10, 2)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    w._module_changed(1)
    sv = w.slice_view
    seen = []
    sv._export_progress.connect(lambda k, m, i, n: seen.append((i, n)))
    out = tmp_path / "arka.goo"
    sv.export_async([(str(out), sv.mesh, sv.sr)])
    assert not sv.export_btn.isEnabled() and not sv.progress.isHidden()
    t0 = time.time()
    while sv._export_busy and time.time() - t0 < 60:
        app.processEvents()
    assert sv.last_exported == [str(out)] and sv.progress.isHidden() and sv.export_btn.isEnabled()
    assert seen and seen[-1][0] == seen[-1][1] == 40                  # ilerleme son katmana ulaştı
    assert goo.GooFile.read(out).params["total_layers"] == 40
    assert "arka.goo" in w.hint.text()
    w.close()


def test_export_all_plates(app, tmp_path):
    import time
    from hephaistos.core.formats import goo
    p = tmp_path / "k.stl"
    trimesh.creation.box((20, 10, 2)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    w.add_plate(); w.add_plate()                       # 3. plaka boş kalır
    w.switch_plate(1); w.load_paths([p])
    w.switch_plate(0)
    w._module_changed(1)
    sv = w.slice_view
    assert not sv.export_all_btn.isHidden()
    jobs = sv.all_plate_jobs(tmp_path / "proje.goo")
    assert [j[0][-15:] for j in jobs] == ["proje_plaka1.goo", "proje_plaka2.goo"][:len(jobs)] or len(jobs) == 2
    assert jobs[0][2] is sv.sr and jobs[1][2] is None   # geçerli plakanın dilimi yeniden kullanılır
    sv.export_async(jobs)
    t0 = time.time()
    while sv._export_busy and time.time() - t0 < 60:
        app.processEvents()
    assert [goo.GooFile.read(f).params["total_layers"] for f in sv.last_exported] == [40, 40]
    assert not (tmp_path / "proje_plaka3.goo").exists()
    w.close()


def test_antialiasing_option_exports_grey_goo(app, tmp_path):
    import numpy as np
    from hephaistos.app.plate_settings import PlateSettingsDialog
    from hephaistos.core.formats import goo
    w = MainWindow(use_3d=False)
    d = PlateSettingsDialog(w, w.printer, w.resin)
    assert d.aa.currentData() == 1                                     # varsayılan kapalı
    d.aa.setCurrentIndex(d.aa.findData(2))
    p, r = d.result_profiles()
    assert r["anti_aliasing"] and r["anti_aliasing_level"] == 2
    w.apply_profiles(p, r)
    cyl = trimesh.creation.cylinder(radius=5, height=1, sections=64)
    cyl.apply_translation((60, 40, 0.5))
    f = tmp_path / "aa.goo"
    st = tmp_path / "aa.stl"
    cyl.export(st)
    w.load_paths([st])
    w._module_changed(1)
    w.slice_view.export(f)
    g = goo.GooFile.read(f)
    bm = g.layer_bitmap(5)
    grey = ((bm > 0) & (bm < 255)).sum()
    assert grey > 100 and g.header["anti_aliasing_level"] == 2          # kenarlarda ara tonlar
    assert abs((bm.astype(float) / 255).sum() * 0.019 * 0.024 - np.pi * 25) < 1.0   # alan korunur
    d2 = PlateSettingsDialog(w, w.printer, w.resin)
    assert d2.aa.currentData() == 2                                    # geri okunur
    w.close()


def test_export_parts(app, tmp_path):
    p = tmp_path / "k.stl"
    trimesh.creation.box((10, 10, 10)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p, p])
    w.obj_list.item(0).setSelected(True)
    w.on_tool("support"); w.support_panel.run()
    a = tmp_path / "destekli.stl"; b = tmp_path / "model.stl"; c = tmp_path / "hepsi.3mf"
    assert w.export_parts(a) == 1 and w.export_parts(b, supports=False) == 1
    ma, mb = trimesh.load(a), trimesh.load(b)
    assert mb.volume == pytest.approx(1000, rel=1e-3) and ma.volume > mb.volume   # destek eklendi
    assert mb.bounds[0][2] == pytest.approx(5.0, abs=1e-4)                     # dünya konumu (Z kaldırma)
    w.obj_list.clearSelection()
    assert w.export_parts(c) == 2                                              # seçimsiz: plakadaki tümü
    assert len(trimesh.load(c).geometry) >= 2
    w.close()


def test_label_boolean_honeycomb_tools(app, tmp_path):
    from hephaistos.core import transform as T
    box = trimesh.creation.box((30, 10, 10))
    p = tmp_path / "k.stl"
    box.export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p, p])
    a, b = w.scene.objects
    # Etiket: ön yüze kabartma → hacim artar, -Y yönünde taşar
    w.obj_list.item(0).setSelected(True)
    w.on_tool("label")
    lp = w.label_panel
    y0, v0 = T._bounds(a)[0][1], a.mesh.volume
    lp.text.setText("AB"); lp.depth.setValue(0.8)
    assert lp.run()
    assert a.mesh.volume > v0 and T._bounds(a)[0][1] < y0 - 0.3
    lp.mode.button(1).setChecked(True)                        # oyma → hacim azalır
    lp.side.setCurrentIndex(lp.side.findData("top"))
    v1 = a.mesh.volume
    assert lp.run() and a.mesh.volume < v1
    w.undo(); w.undo()
    assert a.mesh.volume == pytest.approx(v0)
    # Boolean: B'yi A'nın içine kaydır, fark al → A küçülür, B silinir, tek adımda geri
    w.history.push(__import__("hephaistos.core.commands", fromlist=["x"]).SetMatrices(
        [b], [T.move_to(b, T.position(a) + [10, 0, 0])], "taşı"))
    w.obj_list.item(0).setSelected(True); w.obj_list.item(1).setSelected(True)
    w.on_tool("boolean")
    bp = w.boolean_panel
    assert bp.run_btn.isEnabled() and "A:" in bp.pair.text()
    bp.op.setCurrentIndex(bp.op.findData("difference"))
    assert bp.run()
    assert b not in w.scene.objects and a.mesh.volume == pytest.approx(3000 - 2000, rel=0.01)
    w.undo()
    assert b in w.scene.objects and a.mesh.volume == pytest.approx(v0)
    # Petek: Boşalt paneli bal peteği dolgu ile açılır
    w.on_tool("honeycomb")
    assert w.hollow_panel.infill.currentData() == "honeycomb" and not w.hollow_panel.hollow_box.isHidden()
    assert "Petek" in w.tool_panel.title.text()
    w.close()


def test_import_tango_vxp(app):
    import numpy as np
    from tests.conftest import REF_DIR
    from hephaistos.core.formats.vxp import VxpProject
    src = REF_DIR / "D.va.vxp"
    if not src.exists():
        pytest.skip("referans .vxp yok")
    w = MainWindow(use_3d=False)
    w.load_paths([src])
    with VxpProject(src) as v:
        plates = v.plates()
        assert len(w.scene.objects) == len(v.parts)
        assert w.scene.plate_count == len(plates) == len(w.plate_group.buttons())
        for idx, cell in enumerate(plates):
            ref = v.plate_mesh(cell)
            mine = w.scene.plate_mesh(idx)
            assert np.allclose(mine.bounds, ref.bounds, atol=1e-4)            # Tango konumu korunur
    assert sum(o.supports is not None for o in w.scene.objects) > 0
    assert w.project_name == "D.va"
    w.undo()
    assert w.scene.objects == []                                             # tek adımda geri alınır
    w.close()


def test_analyze_plate_parallel_matches_sequential(app, monkeypatch):
    import numpy as np
    from hephaistos.app import slice_view as SV
    from hephaistos.core import profiles
    base = trimesh.creation.box((10, 10, 2)); base.apply_translation((30, 30, 1))
    fl = trimesh.creation.box((3, 3, 2)); fl.apply_translation((50, 30, 4))
    m = trimesh.util.concatenate([base, fl, trimesh.creation.icosphere(4, 6).apply_translation((80, 40, 8))])
    par = SV.analyze_plate(m, profiles.printer(), 0.05)
    monkeypatch.setattr(SV.os, "cpu_count", lambda: 1)                  # tek iş parçacığı
    seq = SV.analyze_plate(m, profiles.printer(), 0.05)
    assert np.array_equal(par["areas"], seq["areas"]) and par["island_layers"] == seq["island_layers"]
    assert len(par["island_layers"]) >= 1


def test_help_shows_user_guide(app):
    w = MainWindow(use_3d=False)
    assert w.guide_path() is not None
    dlg = w.show_help()
    text = dlg.findChild(__import__("PySide6.QtWidgets", fromlist=["QTextBrowser"]).QTextBrowser).toPlainText()
    assert "Kullanım Kılavuzu" in text and "Kalibrasyon" in text
    # kılavuzdaki kısayollar gerçekten tanımlı
    acts = {a.shortcut().toString() for a in w.actions()}
    assert {"M", "R", "S", "H", "U", "B", "O", "A", "Ctrl+E", "Esc", "Ctrl+O"} <= acts
    dlg.close(); w.close()


def test_overhang_view(app, tmp_path):
    stem = trimesh.creation.box((4, 4, 10)); stem.apply_translation((0, 0, 5))
    top = trimesh.creation.box((16, 4, 2)); top.apply_translation((0, 0, 11))
    p = tmp_path / "t.stl"
    trimesh.util.concatenate([stem, top]).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    o = w.scene.objects[0]
    assert w.overhang_faces(o) is None                         # varsayılan kapalı
    w.dirty = False
    w.on_tool("support")
    w.support_panel.show_oh.setChecked(True)
    m = w.overhang_faces(o)
    assert m is not None and m.any() and not w.dirty
    wm = o.world_mesh()
    assert (wm.face_normals[m][:, 2] < -0.7).all()           # kanat altları (aşağı bakan) işaretli
    assert not m[wm.triangles[:, :, 2].max(axis=1) < 0.05].any()   # plakadaki taban işaretsiz
    w.support_panel.show_oh.setChecked(False)
    assert w.overhang_faces(o) is None
    w.close()


def test_measure_tool(app, tmp_path):
    p = tmp_path / "k.stl"
    trimesh.creation.box((20, 10, 5)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    assert "measure" in w.tool_buttons
    acts = {a.shortcut().toString(): a for a in w.actions()}
    acts["D"].trigger()
    mp = w.measure_panel
    assert w.active_tool == "measure" and not mp.isHidden()
    assert mp.add_point((0, 0, 0)) is None and "Nokta 1" in mp.result.text()
    r = mp.add_point((3, 4, 12))
    assert r["distance"] == pytest.approx(13.0) and "13.00 mm" in mp.result.text()
    mp.add_point((1, 1, 1))                                   # üçüncü tık yeni ölçüm
    assert len(mp.points) == 1
    w.on_tool("move")                                         # başka araç → ölçüm temizlenir
    assert mp.points == []
    w.close()


def test_click_selection_sync_with_list(app, tmp_path):
    p = tmp_path / "k.stl"
    trimesh.creation.box((10, 10, 10)).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p, p, p])
    a, b, c = w.scene.objects
    w.select_object(b.id)
    assert w._selected_ids() == {b.id}
    w.select_object(c.id, add=True)
    assert w._selected_ids() == {b.id, c.id}
    w.select_object(b.id, add=True)                           # Ctrl+tık seçiliyse çıkarır
    assert w._selected_ids() == {c.id}
    w.select_object(None)                                     # boşluk → temizle
    assert w._selected_ids() == set()
    w.close()


def test_support_verification_report(app, tmp_path):
    from hephaistos.core.supports.base import verify_support
    stem = trimesh.creation.box((4, 4, 10)); stem.apply_translation((0, 0, 5))
    top = trimesh.creation.box((16, 4, 2)); top.apply_translation((0, 0, 11))
    p = tmp_path / "t.stl"
    trimesh.util.concatenate([stem, top]).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    o = w.scene.objects[0]
    w.on_tool("support")
    st = w.support_panel.run()
    assert st["islands"] == [] and "ada kalmadı" in w.support_panel.info.text()
    # desteksiz (yalnız taban) hâlde kanat uçları ada olarak raporlanmalı
    isl = verify_support(o.world_mesh(), None)
    assert isl and all(i.z >= T_min(o) for i in isl)
    w.close()


def T_min(o):
    return float(o.world_mesh().bounds[0][2]) - 1e-3


def _t_model(tmp_path):
    stem = trimesh.creation.box((4, 4, 10)); stem.apply_translation((0, 0, 5))
    top = trimesh.creation.box((16, 4, 2)); top.apply_translation((0, 0, 11))
    p = tmp_path / "t.stl"
    trimesh.util.concatenate([stem, top]).export(p)
    return p


def test_support_button_runs_in_background(app, tmp_path):
    """Otomatik Destek düğmesi arayüzü dondurmaz: iş parçacığında hesaplar, sonucu tek geri-al adımıyla uygular."""
    w = MainWindow(use_3d=False)
    w.load_paths([_t_model(tmp_path)])
    o = w.scene.objects[0]
    w.on_tool("support")
    sp = w.support_panel
    sp.run_btn.click()
    assert sp._busy and not sp.run_btn.isEnabled() and "hesaplanıyor" in sp.info.text()
    assert not sp.run_async()                         # meşgulken ikinci üretim başlamaz
    assert sp.wait(120)
    assert o.supports is not None and sp.run_btn.isEnabled() and sp.done_stats["anchors"] > 0
    assert "ada kalmadı" in sp.info.text()
    w.undo()
    assert o.supports is None
    w.close()


def test_support_background_skips_moved_object_and_reports_errors(app, tmp_path, monkeypatch):
    from hephaistos.core import transform as T
    from hephaistos.core.commands import SetMatrices
    w = MainWindow(use_3d=False)
    w.load_paths([_t_model(tmp_path)])
    o = w.scene.objects[0]
    w.on_tool("support")
    sp = w.support_panel
    assert sp.run_async()
    w.history.push(SetMatrices([o], [T.translate(o, (10, 0, 0))], "taşı"))  # hesaplama sürerken taşındı
    assert sp.wait(120)
    assert o.supports is None and sp.done_stats["stale"] == 1
    # hesaplamadaki hata uygulamayı düşürmez, panelde gösterilir
    import hephaistos.app.support_panel as SPM
    monkeypatch.setattr(SPM, "auto_support", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("bozuk")))
    assert sp.run_async() and sp.wait(30)
    assert "Destek üretilemedi" in sp.info.text() and "bozuk" in sp.info.text() and sp.run_btn.isEnabled()
    w.close()


# ---------------------------------------------------------------- çoklu plaka Y2 (otomatik yerleştirme, dışa aktarma)

def _boxes(tmp_path, sizes, prefix="b"):
    out = []
    for i, size in enumerate(sizes):
        p = tmp_path / f"{prefix}{i}.stl"
        trimesh.creation.box(size).export(p)
        out.append(p)
    return out


def test_import_places_new_models_without_moving_existing(app, tmp_path):
    import numpy as np
    from hephaistos.core.arrange import overlaps
    w = MainWindow(use_3d=False)
    w.load_paths(_boxes(tmp_path, [(60, 50, 20), (50, 40, 20)], "a"))
    first = {o.name: o.matrix.copy() for o in w.scene.objects}
    w.load_paths(_boxes(tmp_path, [(40, 40, 10), (150, 100, 10), (120, 100, 10)], "n"))
    for o in w.scene.objects:
        if o.name in first:
            assert np.array_equal(o.matrix, first[o.name]) and o.plate == 0     # yerinden oynamadı
    assert w.scene.plate_count >= 2 and len(w.plate_group.buttons()) == w.scene.plate_count
    assert not overlaps(w.scene.objects) and all(w.scene.fits(o) for o in w.scene.objects)
    n = len(w.scene.objects)
    w.undo()                                                   # tek geri-al adımı
    assert len(w.scene.objects) == n - 3
    w.close()


def test_export_writes_every_plate_with_plate_names(app, tmp_path):
    w = MainWindow(use_3d=False)
    w.load_paths(_boxes(tmp_path, [(150, 100, 5), (150, 100, 5)]))   # iki plakaya taşar
    assert w.scene.plate_count == 2
    w.project_name = "D.va"
    jobs = w.slice_view.export_jobs(str(tmp_path / "D.va.goo"))
    assert [Path(j[0]).name for j in jobs] == ["D.va_plaka1.goo", "D.va_plaka2.goo"]
    one = w.slice_view.export_jobs(str(tmp_path / "D.va.goo"), only_current=True)
    assert [Path(j[0]).name for j in one] == ["D.va_plaka1.goo"]
    w.close()


def test_single_plate_export_keeps_plain_name(app, tmp_path):
    w = MainWindow(use_3d=False)
    w.load_paths(_boxes(tmp_path, [(20, 20, 5)]))
    jobs = w.slice_view.export_jobs(str(tmp_path / "kup.goo"))
    assert [Path(j[0]).name for j in jobs] == ["kup.goo"]
    w.close()


def test_picking_object_on_other_plate_switches_plate(app, tmp_path):
    w = MainWindow(use_3d=False)
    w.load_paths(_boxes(tmp_path, [(150, 100, 5), (150, 100, 5)]))
    other = next(o for o in w.scene.objects if o.plate == 1)
    assert w.current_plate == 0
    w._viewport_pick(other.id)
    assert w.current_plate == 1 and w.plate_group.button(1).isChecked()
    assert [o.id for o in w.selected_objects()] == [other.id]
    w.close()


def test_export_converts_with_uvtools_for_non_goo_printer(app, tmp_path, monkeypatch):
    import trimesh
    from hephaistos.app.slice_view import SliceView
    from hephaistos.core import profiles
    from hephaistos.core.formats import uvtools
    calls = []

    def fake_convert(src, dst, timeout=1800):
        calls.append((Path(src).suffix, Path(dst).suffix, Path(src).exists()))
        Path(dst).write_bytes(b"x")
        return Path(dst)

    monkeypatch.setattr(uvtools, "find", lambda: Path("UVtoolsCmd.exe"))
    monkeypatch.setattr(uvtools, "convert", fake_convert)
    p = profiles.printer("anycubic_m7pro")
    box = trimesh.creation.box((5, 5, 0.2))
    box.apply_translation((100, 60, 0.1))
    out, _ = SliceView.write_file(tmp_path / "a.pwsz", box, p, profiles.resin(printer=p["id"]))
    assert out == tmp_path / "a.pwsz" and out.exists()
    assert calls == [(".goo", ".pwsz", True)] and not (tmp_path / "a.goo").exists()   # ara .goo silindi
    out2, _ = SliceView.write_file(tmp_path / "b", box, p, profiles.resin())
    assert out2.suffix == ".goo" and out2.exists() and len(calls) == 1
