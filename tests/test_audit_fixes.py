"""2026-12-26 denetiminde bulunan hataların testleri (her test düzeltmeden önce kırmızıydı)."""
import os
import time

import numpy as np
import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.app import main_window as MW  # noqa: E402
from hephaistos.core import profiles  # noqa: E402
from hephaistos.core import transform as T  # noqa: E402
from hephaistos.core.commands import SetMatrices  # noqa: E402
from hephaistos.core.scene import Scene, SceneObject  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(app):
    w = MW.MainWindow(use_3d=False)
    yield w
    w.dirty = False
    w.close()


def add(w, mesh, name="k"):
    o = w.scene.add(name, mesh)
    w._history_changed()
    return o


def box_at(size, at=(0, 0, 0)):
    b = trimesh.creation.box(size)
    b.apply_translation(at)
    return b


def open_box(size=20):
    m = trimesh.creation.box((size,) * 3)
    m.update_faces(np.arange(12) != 0)
    return m


def supported_sphere(w):
    o = add(w, trimesh.creation.icosphere(subdivisions=3, radius=8))
    w.support_panel.run()
    return o


def test_rotated_part_is_sliced_again(win):
    o = add(win, trimesh.creation.box((40, 10, 1)))
    win.slice_view.load(block=True)
    win.history.push(SetMatrices([o], [T.rotate(o, "z", 90)], "döndür"))    # köşe toplamı değişmez
    win.slice_view.load(block=True)
    seg = win.slice_view.sr.layer_segments(5)
    assert np.ptp(seg[:, 0]) == pytest.approx(10, abs=0.01) and np.ptp(seg[:, 1]) == pytest.approx(40, abs=0.01)


def test_old_slice_is_not_exported_while_slicing(win, app, tmp_path):
    sv = win.slice_view
    add(win, trimesh.creation.box((10, 10, 1)))
    win.scene.plate_count = 2
    sv.load(block=True)
    add(win, trimesh.creation.box((5, 5, 2)), "k2")
    sv.load(block=False)
    assert not sv.export_btn.isEnabled() and not sv.export_all_btn.isEnabled()
    assert sv.export_jobs(tmp_path / "a.goo", only_current=True)[0][2] is None
    t0 = time.time()
    while sv.sr is None and time.time() - t0 < 30:
        app.processEvents()
        time.sleep(0.01)
    assert sv.sr.n_layers == 40 and sv.export_btn.isEnabled() and sv.export_all_btn.isEnabled()


def ringed_box(z):
    """10×10×10 kutu; yan yüzleri `z` yüksekliğinde yatay kenar halkasıyla bölünmüş."""
    xy = np.array([[0, 0], [10, 0], [10, 10], [0, 10]], float)
    v = np.vstack([np.c_[xy, np.full(4, h)] for h in (0.0, z, 10.0)])
    f = [[0, 2, 1], [0, 3, 2], [8, 9, 10], [8, 10, 11]]
    for r in (0, 4):
        for i in range(4):
            a, b = r + i, r + (i + 1) % 4
            f += [[a, b, b + 4], [a, b + 4, a + 4]]
    m = trimesh.Trimesh(v, f, process=False)
    assert m.is_watertight
    return m


RING_Z = [1.025, 2.175, 4.075, 4.325, 4.575, 8.125]      # tam kesit düzlemi, yuvarlamanın kaydığı yükseklikler


@pytest.mark.parametrize("z", RING_Z)
def test_no_blank_layer_when_vertices_lie_on_slice_plane(z):
    from hephaistos.core.slicing.slicer import slice_mesh
    sr = slice_mesh(ringed_box(z), 0.05)
    assert sr.n_layers == 200 and np.diff(sr.starts).min() >= 4


@pytest.mark.parametrize("z", RING_Z)
def test_island_check_keeps_triangles_on_slice_plane(z):
    from hephaistos.core.analysis import island_slices
    i = round(z / 0.05 - 0.5)
    part = island_slices(ringed_box(z), only_layers=[i])
    assert len(part.layer_segments(i)) >= 4 and len(part.layer_segments(i - 1)) >= 4


@pytest.mark.parametrize("how", ["araç çubuğu", "panel"])
def test_drop_keeps_supports_on_plate(win, how):
    o = supported_sphere(win)
    win.history.push(SetMatrices([o], [T.translate(o, (0, 0, 7))], "taşı"))
    if how == "panel":
        win.transform_panel._drop()
    else:
        win.on_tool("onplate")
    assert o.supports.bounds[0][2] == pytest.approx(0, abs=1e-6)
    assert o.world_bounds()[0][2] == pytest.approx(5, abs=1e-3)      # desteklerin üstünde kalır


def test_repair_does_not_hollow_overlapping_parts():
    from hephaistos.core.repair import repair
    a = trimesh.creation.icosphere(subdivisions=3, radius=10)
    for dx in (9, -9):
        b = trimesh.creation.icosphere(subdivisions=3, radius=6)
        b.apply_translation((dx, 0, 0))
        fixed, _ = repair(trimesh.util.concatenate([a, b]))
        assert all(x.volume > 0 for x in fixed.split(repair=False))


def test_drilling_open_mesh_repairs_it_first():
    from hephaistos.core.holes import drill, drill_many
    hole = dict(point=(0, 0, -10), direction=(0, 0, 1.0), diameter=2.0, depth=5.0)
    for out in (drill_many(open_box(), [hole]), drill(open_box(), **hole)):
        assert out.is_watertight and 7900 < out.volume < 8000


def test_drilling_unusable_mesh_is_an_error():
    from hephaistos.core.holes import drill_many
    tri = trimesh.Trimesh([[0, 0, 0], [5, 0, 0], [0, 5, 0]], [[0, 1, 2]], process=False)
    with pytest.raises(ValueError):
        drill_many(tri, [dict(point=(1, 1, 0), direction=(0, 0, 1.0), diameter=1.0, depth=2.0)])


def test_hollow_panel_keeps_model_when_drilling_fails(win, monkeypatch):
    from hephaistos.app import hollow_panel as HP

    def fail(*_a):
        raise ValueError("model kapalı değil")
    monkeypatch.setattr(HP.H, "drill_many", fail)
    o = add(win, trimesh.creation.icosphere(subdivisions=3, radius=10))
    mesh = o.mesh
    win.hollow_panel.set_mode("hollow")
    assert win.hollow_panel.run() == {}
    assert o.mesh is mesh and not win.history.can_undo and "kapalı değil" in win.hollow_panel.info.text()


def test_conversion_leaves_existing_goo_alone(win, tmp_path, monkeypatch):
    from hephaistos.cli import main
    from hephaistos.core import calibration as C
    from hephaistos.core.formats import uvtools
    monkeypatch.setattr(uvtools, "find", lambda: tmp_path / "UVtoolsCmd.exe")
    monkeypatch.setattr(uvtools, "convert", lambda a, b: b.write_bytes(b"ctb" if a.exists() else b""))
    monkeypatch.setattr(C, "export_ladder", lambda p, *_a: (p.write_bytes(b"goo"), []))
    mine = tmp_path / "parca.goo"
    mine.write_bytes(b"benim")
    out = tmp_path / "parca.ctb"
    stl = tmp_path / "k.stl"
    trimesh.creation.box((5, 5, 1)).export(stl)
    for write in (lambda: win.slice_view.write_file(out, box_at((5, 5, 1), (20, 20, 0.5)), win.printer, win.resin),
                  lambda: win.export_ladder(out, block=True),
                  lambda: main(["slice", str(stl), "-o", str(out)])):
        write()
        assert out.read_bytes() == b"ctb" and mine.read_bytes() == b"benim"
        out.unlink()


def test_unsaved_work_is_asked_before_close_and_open(win, tmp_path, monkeypatch):
    from hephaistos.core import project as P
    other = tmp_path / "diger.hep"
    s = Scene()
    s.add("diger", trimesh.creation.box((5, 5, 5)))
    P.save(s, other)
    answer = ["cancel"]
    monkeypatch.setattr(MW.MainWindow, "_ask_unsaved", lambda self: answer[0])
    win.show()
    add(win, trimesh.creation.box((5, 5, 5)), "benim")
    win.autosave()
    assert not win.close() and win.isVisible()                                 # vazgeç: pencere açık kalır
    assert not win.open_project(other) and win.scene.objects[0].name == "benim"
    win.project_path = tmp_path / "kayit.hep"
    answer[0] = "save"
    assert win.open_project(other) and win.scene.objects[0].name == "diger"
    assert P.load(tmp_path / "kayit.hep")[0].objects[0].name == "benim"
    add(win, trimesh.creation.box((5, 5, 5)))
    win.autosave()
    answer[0] = "discard"
    assert win.close() and not P.has_recovery()                                # bilerek atılan iş geri önerilmez


def test_supports_outside_plate_do_not_fit():
    s = Scene()
    o = s.add("k", trimesh.creation.box((10, 10, 10)))
    o.matrix = T.translate(o, (0.2 - o.world_bounds()[0][0], 0, 0))
    assert s.fits(o)
    o.supports = box_at((5, 5, 5), (0, 60, 2.5))
    assert not s.fits(o)


@pytest.mark.parametrize("fn", [lambda o, i: T.lay_flat_face(o, i), lambda o, i: T.lay_flat_largest(o)])
def test_lay_flat_after_uneven_scale(fn):
    w = trimesh.intersections.slice_mesh_plane(trimesh.creation.box((10, 30, 10)), [-1, 0, -1], [0, 0, 0], cap=True)
    face = int(w.facets[int(np.argmax(w.facets_area))][0])
    o = SceneObject("w", w)
    o.matrix = T.scale(o, (1, 1, 3))
    o.matrix = fn(o, face)
    assert (o.world_mesh().triangles[:, :, 2].max(axis=1) < 1e-6).any()        # bir yüz tam plakada


def test_project_keeps_support_points(win, tmp_path):
    from hephaistos.core import project as P
    o = supported_sphere(win)
    P.save(win.scene, tmp_path / "a.hep")
    b = P.load(tmp_path / "a.hep")[0].objects[0].anchors
    assert len(b) == len(o.anchors) > 0
    assert np.allclose(b.points, o.anchors.points) and np.allclose(b.normals, o.anchors.normals)
    assert (b.kinds == o.anchors.kinds).all()


def test_toolbar_duplicate_copies_selection(win):
    a = add(win, trimesh.creation.box((5, 5, 5)), "A")
    add(win, trimesh.creation.box((6, 6, 6)), "B")
    win.select_object(a.id)
    win.on_tool("duplicate")
    assert [o.mesh for o in win.scene.objects].count(a.mesh) == 2


def test_opening_smaller_project_removes_plate_tabs(win, tmp_path):
    from hephaistos.core import project as P
    s = Scene()
    s.add("a", trimesh.creation.box((5, 5, 5)))
    P.save(s, tmp_path / "tek.hep")
    win.add_plate()
    win.add_plate()
    win.open_project(tmp_path / "tek.hep")
    assert len(win.plate_group.buttons()) == win.scene.plate_count == 1
    win.add_plate()
    assert [b.text() for b in win.plate_group.buttons()] == ["Plaka 1", "Plaka 2"] and win.current_plate == 1


@pytest.mark.parametrize("bad", [{"exposure_s": "2,5"}, {"bottom_layers": "iki"}, {"normal": 3}])
def test_bad_user_resin_is_skipped(bad):
    import json
    n = len(profiles.resins())
    d = profiles.user_dir("resins")
    d.mkdir(parents=True, exist_ok=True)
    data = dict(profiles.resin().data, id="bozuk", **bad)
    (d / "bozuk.json").write_text(json.dumps(data), "utf-8")
    (d / "liste.json").write_text("[1, 2]", "utf-8")
    (d / "sayi.json").write_text("5", "utf-8")
    assert len(profiles.resins()) == n
    with pytest.raises(ValueError):
        profiles.save_user(data, "resins")


def test_bad_user_printer_and_support_preset_are_skipped():
    import json
    from hephaistos.core.supports import presets as SP
    n, m = len(profiles.printers()), len(SP.presets())
    for kind, data in (("printers", dict(profiles.printer().data, id="bozuk", resolution=["a", 2])),
                       ("supports", dict(SP.presets()[0], id="bozuk", spacing="iki"))):
        profiles.user_dir(kind).mkdir(parents=True, exist_ok=True)
        (profiles.user_dir(kind) / "bozuk.json").write_text(json.dumps(data), "utf-8")
    assert len(profiles.printers()) == n and len(SP.presets()) == m


def test_broken_project_shows_message(win, tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(MW.QMessageBox, "warning", lambda *a: seen.append(a[2]))
    add(win, trimesh.creation.box((5, 5, 5)))
    (tmp_path / "bozuk.hep").write_bytes(b"xx")
    win.load_paths([tmp_path / "bozuk.hep"])
    assert "bozuk.hep" in seen[0] and len(win.scene.objects) == 1


def test_dropped_project_is_opened(win, tmp_path):
    from types import SimpleNamespace
    from PySide6.QtCore import QUrl
    from hephaistos.core import project as P
    s = Scene()
    s.add("a", trimesh.creation.box((5, 5, 5)))
    P.save(s, tmp_path / "a.hep")
    urls = [QUrl.fromLocalFile(str(tmp_path / "a.hep"))]
    win.dropEvent(SimpleNamespace(mimeData=lambda: SimpleNamespace(urls=lambda: urls)))
    assert [o.name for o in win.scene.objects] == ["a"]


def test_cli_places_models_side_by_side_on_chosen_printer(tmp_path):
    from hephaistos.cli import _load_meshes
    files = []
    for i, n in enumerate((10, 12)):
        files.append(tmp_path / f"m{i}.stl")
        trimesh.creation.box((n, n, 2)).export(files[-1])
    p = profiles.printer("mars5")
    a, b = (x.bounds for x in _load_meshes(files, False, 1, p).split())
    assert (a[1][:2] < b[0][:2]).any() or (b[1][:2] < a[0][:2]).any()
    one = _load_meshes(files[:1], False, 1, p).bounds
    assert one[:, :2].mean(axis=0) == pytest.approx(np.array(p.build_volume[:2]) / 2, abs=1e-3)
    trimesh.creation.box((100, 60, 2)).export(files[0])
    trimesh.creation.box((100, 60, 2)).export(files[1])
    with pytest.raises(SystemExit, match="sığmıyor"):
        _load_meshes(files, False, 1, p)


def test_small_shell_filter_keeps_large_open_body():
    from hephaistos.core.repair import filter_small_shells
    crumb = box_at((0.2, 0.2, 0.2), (40, 0, 0))
    out, n = filter_small_shells(trimesh.util.concatenate([open_box(), crumb]))
    assert n == 1 and len(out.faces) == 11
    out, n = filter_small_shells(crumb)                    # her şey küçükse (ör. metre birimli dosya) silinmez
    assert n == 0 and len(out.faces) == 12


def test_prepare_counts_only_real_repairs():
    from hephaistos.core import prepare as PR
    s = PR.PrepareSettings(orient=False, support=False, arrange=False)

    def note(mesh):
        return PR.run([SceneObject("k", mesh)], [], (218.88, 122.88, 260), 1, 0, s).notes["repair"]
    assert note(trimesh.creation.box()) == "onarım gerekmedi"
    assert note(open_box()) == "1 model onarıldı"


def test_verify_rounds_respect_unsupported_area():
    from hephaistos.core.supports.base import SupportSettings, auto_support
    st = SupportSettings()
    st.anchors.exclude_spheres = [(np.array([0, 0, st.z_lift]), 3.0)]
    _, res = auto_support(trimesh.creation.icosphere(subdivisions=3, radius=8), st)
    assert (np.linalg.norm(res.anchors.points - [0, 0, st.z_lift], axis=1) > 3).all()
