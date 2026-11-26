import numpy as np
import pytest
import trimesh

from hephaistos.core import transform as T
from hephaistos.core.commands import AddObjects, RemoveObjects, SetMatrices, UndoStack
from hephaistos.core.scene import Scene, SceneObject


def obj(size=(10, 20, 30)):
    return SceneObject("k", trimesh.creation.box(size))


def apply(o, m):
    o.matrix = m
    return o


def test_move_to_and_position():
    o = obj()
    apply(o, T.move_to(o, (50, 60, 5)))
    assert T.position(o) == pytest.approx((50, 60, 5))


def test_rotate_keeps_center():
    o = obj()
    c0 = T.pivot(o)
    apply(o, T.rotate(o, "z", 90))
    assert T.pivot(o) == pytest.approx(c0)
    assert T.size(o) == pytest.approx((20, 10, 30))


def test_scale_keeps_plate_contact():
    o = obj()
    apply(o, T.drop_to_plate(o))
    apply(o, T.scale(o, 2))
    assert T.size(o) == pytest.approx((20, 40, 60))
    assert o.world_bounds()[0][2] == pytest.approx(0)
    apply(o, T.scale(o, (1, 0.5, 1)))
    assert T.size(o) == pytest.approx((20, 20, 60))
    with pytest.raises(ValueError):
        T.scale(o, 0)


def test_scale_to_size():
    o = obj()
    apply(o, T.scale_to_size(o, (None, None, 60)))
    assert T.size(o) == pytest.approx((20, 40, 60))
    apply(o, T.scale_to_size(o, (5, None, None), uniform=False))
    assert T.size(o) == pytest.approx((5, 40, 60))


def test_mirror_flips_and_keeps_volume():
    o = SceneObject("w", trimesh.creation.cone(5, 10))
    o.mesh.apply_translation((3, 0, 0))
    b0 = o.world_bounds()
    apply(o, T.mirror(o, "x"))
    assert o.world_bounds() == pytest.approx(b0)
    assert abs(o.world_mesh().volume) == pytest.approx(o.mesh.volume)


def test_drop_and_center():
    o = obj()
    apply(o, T.translate(o, (0, 0, 40)))
    apply(o, T.drop_to_plate(o))
    assert o.world_bounds()[0][2] == pytest.approx(0)
    apply(o, T.center_on_plate(o, (218.88, 122.88, 260)))
    assert T.position(o)[:2] == pytest.approx((109.44, 61.44))


def test_lay_flat_largest():
    o = obj((10, 20, 30))
    apply(o, T.rotate(o, "x", 17))
    apply(o, T.lay_flat_largest(o))
    assert T.size(o)[2] == pytest.approx(10)
    assert o.world_bounds()[0][2] == pytest.approx(0)


def test_lay_flat_face():
    o = obj()
    top = int(np.argmax(o.mesh.face_normals[:, 2]))
    apply(o, T.lay_flat_face(o, top))
    assert T.size(o)[2] == pytest.approx(30)
    assert o.world_bounds()[0][2] == pytest.approx(0)


def test_undo_redo_matrices():
    o = obj()
    st = UndoStack()
    m0 = o.matrix.copy()
    st.push(SetMatrices([o], [T.translate(o, (5, 0, 0))], "taşı"))
    st.push(SetMatrices([o], [T.rotate(o, "z", 45)], "döndür"))
    assert st.history() == ["taşı", "döndür"]
    assert st.undo() and st.undo()
    assert np.allclose(o.matrix, m0)
    assert not st.undo()
    assert st.redo()
    assert T.position(o)[0] == pytest.approx(5)
    st.push(SetMatrices([o], [T.translate(o, (1, 0, 0))]))
    assert not st.can_redo


def test_add_remove_commands():
    s = Scene()
    o = obj()
    st = UndoStack()
    st.push(AddObjects(s, [o]))
    assert o in s.objects
    st.push(RemoveObjects(s, [o]))
    assert o not in s.objects
    st.undo()
    assert o in s.objects
    st.undo()
    assert o not in s.objects


def test_on_change_callback():
    calls = []
    st = UndoStack(on_change=lambda: calls.append(1))
    o = obj()
    st.push(SetMatrices([o], [np.eye(4)]))
    st.undo()
    st.redo()
    assert len(calls) == 3
