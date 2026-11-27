import numpy as np
import pytest
import trimesh

from hephaistos.core.slicing.slicer import rasterize, rasterize_supersampled, slice_mesh

PX = (0.019, 0.024)
RES = (11520, 5120)


def placed(mesh, at=(50, 40, 0)):
    m = mesh.copy()
    m.apply_translation(np.asarray(at) - np.r_[m.bounds[0][:2], m.bounds[0][2]])
    return m


def layer_bitmap(mesh, i, lh=0.05):
    sr = slice_mesh(mesh, lh)
    return sr, rasterize(sr.layer_segments(i), RES, PX)


def test_box_layer_count_and_area():
    box = placed(trimesh.creation.box((10, 12, 5)))
    sr, bm = layer_bitmap(box, 50)
    assert sr.n_layers == 100
    on = int((bm > 0).sum())
    expected = (10 / PX[0]) * (12 / PX[1])
    assert on == pytest.approx(expected, rel=0.01)
    rows, cols = np.nonzero(bm)
    assert cols.min() == pytest.approx(50 / PX[0], abs=1.5)
    assert rows.min() == pytest.approx(40 / PX[1], abs=1.5)  # aynasız: satır = y / 0.024


def test_tube_has_hole():
    tube = placed(trimesh.creation.annulus(r_min=3, r_max=6, height=4, sections=128))
    _, bm = layer_bitmap(tube, 40)
    on = (bm > 0).sum() * PX[0] * PX[1]
    assert on == pytest.approx(np.pi * (36 - 9), rel=0.02)
    cy, cx = int((40 + 6) / PX[1]), int((50 + 6) / PX[0])
    assert bm[cy, cx] == 0  # ortası boş


def test_overlapping_bodies_union():
    a = placed(trimesh.creation.box((10, 10, 5)), (50, 40, 0))
    b = placed(trimesh.creation.box((10, 10, 5)), (55, 40, 0))
    both = trimesh.util.concatenate([a, b])  # boolean yok, sadece üst üste
    _, bm = layer_bitmap(both, 20)
    on = (bm > 0).sum() * PX[0] * PX[1]
    assert on == pytest.approx(15 * 10, rel=0.01)  # XOR değil birleşim


def test_sphere_area_profile():
    s = placed(trimesh.creation.icosphere(subdivisions=5, radius=8))
    sr = slice_mesh(s, 0.05)
    mid = sr.n_layers // 2
    bm = rasterize(sr.layer_segments(mid), RES, PX)
    area = (bm > 0).sum() * PX[0] * PX[1]
    z = sr.z[mid] - 8
    assert area == pytest.approx(np.pi * (64 - z * z), rel=0.02)


def test_empty_and_out_of_bounds():
    assert not rasterize(np.zeros((0, 4)), RES, PX).any()
    big = placed(trimesh.creation.box((300, 10, 2)), (-20, 5, 0))  # plaka dışına taşan
    _, bm = layer_bitmap(big, 10)
    assert bm[:, 0].any() and bm[:, -1].any()


def test_supersampled_grey_edges():
    box = placed(trimesh.creation.box((1.0101, 1.0101, 1)), (10.0047, 10.0031, 0))
    sr = slice_mesh(box, 0.05)
    bm = rasterize_supersampled(sr.layer_segments(5), RES, PX, level=4)
    vals = np.unique(bm)
    assert 255 in vals and len(vals) > 2  # kenarlarda ara gri tonlar


def test_parallel_slicing_identical_to_single_thread():
    import numpy as np
    import trimesh
    from hephaistos.core.slicing.slicer import slice_mesh
    m = trimesh.creation.icosphere(subdivisions=6, radius=12)   # 80k üçgen → birden çok parça
    m.apply_translation((30, 30, 12))
    a = slice_mesh(m, 0.05, threads=1)
    b = slice_mesh(m, 0.05, threads=8)
    assert np.array_equal(a.starts, b.starts) and np.array_equal(a.segments, b.segments)
    assert np.all(np.diff(b.layer_index) >= 0)                   # katmana göre sıralı
