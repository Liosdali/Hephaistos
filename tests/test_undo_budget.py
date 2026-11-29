"""Geri-al yığını bellek bütçesi (18.2)."""
import trimesh

from hephaistos.core.commands import SetMeshes, UndoStack, command_bytes
from hephaistos.core.scene import SceneObject


def test_budget_drops_oldest_steps_but_keeps_last():
    o = SceneObject("k", trimesh.creation.icosphere(subdivisions=5))
    big = command_bytes(SetMeshes([o], [trimesh.creation.icosphere(subdivisions=5)]))
    assert big > 100_000
    h = UndoStack(max_bytes=int(big * 7))           # adım başına ~2 mesh (eski + yeni) → ~3 adım sığar
    for _ in range(10):
        h.push(SetMeshes([o], [trimesh.creation.icosphere(subdivisions=5)], "m"))
    assert 2 <= len(h.history()) <= 4 and h.held_bytes <= big * 7
    h.undo()
    assert len(h._sizes) == len(h._done)
    h.redo()
    assert len(h._sizes) == len(h._done) and h.can_undo
    tiny = UndoStack(max_bytes=1)
    tiny.push(SetMeshes([o], [trimesh.creation.box()], "a"))
    tiny.push(SetMeshes([o], [trimesh.creation.box()], "b"))
    assert tiny.history() == ["b"]                                   # en az son adım kalır
