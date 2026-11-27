import pytest
import trimesh

from hephaistos.core.modeling import boolean, label, shrink_wrap, text_polygons


def boxes():
    a = trimesh.creation.box((10, 10, 10))
    b = trimesh.creation.box((10, 10, 10))
    b.apply_translation((5, 0, 0))
    return a, b


@pytest.mark.parametrize("op,vol", [("union", 1500), ("intersect", 500), ("difference", 500)])
def test_boolean_ops(op, vol):
    a, b = boxes()
    r = boolean(a, b, op)
    assert r.volume == pytest.approx(vol, rel=1e-4) and r.is_watertight


def test_boolean_repairs_broken_input():
    a, b = boxes()
    broken = trimesh.Trimesh(a.vertices, a.faces[2:], process=False)
    assert boolean(broken, b, "union").volume == pytest.approx(1500, rel=1e-3)


def test_boolean_bad_op():
    a, b = boxes()
    with pytest.raises(ValueError):
        boolean(a, b, "xor")


def test_shrink_wrap_removes_inner_shell():
    outer = trimesh.creation.icosphere(subdivisions=3, radius=10)
    inner = trimesh.creation.icosphere(subdivisions=3, radius=6)
    inner.invert()
    w = shrink_wrap(trimesh.util.concatenate([outer, inner]), voxel=0.3)
    assert w.body_count == 1
    assert w.volume == pytest.approx(outer.volume, rel=0.05)


def test_text_polygons_size():
    minx, miny, maxx, maxy = text_polygons("HEP", 5.0).bounds
    assert maxy - miny == pytest.approx(5.0, rel=0.08)
    assert maxx - minx > 8


def test_label_emboss_and_engrave():
    box = trimesh.creation.box((40, 20, 10))
    emb = label(box, "ABC", (0, 0, 5), (0, 0, 1), height=5, depth=0.8, emboss=True, up=(0, 1, 0))
    eng = label(box, "ABC", (0, 0, 5), (0, 0, 1), height=5, depth=0.8, emboss=False, up=(0, 1, 0))
    assert emb.volume > box.volume + 5
    assert eng.volume < box.volume - 5
    assert emb.bounds[1][2] == pytest.approx(5.8, abs=0.05)


def test_calibration_part_features_resolve_on_lcd(tmp_path):
    import numpy as np
    from hephaistos.core import profiles
    from hephaistos.core.calibration import HOLES, PINS, calibration_part
    from hephaistos.core.slicing.slicer import rasterize, slice_mesh
    from hephaistos.cli import main
    m, f = calibration_part()
    assert m.is_watertight and m.bounds[0][2] == 0
    assert len(f["pins"]) == len(PINS) and len(f["holes"]) == len(HOLES)
    p = profiles.printer()
    m.apply_translation((80, 40, 0))
    sr = slice_mesh(m, 0.05)
    base = rasterize(sr.layer_segments(10), p.resolution, p.pixel_mm)   # z≈0.5: taban, delikler açık
    for d, (x, y) in f["holes"]:
        c, r = int((x + 80) / 0.019), int((y + 40) / 0.024)
        assert base[r, c] == 0, d                                       # delik merkezi boş
    top = rasterize(sr.layer_segments(60), p.resolution, p.pixel_mm)    # z≈3: pimler
    for d, (x, y) in f["pins"]:
        c, r = int((x + 80) / 0.019), int((y + 40) / 0.024)
        assert top[r, c] > 0, d                                         # en ince pim de LCD'de görünür
    assert main(["calibration", "-o", str(tmp_path / "k.stl")]) == 0 and (tmp_path / "k.stl").stat().st_size > 0
