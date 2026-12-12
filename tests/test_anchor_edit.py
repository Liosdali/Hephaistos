import numpy as np
import pytest
import trimesh

from hephaistos.core.supports.base import auto_support
from hephaistos.core.supports.points import (KIND_MANUAL, AnchorSettings, add_anchor, generate_anchors, move_anchor,
                                             remove_in_box, remove_near)


def lifted_box():
    b = trimesh.creation.box((20, 20, 4))
    b.apply_translation((0, 0, 7))
    return b


def test_exclude_sphere_region():
    m = lifted_box()
    full = generate_anchors(m)
    s = AnchorSettings(exclude_spheres=[((5, 5, 5), 4.0)])
    part = generate_anchors(m, s)
    assert len(part) < len(full)
    assert np.all(np.linalg.norm(part.points - [5, 5, 5], axis=1) > 4.0)


def test_exclude_faces_mask():
    m = lifted_box()
    bottom = m.face_normals[:, 2] < -0.9
    a = generate_anchors(m, AnchorSettings(exclude_faces=bottom))
    assert len(a) == 0  # tek overhang alt yüz; tamamı işaretli


def test_add_snaps_to_surface_and_kind():
    m = lifted_box()
    a = generate_anchors(m)
    b = add_anchor(m, a, (3.3, -2.2, 4.0))  # yüzeyin biraz altı
    assert len(b) == len(a) + 1
    assert b.points[-1][2] == pytest.approx(5.0)
    assert b.kinds[-1] == KIND_MANUAL
    assert np.allclose(b.normals[-1], [0, 0, -1])


def test_remove_near_and_box_and_move():
    m = lifted_box()
    a = generate_anchors(m)
    b = remove_near(a, a.points[0], 0.01)
    assert len(b) == len(a) - 1
    c = remove_in_box(a, (-10, -10, 4), (0, 10, 6))
    assert len(c) < len(a) and np.all(c.points[:, 0] > 0)
    d = move_anchor(m, a, 0, (8, 8, 3))
    assert d.points[0] == pytest.approx([8, 8, 5])


def test_auto_support_with_user_anchors():
    m = trimesh.creation.box((20, 20, 4))
    m.apply_translation((0, 0, 2))
    # kaldırılmış (z_lift=5) koordinatta 3 elle ankraj
    from hephaistos.core.supports.points import Anchors
    a = Anchors(np.array([[0, 0, 5.0], [5, 5, 5.0], [-5, 5, 5.0]]), np.array([[0, 0, -1.0]] * 3), np.full(3, KIND_MANUAL))
    model, res = auto_support(m, anchors=a)
    assert len(res.structure.bars) == 3


def test_array_points_line_arc_circle():
    from hephaistos.core.supports.points import array_points
    ln = array_points("line", [[0, 0, 5], [10, 0, 5]], 2.0)
    assert len(ln) == 6 and np.allclose(ln[[0, -1]], [[0, 0, 5], [10, 0, 5]])
    arc = array_points("arc", [[10, 0, 5], [0, 10, 5], [-10, 0, 5]], 2.0)   # yarım çember, r = 10
    assert np.allclose(np.linalg.norm(arc[:, :2], axis=1), 10) and np.allclose(arc[:, 2], 5)
    assert np.allclose(arc[[0, -1]], [[10, 0, 5], [-10, 0, 5]]) and (arc[:, 1] >= -1e-9).all()  # b'den geçen yarı
    assert abs(np.linalg.norm(arc[1] - arc[0]) - 2.0) < 0.1
    back = array_points("arc", [[10, 0, 5], [0, -10, 5], [-10, 0, 5]], 2.0)  # diğer yarı
    assert (back[:, 1] <= 1e-9).all()
    circ = array_points("circle", [[3, 0, 1], [0, 3, 1], [-3, 0, 1]], 1.0)
    assert len(circ) == round(2 * np.pi * 3) and np.allclose(np.linalg.norm(circ[:, :2], axis=1), 3)
    col = array_points("circle", [[0, 0, 0], [1, 0, 0], [2, 0, 0]], 1.0)    # aynı doğru → doğru
    assert len(col) == 3
    with pytest.raises(ValueError):
        array_points("line", [[0, 0, 0]], 1.0)
