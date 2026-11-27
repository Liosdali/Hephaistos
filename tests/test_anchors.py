import numpy as np
import pytest
import trimesh
from scipy.spatial import cKDTree

from hephaistos.core.supports.points import (KIND_ISLAND, KIND_MINIMUM, KIND_OVERHANG, AnchorSettings,
                                             generate_anchors)


def lifted(m, z=5.0):
    m = m.copy()
    m.apply_translation((0, 0, z - m.bounds[0][2]))
    return m


def test_box_on_plate_needs_nothing():
    box = trimesh.creation.box((10, 10, 10))
    box.apply_translation((0, 0, 5))
    assert len(generate_anchors(box)) == 0


def test_lifted_box_bottom_grid():
    box = lifted(trimesh.creation.box((14, 14, 4)))
    a = generate_anchors(box)
    assert np.allclose(a.points[:, 2], 5.0)
    assert 30 <= len(a) <= 120
    d, _ = cKDTree(a.points).query(a.points, k=2)
    assert d[:, 1].min() >= 1.0 - 1e-9
    g = np.stack(np.meshgrid(np.linspace(-6.5, 6.5, 14), np.linspace(-6.5, 6.5, 14)), -1).reshape(-1, 2)
    dist, _ = cKDTree(a.points[:, :2]).query(g)
    assert dist.max() < 2.0 * 1.15  # alt yüzün her yeri ankraj mesafesi içinde


def test_sphere_lowest_point_is_minimum():
    s = lifted(trimesh.creation.icosphere(subdivisions=4, radius=8))
    a = generate_anchors(s)
    assert a.count(KIND_MINIMUM) >= 1
    assert a.points[a.kinds == KIND_MINIMUM][:, 2].min() == pytest.approx(5.0, abs=0.05)


def test_floating_island_gets_anchor():
    base = trimesh.creation.box((10, 10, 2))
    base.apply_translation((0, 0, 1))
    fl = trimesh.creation.box((4, 4, 2))
    fl.apply_translation((20, 0, 6))
    a = generate_anchors(trimesh.util.concatenate([base, fl]))
    under = a.points[(a.points[:, 0] > 17) & (np.abs(a.points[:, 2] - 5.0) < 0.06)]
    assert len(under) >= 1
    assert a.count(KIND_ISLAND) + a.count(KIND_OVERHANG) >= 1


def test_steep_point_down_cone():
    cone = trimesh.creation.cone(radius=3, height=20, sections=64)
    cone.apply_transform(trimesh.transformations.rotation_matrix(np.pi, (1, 0, 0)))
    cone = lifted(cone, 5)
    a = generate_anchors(cone)
    assert a.count(KIND_MINIMUM) == 1  # sivri uç
    assert a.count(KIND_OVERHANG) == 0  # dik yan yüzler destek istemez


def test_spacing_setting_changes_density():
    box = lifted(trimesh.creation.box((20, 20, 2)))
    dense = generate_anchors(box, AnchorSettings(spacing=2.0))
    sparse = generate_anchors(box, AnchorSettings(spacing=5.0))
    assert len(dense) > 2 * len(sparse)


def test_project_up_no_hits_does_not_crash():
    import numpy as np
    import trimesh
    from hephaistos.core.supports.points import _project_up
    box = trimesh.creation.box((2, 2, 2))
    P, N = _project_up(box, np.array([[50.0, 50.0, 0.0]]))   # modelin dışında: çarpma yok
    assert np.isnan(P).all() and np.isnan(N).all()
