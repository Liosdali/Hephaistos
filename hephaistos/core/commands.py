"""Geri alınabilir komutlar ve geri al/yinele yığını."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import trimesh

from .scene import Scene, SceneObject


class Command:
    text = "komut"

    def do(self) -> None: ...

    def undo(self) -> None: ...


@dataclass
class SetMatrices(Command):
    """Bir veya daha fazla nesnenin matrisini değiştirir (taşı/döndür/ölçek/ayna/yatır)."""
    objects: list[SceneObject]
    new: list[np.ndarray]
    text: str = "dönüşüm"
    old: list[np.ndarray] = field(default_factory=list)

    old_supports: list = field(default_factory=list)

    def do(self) -> None:
        """Destekler dünya koordinatında: saf öteleme destekleri birlikte taşır; döndürme/ölçek/ayna
        destekleri geçersiz kıldığı için kaldırır (Tango davranışı). Geri al ikisini de geri getirir."""
        self.old = [o.matrix.copy() for o in self.objects]
        self.old_supports = [(o.supports, o.anchors) for o in self.objects]
        for o, m in zip(self.objects, self.new):
            m = np.array(m, float)
            if o.supports is not None:
                delta = m @ np.linalg.inv(o.matrix)
                if np.allclose(delta[:3, :3], np.eye(3), atol=1e-9):
                    if np.abs(delta[:3, 3]).max() > 0:
                        o.supports = o.supports.copy()
                        o.supports.apply_translation(delta[:3, 3])
                else:
                    o.supports = None
                    o.anchors = None
            o.matrix = m

    def undo(self) -> None:
        for o, m, (sp, an) in zip(self.objects, self.old, self.old_supports):
            o.matrix = m
            o.supports, o.anchors = sp, an


@dataclass
class AddObjects(Command):
    scene: Scene
    objects: list[SceneObject]
    text: str = "ekle"

    def do(self) -> None:
        for o in self.objects:
            if o not in self.scene.objects:
                self.scene.objects.append(o)

    def undo(self) -> None:
        for o in self.objects:
            if o in self.scene.objects:
                self.scene.objects.remove(o)


@dataclass
class RemoveObjects(AddObjects):
    text: str = "sil"

    def do(self) -> None:
        AddObjects.undo(self)

    def undo(self) -> None:
        AddObjects.do(self)


class UndoStack:
    def __init__(self, limit: int = 200, on_change: Callable[[], None] | None = None):
        self._done: list[Command] = []
        self._undone: list[Command] = []
        self.limit = limit
        self.on_change = on_change

    def push(self, cmd: Command) -> None:
        cmd.do()
        self._done.append(cmd)
        self._undone.clear()
        if len(self._done) > self.limit:
            self._done.pop(0)
        self._changed()

    def undo(self) -> bool:
        if not self._done:
            return False
        cmd = self._done.pop()
        cmd.undo()
        self._undone.append(cmd)
        self._changed()
        return True

    def redo(self) -> bool:
        if not self._undone:
            return False
        cmd = self._undone.pop()
        cmd.do()
        self._done.append(cmd)
        self._changed()
        return True

    @property
    def can_undo(self) -> bool:
        return bool(self._done)

    @property
    def can_redo(self) -> bool:
        return bool(self._undone)

    def history(self) -> list[str]:
        return [c.text for c in self._done]

    def entries(self) -> list[str]:
        """Zaman sırasıyla tüm adımlar (yapılanlar + geri alınıp yinelenebilenler)."""
        return [c.text for c in self._done] + [c.text for c in reversed(self._undone)]

    @property
    def position(self) -> int:
        """Uygulanmış adım sayısı (0 = başlangıç)."""
        return len(self._done)

    def goto(self, n: int) -> None:
        """Geçmişte n. adımın sonrasına git (tek görünüm yenilemesiyle)."""
        n = max(0, min(n, len(self._done) + len(self._undone)))
        cb, self.on_change = self.on_change, None
        try:
            while len(self._done) > n:
                self.undo()
            while len(self._done) < n:
                self.redo()
        finally:
            self.on_change = cb
        self._changed()

    def _changed(self) -> None:
        if self.on_change:
            self.on_change()


@dataclass
class SetPlacements(Command):
    """Matris + plaka birlikte (Diz)."""
    objects: list[SceneObject]
    new_matrices: list[np.ndarray]
    new_plates: list[int]
    text: str = "diz"
    old: list[tuple] = field(default_factory=list)

    def do(self) -> None:
        self.old = [(o.matrix.copy(), o.plate) for o in self.objects]
        for o, m, p in zip(self.objects, self.new_matrices, self.new_plates):
            o.matrix = np.array(m, float)
            o.plate = p

    def undo(self) -> None:
        for o, (m, p) in zip(self.objects, self.old):
            o.matrix, o.plate = m, p


@dataclass
class SetMeshes(Command):
    """Nesnelerin mesh'ini değiştirir (onar, azalt, kabuk sil, boşalt…); matris korunur."""
    objects: list[SceneObject]
    new: list[trimesh.Trimesh]
    text: str = "mesh değişikliği"
    old: list[trimesh.Trimesh] = field(default_factory=list)

    def do(self) -> None:
        self.old = [o.mesh for o in self.objects]
        for o, m in zip(self.objects, self.new):
            o.mesh = m

    def undo(self) -> None:
        for o, m in zip(self.objects, self.old):
            o.mesh = m


@dataclass
class SetSupports(Command):
    """Destek ekler/kaldırır: nesnenin matrisi (Z kaldırma) ve dünya koordinatındaki destek mesh'i birlikte."""
    objects: list[SceneObject]
    new_matrices: list[np.ndarray]
    new_supports: list[trimesh.Trimesh | None]
    text: str = "destek"
    new_anchors: list | None = None   # yerel koordinatta Anchors (elle düzenleme için saklanır)
    old: list[tuple] = field(default_factory=list)

    def do(self) -> None:
        self.old = [(o.matrix.copy(), o.supports, o.anchors) for o in self.objects]
        anchors = self.new_anchors or [None] * len(self.objects)
        for o, m, s, a in zip(self.objects, self.new_matrices, self.new_supports, anchors):
            o.matrix = np.array(m, float)
            o.supports, o.anchors = s, a

    def undo(self) -> None:
        for o, (m, s, a) in zip(self.objects, self.old):
            o.matrix, o.supports, o.anchors = m, s, a


@dataclass
class SetAttribute(Command):
    """Nesnelerin basit bir özniteliğini değiştirir (ad, görünürlük…)."""
    objects: list[SceneObject]
    name: str
    values: list
    text: str = "özellik"
    old: list = field(default_factory=list)

    def do(self) -> None:
        self.old = [getattr(o, self.name) for o in self.objects]
        for o, v in zip(self.objects, self.values):
            setattr(o, self.name, v)

    def undo(self) -> None:
        for o, v in zip(self.objects, self.old):
            setattr(o, self.name, v)


@dataclass
class Batch(Command):
    """Birden çok komutu tek geri-al adımı olarak uygular."""
    commands: list
    text: str = "toplu işlem"

    def do(self) -> None:
        for c in self.commands:
            c.do()

    def undo(self) -> None:
        for c in reversed(self.commands):
            c.undo()
