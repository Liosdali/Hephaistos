"""Düzlemsel kes + pimler (19.18, onaylı tasarım K-A)."""
import os

import numpy as np
import pytest
import trimesh

from hephaistos.core.cut import CutSettings, cut, pin_points

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _cyl():
    c = trimesh.creation.cylinder(radius=15, height=60)
    c.apply_translation((100, 60, 30))
    return c


def test_cut_halves_with_pin_holes_and_separate_pins():
    c = _cyl()
    r = cut(c, CutSettings(axis="z", offset=30.0))
    a, b = r.parts
    assert a.is_watertight and b.is_watertight and len(r.pins) == len(r.pin_points) >= 1
    hole = np.pi * (1.5 + 0.15) ** 2 * (4.0 + 0.15) * len(r.pins)
    assert a.volume + b.volume == pytest.approx(c.volume - 2 * hole, rel=0.02)
    for part in (a, b):
        assert part.bounds[0][2] == pytest.approx(0.0, abs=1e-6)            # plakaya yatırıldı
        assert part.extents[2] == pytest.approx(30.0, abs=0.01)
    for pin in r.pins:
        assert pin.is_watertight and max(pin.extents) == pytest.approx(7.8, abs=0.05)


def test_cut_options_and_errors():
    c = _cyl()
    r = cut(c, CutSettings(axis="x", offset=100.0, connector="none", lay_flat=False))
    assert not r.pins and sum(p.volume for p in r.parts) == pytest.approx(c.volume, rel=1e-3)
    with pytest.raises(ValueError, match="kesmiyor"):
        cut(c, CutSettings(axis="z", offset=200.0))
    assert len(pin_points(c, np.array([0, 0, 1.0]), np.array([0, 0, 30.0]), 3.0, max_pins=1)) == 1


def test_hex_pin_volume_and_flat_clearance():
    c = _cyl()
    r = cut(c, CutSettings(axis="z", offset=30.0, pin_shape="hex", max_pins=1))
    pin = r.pins[0]
    area = 3 * np.sqrt(3) / 2 * 1.5 ** 2
    assert pin.volume == pytest.approx(area * 7.8, rel=0.02)
    from hephaistos.core.cut import _hole_radius
    assert _hole_radius(1.5, 0.15, "hex") * np.cos(np.pi / 6) == pytest.approx(1.5 * np.cos(np.pi / 6) + 0.15)


def test_tapered_dowel_is_narrow_at_tips():
    r = cut(_cyl(), CutSettings(axis="z", offset=30.0, taper=0.7, max_pins=1, lay_flat=False))
    pin = r.pins[0]
    tip = pin.section(plane_origin=pin.bounds[1] - [0, 0, 0.05], plane_normal=[0, 0, 1])
    assert tip.to_2D()[0].area < np.pi * 1.5 ** 2 * 0.7 ** 2 * 1.1
    assert pin.is_watertight


def test_cut_panel_replaces_object_in_one_undo_step(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hephaistos.app.main_window import MainWindow
    p = tmp_path / "c.stl"
    trimesh.creation.cylinder(radius=10, height=40).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    w.on_tool("cut")
    cp = w.cut_panel
    assert w.tool_panel.title.text() == "Kes" and cp.isEnabled()
    cp.pos.setValue(500)
    lo, hi = w.scene.objects[0].world_bounds()
    assert cp.offset.value() == pytest.approx((lo[2] + hi[2]) / 2, abs=0.05)
    h = len(w.history.history())
    new = cp.run()
    names = [o.name for o in w.scene.objects]
    assert len(new) >= 3 and any("pim" in n for n in names) and len(w.scene.objects) == len(new)
    assert w.history.history()[h:] == ["kes"]
    w.undo()
    assert len(w.scene.objects) == 1


def test_plug_moves_peg_to_b_and_keeps_volume():
    c = _cyl()
    r = cut(c, CutSettings(axis="z", offset=30.0, connector="plug", max_pins=1, lay_flat=False))
    a, b = r.parts
    assert not r.pins and a.is_watertight and b.is_watertight
    assert b.bounds[1][2] == pytest.approx(30.0 + 4.0, abs=0.05)       # çıkıntı a'ya 4 mm girer
    clearance = np.pi * (1.65 ** 2 * 4.15 - 1.5 ** 2 * 4.0)
    assert a.volume + b.volume == pytest.approx(c.volume - clearance, rel=0.01)


def test_plug_part_is_laid_with_cut_face_up():
    r = cut(_cyl(), CutSettings(axis="z", offset=30.0, connector="plug", max_pins=1))
    b = r.parts[1]
    assert b.bounds[0][2] == pytest.approx(0.0, abs=1e-6)
    top = b.section(plane_origin=[0, 0, b.bounds[1][2] - 0.05], plane_normal=[0, 0, 1])
    assert top.to_2D()[0].area < 10                                       # en üstte yalnız pim kesiti var


def test_dovetail_rail_spans_section_and_is_watertight():
    box = trimesh.creation.box((60, 20, 40))
    box.apply_translation((100, 60, 20))
    r = cut(box, CutSettings(axis="z", offset=20.0, connector="dovetail", lay_flat=False))
    a, b = r.parts
    assert a.is_watertight and b.is_watertight and not r.pins
    assert b.bounds[1][2] == pytest.approx(23.0, abs=0.05)
    assert b.extents[0] == pytest.approx(60.0, abs=0.05)                  # ray uzun eksende, dışarı taşmaz
    top = b.section(plane_origin=[0, 0, 22.9], plane_normal=[0, 0, 1]).to_2D()[0]
    assert min(top.extents) > 6.0                                         # uçta tabandan geniş


def test_dovetail_too_wide_for_section_raises():
    box = trimesh.creation.box((60, 5, 40))
    with pytest.raises(ValueError, match="kırlangıç"):
        cut(box, CutSettings(axis="z", offset=0.0, connector="dovetail", dovetail_width=6.0))


def test_cut_gap_removes_slab():
    c = _cyl()
    r = cut(c, CutSettings(axis="z", offset=30.0, connector="none", cut_gap=1.0, lay_flat=False))
    a, b = r.parts
    assert a.bounds[0][2] == pytest.approx(30.5, abs=1e-3) and b.bounds[1][2] == pytest.approx(29.5, abs=1e-3)


def test_cut_gap_lengthens_plug():
    r = cut(_cyl(), CutSettings(axis="z", offset=30.0, connector="plug", cut_gap=1.0, max_pins=1, lay_flat=False))
    assert r.parts[1].bounds[1][2] == pytest.approx(30.5 + 4.0, abs=0.05)


def test_cut_panel_plug_hex_makes_no_pin_objects(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hephaistos.app.main_window import MainWindow
    p = tmp_path / "c.stl"
    trimesh.creation.cylinder(radius=10, height=40).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    w.on_tool("cut")
    cp = w.cut_panel
    next(b for b in cp.connector.buttons() if b.property("conn") == "plug").setChecked(True)
    cp.pin_shape.setCurrentIndex(cp.pin_shape.findData("hex"))
    s = cp.settings()
    assert (s.connector, s.pin_shape, s.cut_gap) == ("plug", "hex", 0.0)
    new = cp.run()
    assert len(new) == 2 and not any("pim" in o.name for o in w.scene.objects)


@pytest.mark.parametrize("conn,side,gap", [("plug", "b", 1.0), ("plug", "a", 1.0), ("plug", "a", 0.0),
                                           ("dovetail", "b", 1.0)])
def test_male_connector_is_fused_to_its_part(conn, side, gap):
    box = trimesh.creation.box((60, 20, 60))
    box.apply_translation((100, 60, 30))
    r = cut(box, CutSettings(axis="z", offset=30.0, connector=conn, plug_side=side, cut_gap=gap, max_pins=1,
                             lay_flat=False))
    for part in r.parts:
        assert len(part.split(only_watertight=False)) == 1


def test_tapered_hole_keeps_full_clearance_at_tip():
    from hephaistos.core.cut import _hole_radius, _hole_taper
    for shape in ("circle", "hex"):
        rh = _hole_radius(1.5, 0.15, shape)
        tip_gap = (rh * _hole_taper(1.5, 0.15, shape, 0.5) - 1.5 * 0.5) * np.cos(np.pi / (32 if shape == "circle" else 6))
        assert tip_gap == pytest.approx(0.15)


def _cut_panel(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hephaistos.app.main_window import MainWindow
    p = tmp_path / "c.stl"
    trimesh.creation.cylinder(radius=10, height=40).export(p)
    w = MainWindow(use_3d=False)
    w.load_paths([p])
    w.on_tool("cut")
    return w, w.cut_panel


def _pick_conn(cp, conn):
    next(b for b in cp.connector.buttons() if b.property("conn") == conn).click()


def test_cut_panel_plug_side_choice(tmp_path):
    w, cp = _cut_panel(tmp_path)
    _pick_conn(cp, "plug")
    assert cp._conn_form.isRowVisible(cp.plug_side)
    cp.plug_side.setCurrentIndex(cp.plug_side.findData("a"))
    assert cp.settings().plug_side == "a"
    _pick_conn(cp, "pin")
    assert not cp._conn_form.isRowVisible(cp.plug_side)


def test_dovetail_flank_clearance_is_full_tolerance():
    from hephaistos.core.cut import _dovetail_profile
    a, b = np.array(_dovetail_profile(6.0, 3.0, 15.0, 0.0)), np.array(_dovetail_profile(6.0, 3.0, 15.0, 0.15))
    p0, p1 = a[1], a[2]                                   # sağ kanat
    d = p1 - p0
    nrm = np.array([d[1], -d[0]]) / np.linalg.norm(d)     # dışa dik
    assert abs(np.dot(b[2] - p0, nrm)) == pytest.approx(0.15, abs=1e-9)
    assert b[2][1] - a[2][1] == pytest.approx(0.15)       # tepe de tol kadar


def test_dovetail_open_section_raises_turkish():
    from hephaistos.core.cut import _dovetail_shape
    sheet = trimesh.Trimesh(vertices=[[0, 0, -1], [10, 0, -1], [0, 0, 1]], faces=[[0, 1, 2]], process=False)
    with pytest.raises(ValueError, match="kapalı"):
        _dovetail_shape(sheet, np.array([0, 0, 1.0]), np.zeros(3), 6.0, 3.0, 15.0, 1)


def test_dovetail_across_hollow_section_reports_note():
    outer = trimesh.creation.cylinder(radius=20, height=40)
    inner = trimesh.creation.cylinder(radius=12, height=50)
    tube = outer.difference(inner)
    r = cut(tube, CutSettings(axis="z", offset=0.0, connector="dovetail", lay_flat=False))
    assert "2 ayrı" in r.note
    solid = cut(_cyl(), CutSettings(axis="z", offset=30.0, connector="dovetail", lay_flat=False))
    assert solid.note == ""


def test_cut_panel_polygon_pin_label_says_corner(tmp_path):
    w, cp = _cut_panel(tmp_path)
    lbl = cp._conn_form.labelForField(cp.pin_d)
    assert lbl.text() == "Pim Ø"
    cp.pin_shape.setCurrentIndex(cp.pin_shape.findData("square"))
    assert "köşe" in lbl.text()


@pytest.mark.parametrize("conn,count", [("none", 0), ("pin", 1), ("plug", 1), ("dovetail", 1)])
def test_connector_preview_shapes(conn, count):
    from hephaistos.core.cut import connector_preview
    c = _cyl()
    shapes = connector_preview(c, CutSettings(axis="z", offset=30.0, connector=conn, max_pins=1))
    assert len(shapes) == count
    for m in shapes:
        assert m.is_watertight and m.bounds[0][2] < 30.0 + 1e-6 or m.bounds[1][2] > 30.0
        assert np.all(m.bounds[0] >= c.bounds[0] - 1e-6) and np.all(m.bounds[1] <= c.bounds[1] + 1e-6)


def test_connector_preview_swallows_errors():
    from hephaistos.core.cut import connector_preview
    assert connector_preview(_cyl(), CutSettings(axis="z", offset=200.0)) == []
    assert connector_preview(_cyl(), CutSettings(axis="z", offset=30.0, pin_d=40.0)) == []


def test_cut_panel_previews_connectors(tmp_path):
    w, cp = _cut_panel(tmp_path)

    class VP:
        conn = None
        def show_plane(self, *a): pass
        def clear_plane(self): pass
        def show_connectors(self, meshes, plate=0, oid=None): self.conn = meshes
    w.viewport = VP()
    _pick_conn(cp, "dovetail")
    assert cp._conn_timer.isActive()
    cp._preview_connectors()
    assert len(w.viewport.conn) == 1


def test_connector_fit_test_coupons():
    from hephaistos.core.calibration import connector_fit_test
    mesh, coupons = connector_fit_test()
    assert [c["notches"] for c in coupons] == [1, 2, 3, 4, 5, 6, 7, 8]
    assert [c["connector"] for c in coupons] == ["pin", "plug", "plug", "plug", "plug", "dovetail", "snap", "magnet"]
    assert [c["tolerance"] for c in coupons] == [0.15, 0.10, 0.15, 0.20, 0.15, 0.15, 0.15, 0.10]
    assert mesh.bounds[0][2] == pytest.approx(0.0, abs=1e-6)
    assert mesh.extents[0] < 200 and mesh.extents[1] < 110            # Saturn 3 Ultra plakasına sığar
    bodies = mesh.split(only_watertight=False)
    boxes = [b.bounds[:, :2] for b in bodies]                         # plakada üst üste binmez (dilimde XOR olur)
    for i in range(len(boxes)):
        for j in range(i):
            lo, hi = np.maximum(boxes[i][0], boxes[j][0]), np.minimum(boxes[i][1], boxes[j][1])
            assert np.any(hi <= lo + 1e-6), (i, j)
    assert len(bodies) == 8 * 2 + sum(c["pins"] for c in coupons) and all(b.is_watertight for b in bodies)


def test_snap_peg_has_slit_head_and_locking_socket():
    c = _cyl()
    r = cut(c, CutSettings(axis="z", offset=30.0, connector="snap", max_pins=1, lay_flat=False))
    a, b = r.parts
    assert not r.pins and len(b.split(only_watertight=False)) == 1 and a.is_watertight and b.is_watertight
    assert b.bounds[1][2] == pytest.approx(34.0, abs=0.05)
    head = b.section(plane_origin=[0, 0, 32.5], plane_normal=[0, 0, 1]).to_2D()[0]
    tip = b.section(plane_origin=[0, 0, 33.8], plane_normal=[0, 0, 1]).to_2D()[0]
    assert max(head.extents) > 3.4                                         # ok başı gövdeden geniş
    assert len(tip.polygons_full) == 2                                     # yarık ucu ikiye böler
    def hole_area(z):
        s = a.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1]).to_2D()[0]
        from shapely import Polygon
        return sum(Polygon(i).area for poly in s.polygons_full for i in poly.interiors)
    assert hole_area(32.8) > hole_area(31.0) * 1.2                         # yuvada kilit boşluğu (alt kesim)


def test_manual_pins_are_used_and_validated():
    c = _cyl()                                            # merkez (100, 60), r 15
    r = cut(c, CutSettings(axis="z", offset=30.0, connector="plug", manual_pins=[(105.0, 60.0, 31.0)],
                           lay_flat=False))
    assert len(r.pin_points) == 1 and np.allclose(r.pin_points[0], (105.0, 60.0, 30.0))   # düzleme izdüşüm
    with pytest.raises(ValueError, match="2. bağlantı yeri"):
        cut(c, CutSettings(axis="z", offset=30.0, manual_pins=[(100.0, 60.0, 30.0), (114.0, 60.0, 30.0)]))


def test_ray_plane_hit():
    from hephaistos.app.viewport import ray_plane
    p = ray_plane(np.array([0, 0, 10.0]), np.array([0, 0, -1.0]), np.array([0, 0, 2.0]), np.array([0, 0, 1.0]))
    assert np.allclose(p, (0, 0, 2))
    assert ray_plane(np.zeros(3), np.array([1.0, 0, 0]), np.array([0, 0, 2.0]), np.array([0, 0, 1.0])) is None
    assert ray_plane(np.zeros(3), np.array([0, 0, -1.0]), np.array([0, 0, 2.0]), np.array([0, 0, 1.0])) is None


def test_cut_panel_manual_pin_picking(tmp_path):
    w, cp = _cut_panel(tmp_path)

    class VP:
        picking = None
        def show_plane(self, *a): pass
        def clear_plane(self): pass
        def show_connectors(self, *a, **k): pass
        def start_picking(self, cb, plane=None): self.picking = (cb, plane)
        def stop_picking(self): self.picking = None
    w.viewport = VP()
    _pick_conn(cp, "plug")
    assert cp._conn_form.isRowVisible(cp.pick_pins)
    cp.pick_pins.setChecked(True)
    cb, plane = w.viewport.picking
    o, n, plate = plane
    lo, hi = w.scene.objects[0].world_bounds()
    cb(np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, o[2]]))
    assert len(cp.settings().manual_pins) == 1 and "1" in cp.pick_pins.text()
    cp.pick_pins.setChecked(False)
    assert w.viewport.picking is None
    cp.clear_pins.click()
    assert cp.settings().manual_pins is None


def _path_cut(path, **kw):
    kw.setdefault("connector", "none")
    return cut(_cyl(), CutSettings(axis="z", offset=30.0, path=path, **kw))


def test_open_path_splits_model_even_if_short():
    c = _cyl()
    r = _path_cut([(95.0, 60.0, 30.0), (105.0, 60.0, 30.0)])             # model içinde kısa çizgi: uçlar uzatılır
    a, b = r.parts
    assert a.is_watertight and b.is_watertight
    assert a.volume == pytest.approx(c.volume / 2, rel=0.01) and b.volume == pytest.approx(c.volume / 2, rel=0.01)
    assert (a.bounds[0][1] >= 60 - 1e-6) != (b.bounds[0][1] >= 60 - 1e-6)  # bir taraf y>60, öbürü y<60


def test_zigzag_path_keeps_volume():
    c = _cyl()
    r = _path_cut([(85.0, 55.0, 30.0), (100.0, 65.0, 30.0), (115.0, 55.0, 30.0)])
    assert sum(p.volume for p in r.parts) == pytest.approx(c.volume, rel=1e-3)


def test_closed_path_cuts_out_region_and_smoothing_rounds_it():
    sq = [(95.0, 55.0, 30.0), (105.0, 55.0, 30.0), (105.0, 65.0, 30.0), (95.0, 65.0, 30.0)]
    r = _path_cut(sq, path_closed=True)
    assert r.parts[0].volume == pytest.approx(10 * 10 * 60, rel=1e-3)
    assert r.parts[1].volume == pytest.approx(_cyl().volume - 6000, rel=1e-3)
    sm = _path_cut(sq, path_closed=True, path_smooth=True)
    assert 3000 < sm.parts[0].volume < 6000 * 0.97


def test_path_cut_gap_note_and_errors():
    sq = [(95.0, 55.0, 30.0), (105.0, 55.0, 30.0), (105.0, 65.0, 30.0), (95.0, 65.0, 30.0)]
    r = _path_cut(sq, path_closed=True, cut_gap=1.0, connector="pin")
    assert sum(p.volume for p in r.parts) < _cyl().volume - 40 * 60 * 0.9
    assert len(r.pins) >= 1                                                # çizgi kesimde de pim (önceden yoktu)
    with pytest.raises(ValueError, match="kesmiyor"):
        _path_cut([(p[0] + 200, p[1], p[2]) for p in sq], path_closed=True)
    with pytest.raises(ValueError, match="nokta"):
        _path_cut([(95.0, 55.0, 30.0)])


def test_cut_panel_closed_path_mode(tmp_path):
    w, cp = _cut_panel(tmp_path)

    class VP:
        picking, path = None, None
        def show_plane(self, *a): pass
        def clear_plane(self): pass
        def show_connectors(self, *a, **k): pass
        def show_path(self, pts, closed, plate=0, oid=None): self.path = (pts, closed)
        def start_picking(self, cb, plane=None): self.picking = (cb, plane)
        def stop_picking(self): self.picking = None
    w.viewport = VP()
    cp.cut_mode.setCurrentIndex(cp.cut_mode.findData("closed"))
    assert cp._conn_box.isVisibleTo(cp) and cp.draw.isVisibleTo(cp) and not cp.pick_pins.isVisibleTo(cp)
    cp.draw.setChecked(True)
    cb, (o, n, plate) = w.viewport.picking
    lo, hi = w.scene.objects[0].world_bounds()
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    for dx, dy in ((-4, -4), (4, -4), (4, 4), (-4, 4)):
        cb(np.array([cx + dx, cy + dy, o[2]]))
    s = cp.settings()
    assert len(s.path) == 4 and s.path_closed and w.viewport.path[1] is True
    assert s.connector == "pin" and s.manual_pins is None    # çizgi kipinde de bağlantı; elle pim yeri yok
    cp.undo_point.click()
    assert len(cp.settings().path) == 3
    cb(np.array([cx - 4, cy + 4, o[2]]))
    cp.draw.setChecked(False)
    assert w.viewport.picking is None
    w.viewport = None                                 # kesimden sonraki geçmiş güncellemesi gerçek viewport ister
    new = cp.run()
    assert len(new) > 2 and any("pim" in o.name for o in new)            # varsayılan Pim: kapalı şeklin yüzlerine
    assert cp.settings().path is None and not cp.draw.isChecked()
    cp.cut_mode.setCurrentIndex(cp.cut_mode.findData("plane"))
    assert cp._conn_box.isVisibleTo(cp) and not cp.draw.isVisibleTo(cp)


def _cube_path_cut(path, **kw):
    box = trimesh.creation.box((20, 20, 20))
    return cut(box, CutSettings(axis="z", offset=0.0, connector="none", path=[(x, y, 0.0) for x, y in path], **kw))


def test_path_end_jitter_does_not_turn_the_cut():
    a, b = _cube_path_cut([(-30, 0), (5, 0), (5.05, 0.08)]).parts
    assert a.volume == pytest.approx(4000, rel=0.01) and b.volume == pytest.approx(4000, rel=0.01)


def test_self_intersecting_paths_are_rejected():
    with pytest.raises(ValueError, match="kendini kesiyor"):
        _cube_path_cut([(5, -30), (5, 5), (-5, 5), (-5, -3), (3, -3)])
    with pytest.raises(ValueError, match="kendini kesiyor"):
        _cube_path_cut([(-5, -5), (5, 5), (5, -5), (-5, 5)], path_closed=True)


def test_duplicate_points_and_oversized_gap_give_clear_errors():
    with pytest.raises(ValueError, match="nokta"):
        _cube_path_cut([(0, 0), (0, 0)])
    r = _cube_path_cut([(-3, -3), (-3, -3), (3, -3), (3, 3)], path_closed=True)
    assert r.parts[0].volume == pytest.approx(0.5 * 36 * 20, rel=0.01)
    with pytest.raises(ValueError, match="boşluğu"):
        _cube_path_cut([(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)], path_closed=True, cut_gap=2.0)


def test_manual_pins_hex_margin_and_spacing():
    box = trimesh.creation.box((20, 20, 20))
    s = dict(axis="z", offset=0.0, connector="plug", pin_shape="hex")
    with pytest.raises(ValueError, match="kenara"):
        cut(box, CutSettings(manual_pins=[(8.34, 0.0, 0.0)], **s))          # r+tol sığar, altıgen yuva sığmaz
    with pytest.raises(ValueError, match="yakın"):
        cut(box, CutSettings(manual_pins=[(0.0, 0.0, 0.0), (0.5, 0.0, 0.0)], **s))


def test_real_viewport_click_lands_on_cut_plane(app=None):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from hephaistos.app.viewport import Viewport
    v = Viewport(None, (218.88, 122.88, 260.0))
    v.resize(400, 300)
    v.show()
    app.processEvents()
    try:
        got = []
        v.start_picking(got.append, plane=(np.array([0, 0, 10.0]), np.array([0, 0, 1.0]), 0))
        target = np.array([[100.0, 60.0, 10.0]])                         # sahnede model yok: yüzey vuruşu olmaz
        v._click(v.project_points(target)[0])
        assert len(got) == 1 and np.allclose(got[0], target[0], atol=0.2)
        v.stop_picking()
        assert v._pick_plane is None
    finally:
        v.close()


def test_cut_panel_forgets_points_when_target_changes(tmp_path):
    w, cp = _cut_panel(tmp_path)
    p2 = tmp_path / "d.stl"
    trimesh.creation.box((10, 10, 10)).export(p2)
    w.load_paths([p2])
    cp._manual = [(1.0, 2.0, 3.0)]
    cp._path = [(1.0, 2.0, 3.0)]
    w.obj_list.setCurrentRow(0)
    cp.sync()
    w.obj_list.setCurrentRow(1)
    cp.sync()
    assert cp._manual == [] and cp._path == []


def test_cut_panel_refuses_picking_on_other_plate(tmp_path):
    w, cp = _cut_panel(tmp_path)

    class VP:
        active_plate, picking = 1, None
        def show_plane(self, *a): pass
        def clear_plane(self): pass
        def show_connectors(self, *a, **k): pass
        def show_path(self, *a, **k): pass
        def start_picking(self, cb, plane=None): self.picking = plane
        def stop_picking(self): self.picking = None
    w.viewport = VP()
    _pick_conn(cp, "plug")
    cp.pick_pins.setChecked(True)
    assert not cp.pick_pins.isChecked() and w.viewport.picking is None and "plaka" in cp.info.text().lower()


def _bar():
    return trimesh.creation.box((60, 20, 20))                            # x −30..30, y −10..10, z −10..10


@pytest.mark.parametrize("conn", ["pin", "plug", "snap"])
def test_path_cut_with_connectors(conn):
    path = [(-40.0, 0.0, 0.0), (40.0, 0.0, 0.0)]                         # y=0 dikey perde
    r = cut(_bar(), CutSettings(axis="z", offset=0.0, connector=conn, path=path, max_pins=2))
    a, b = r.parts
    assert len(r.pin_points) >= 1 and all(abs(p[1]) < 1e-6 for p in r.pin_points)   # pimler kesik yüzde
    for part in (a, b):
        assert part.is_watertight and len(part.split(only_watertight=False)) == 1
    assert (len(r.pins) >= 1) == (conn == "pin")
    if conn != "pin":
        carrier = b if a.bounds[0][1] >= -1e-6 else a                     # çıkıntı parça 2'de (karşı taraf)
        other = a if carrier is b else b
        assert carrier.volume > other.volume                              # pim malzemesi ona taşındı


def test_path_cut_connectors_on_zigzag_and_closed():
    zig = [(-40.0, -4.0, 0.0), (0.0, 4.0, 0.0), (40.0, -4.0, 0.0)]
    r = cut(_bar(), CutSettings(axis="z", offset=0.0, connector="plug", path=zig))
    assert len(r.pin_points) >= 2 and all(len(p.split(only_watertight=False)) == 1 for p in r.parts)
    sq = [(-15.0, -6.0, 0.0), (15.0, -6.0, 0.0), (15.0, 6.0, 0.0), (-15.0, 6.0, 0.0)]
    rc = cut(_bar(), CutSettings(axis="z", offset=0.0, connector="pin", path=sq, path_closed=True))
    assert len(rc.pins) >= 1 and all(p.is_watertight for p in rc.parts)


def test_path_cut_dovetail_note_and_no_room_error():
    r = cut(_bar(), CutSettings(axis="z", offset=0.0, connector="dovetail", path=[(-40.0, 0.0, 0.0), (40.0, 0.0, 0.0)]))
    assert "kırlangıç" in r.note.lower()
    with pytest.raises(ValueError, match="pim"):
        cut(_bar(), CutSettings(axis="z", offset=0.0, connector="pin", pin_d=11.0,
                                path=[(-40.0, 0.0, 0.0), (40.0, 0.0, 0.0)]))


def test_smoothed_path_still_gets_pins():
    wave = [(-40.0, -3.0, 0.0), (-13.0, 3.0, 0.0), (13.0, -3.0, 0.0), (40.0, 3.0, 0.0)]
    r = cut(_bar(), CutSettings(axis="z", offset=0.0, connector="plug", path=wave, path_smooth=True))
    assert len(r.pin_points) >= 1 and all(len(p.split(only_watertight=False)) == 1 for p in r.parts)


def test_magnet_pockets_marks_and_volume():
    c = _cyl()
    s = CutSettings(axis="z", offset=30.0, connector="magnet", magnet_d=6.0, magnet_h=2.0, tolerance=0.1,
                    max_pins=1, lay_flat=False)
    r = cut(c, s)
    a, b = r.parts
    assert not r.pins and len(r.pin_points) == 1 and a.is_watertight and b.is_watertight
    from shapely import Polygon
    def hole_area(m, z):
        sec = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1]).to_2D()[0]
        return sum(Polygon(i).area for p in sec.polygons_full for i in p.interiors)
    assert hole_area(a, 31.0) == pytest.approx(np.pi * 3.1 ** 2, rel=0.03)     # parça 1'de 2 mm yuva
    assert hole_area(b, 29.0) == pytest.approx(np.pi * 3.1 ** 2, rel=0.03)
    assert hole_area(a, 32.5) == 0 and hole_area(b, 27.5) == 0                 # yuva derinliği 2 mm
    dot = np.pi * 0.5 ** 2 * 0.5
    assert b.volume == pytest.approx(a.volume - dot, abs=0.15)                 # parça 2'de bir nokta fazla


def test_magnet_pocket_must_not_pierce_and_works_in_path_cut():
    plate = trimesh.creation.box((40, 40, 3))
    with pytest.raises(ValueError, match="taşıyor"):
        cut(plate, CutSettings(axis="z", offset=0.0, connector="magnet", magnet_h=2.0))
    r = cut(_bar(), CutSettings(axis="z", offset=0.0, connector="magnet", magnet_d=5.0, magnet_h=3.0,
                                path=[(-40.0, 0.0, 0.0), (40.0, 0.0, 0.0)]))
    assert len(r.pin_points) >= 1 and not r.pins and all(p.is_watertight for p in r.parts)


def test_cut_panel_magnet_presets(tmp_path):
    w, cp = _cut_panel(tmp_path)
    _pick_conn(cp, "magnet")
    assert cp._conn_form.isRowVisible(cp.magnet_preset) and not cp._conn_form.isRowVisible(cp.pin_d)
    cp.magnet_preset.setCurrentIndex(cp.magnet_preset.findData("8x3"))
    s = cp.settings()
    assert (s.connector, s.magnet_d, s.magnet_h) == ("magnet", 8.0, 3.0)


def test_cut_panel_location_label_follows_connector(tmp_path):
    w, cp = _cut_panel(tmp_path)
    lbl = cp._conn_form.labelForField(cp.pick_pins)
    _pick_conn(cp, "magnet")
    assert lbl.text() == "Mıknatıs yeri"
    _pick_conn(cp, "plug")
    assert lbl.text() == "Pim yeri"


def _bodies_ok(r):
    return all(p.is_watertight and len(p.split(only_watertight=False)) == 1 for p in r.parts)


def test_magnet_marks_on_tilted_plane_and_curved_paths_keep_parts_whole():
    sphere = trimesh.creation.icosphere(subdivisions=3, radius=20)
    assert _bodies_ok(cut(sphere, CutSettings(axis="z", tilt_x=30, tilt_y=20, connector="magnet", lay_flat=False)))
    wave = [(-40.0, -3.0, 0.0), (-13.0, 3.0, 0.0), (13.0, -3.0, 0.0), (40.0, 3.0, 0.0)]
    for smooth in (False, True):
        r = cut(_bar(), CutSettings(axis="z", offset=0.0, connector="magnet", magnet_d=5.0, magnet_h=2.0,
                                    path=wave, path_smooth=smooth))
        assert r.pin_points and _bodies_ok(r)


def test_magnet_needs_real_wall_and_no_overlapping_pockets():
    thin = trimesh.creation.box((40, 40, 4.01))
    with pytest.raises(ValueError, match="taşıyor"):
        cut(thin, CutSettings(axis="z", offset=0.0, connector="magnet", magnet_h=2.0))
    block = trimesh.creation.box((60, 60, 20))
    slot = [(-2.5, -20.0, 0.0), (2.5, -20.0, 0.0), (2.5, 20.0, 0.0), (-2.5, 20.0, 0.0)]
    with pytest.raises(ValueError, match="çakış"):
        cut(block, CutSettings(axis="z", offset=0.0, connector="magnet", magnet_d=5.0, magnet_h=3.0,
                               path=slot, path_closed=True))


def test_magnet_messages_do_not_say_pin():
    with pytest.raises(ValueError) as e:
        cut(trimesh.creation.box((12, 12, 20)), CutSettings(axis="z", offset=0.0, connector="magnet"))
    assert "mıknatıs" in str(e.value) and "Pim" not in str(e.value)


def test_coupon_notches_stay_on_the_block():
    from hephaistos.core.calibration import notch_xs
    xs = notch_xs(16.0, 8)
    assert len(xs) == 8 and max(xs) + 0.4 < 8.0 - 0.5 and min(np.diff(xs)) >= 1.5


def test_socket_orientation_coupons():
    from shapely import Polygon
    from hephaistos.core.calibration import socket_orientation_test
    mesh, coupons = socket_orientation_test()
    assert [(c["kind"], c["opening"], c["notches"]) for c in coupons] == [
        ("magnet", "down", 1), ("magnet", "up", 2), ("pin", "down", 3), ("pin", "up", 4)]
    bodies = sorted(mesh.split(only_watertight=False), key=lambda b: b.bounds[0][0])
    assert len(bodies) == 4 and all(b.is_watertight for b in bodies) and mesh.bounds[0][2] == pytest.approx(0)

    def hole(b, z):
        s = b.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1]).to_2D()[0]
        return sum(Polygon(i).area for p in s.polygons_full for i in p.interiors)
    mag = np.pi * 3.1 ** 2
    assert hole(bodies[0], 1.0) == pytest.approx(mag, rel=0.03) and hole(bodies[0], 5.0) == 0     # ağız aşağı
    assert hole(bodies[1], 5.0) == pytest.approx(mag, rel=0.03) and hole(bodies[1], 1.0) == 0     # ağız yukarı
    assert hole(bodies[0], 0.3) > mag * 1.01                                                     # kutup noktası da
    pin = np.pi * 1.65 ** 2
    assert hole(bodies[2], 2.0) == pytest.approx(pin, rel=0.03) and hole(bodies[3], 4.0) == pytest.approx(pin, rel=0.03)
    assert bodies[0].volume - 0.8 * 0.6 * 6 == pytest.approx(bodies[1].volume, abs=0.1)   # fark yalnız 1 çentik
