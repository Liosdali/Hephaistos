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


def _held(cmd):
    """Komutun tuttuğu mesh ve dizileri (her biri bir kez) üretir; sahnedeki canlı nesneler sayılmaz."""
    seen: set[int] = set()

    def walk(x, depth=0):
        if x is None or depth > 3 or id(x) in seen:
            return
        if isinstance(x, (trimesh.Trimesh, np.ndarray)):
            seen.add(id(x))
            yield x
        elif isinstance(x, (list, tuple)):
            for y in x:
                yield from walk(y, depth + 1)
        elif isinstance(x, dict):
            for y in x.values():
                yield from walk(y, depth + 1)
        elif isinstance(x, Command):
            for k, v in vars(x).items():
                if k not in ("scene", "objects"):
                    yield from walk(v, depth + 1)

    yield from walk(cmd)


def _cache_bytes(m: trimesh.Trimesh) -> int:
    """trimesh önbelleği (normaller, komşuluk, kenarlar, üçgenler…): büyük modelde ham veriden büyük olur."""
    total = 0
    for v in getattr(getattr(m, "_cache", None), "cache", {}).values():
        if isinstance(v, np.ndarray):
            total += v.nbytes
        elif isinstance(v, (tuple, list)):
            total += sum(a.nbytes for a in v if isinstance(a, np.ndarray))
    return total


def command_bytes(cmd) -> int:
    """Komutun tuttuğu mesh/dizi belleği: ham veri + trimesh önbellekleri (aynı nesne bir kez sayılır).
    Geri-al bütçesi için; Aşama 1 ölçümünde yalnız köşe/yüz sayılınca gerçek kullanımın çok altında kalıyordu."""
    total = 0
    for x in _held(cmd):
        if isinstance(x, trimesh.Trimesh):
            total += x.vertices.nbytes + x.faces.nbytes + _cache_bytes(x)
        else:
            total += x.nbytes
    return total


def release_caches(cmd) -> None:
    """Komutun tuttuğu mesh'lerin trimesh önbelleğini boşalt (gerekirse yeniden hesaplanır)."""
    for x in _held(cmd):
        if isinstance(x, trimesh.Trimesh):
            x._cache.clear()


class UndoStack:
    KEEP_CACHES = 2      # son bu kadar adımın mesh önbelleği korunur (hızlı geri al); eskilerinki boşaltılır

    def __init__(self, limit: int = 200, on_change: Callable[[], None] | None = None,
                 max_bytes: int = 1_500_000_000):
        self._done: list[Command] = []
        self._undone: list[Command] = []
        self._sizes: list[int] = []
        self._undone_sizes: list[int] = []
        self.limit = limit
        self.max_bytes = max_bytes
        self.on_change = on_change

    @property
    def held_bytes(self) -> int:
        """Geri al + yinele yığınlarının tuttuğu bellek (geri alınan adım da yinelenebilsin diye bellekte)."""
        return sum(self._sizes) + sum(self._undone_sizes)

    def push(self, cmd: Command) -> None:
        cmd.do()
        self._done.append(cmd)
        self._sizes.append(command_bytes(cmd))
        self._undone.clear()
        self._undone_sizes.clear()
        # eski adımların trimesh önbellekleri (normaller, komşuluk…) boşaltılır: geri alınırsa yeniden hesaplanır
        k = len(self._done) - 1 - self.KEEP_CACHES
        if k >= 0 and self._sizes[k] > 0:
            release_caches(self._done[k])
            self._sizes[k] = command_bytes(self._done[k])
        # adım sayısı ya da bellek bütçesi aşılırsa en eski adımlar unutulur (en az son adım kalır)
        while len(self._done) > 1 and (len(self._done) > self.limit or self.held_bytes > self.max_bytes):
            self._done.pop(0)
            self._sizes.pop(0)
        self._changed()

    def undo(self) -> bool:
        if not self._done:
            return False
        cmd = self._done.pop()
        self._undone_sizes.append(self._sizes.pop())
        cmd.undo()
        self._undone.append(cmd)
        self._changed()
        return True

    def redo(self) -> bool:
        if not self._undone:
            return False
        cmd = self._undone.pop()
        self._undone_sizes.pop()
        cmd.do()
        self._done.append(cmd)
        self._sizes.append(command_bytes(cmd))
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
        """Destekler SetMatrices'teki gibi: saf ötelemede nesneyle taşınır, döndürmede kaldırılır."""
        self.old = [(o.matrix.copy(), o.plate, o.supports, o.anchors) for o in self.objects]
        for o, m, p in zip(self.objects, self.new_matrices, self.new_plates):
            m = np.array(m, float)
            if o.supports is not None:
                delta = m @ np.linalg.inv(o.matrix)
                if np.allclose(delta[:3, :3], np.eye(3), atol=1e-9):
                    if np.abs(delta[:3, 3]).max() > 0:
                        o.supports = o.supports.copy()
                        o.supports.apply_translation(delta[:3, 3])
                else:
                    o.supports = o.anchors = None
            o.matrix = m
            o.plate = p

    def undo(self) -> None:
        for o, (m, p, s, a) in zip(self.objects, self.old):
            o.matrix, o.plate, o.supports, o.anchors = m, p, s, a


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


STATE_FIELDS = ("mesh", "matrix", "plate", "supports", "anchors")


@dataclass
class SetObjectStates(Command):
    """Nesnelerin tüm durumunu (mesh, matris, plaka, destek, temas noktaları) tek adımda değiştirir
    (Tek tık hazırla). `states`: her nesne için STATE_FIELDS anahtarlı sözlük."""
    objects: list[SceneObject]
    states: list[dict]
    text: str = "tek tık hazırla"
    old: list[dict] = field(default_factory=list)

    def do(self) -> None:
        self.old = [{k: getattr(o, k) for k in STATE_FIELDS} for o in self.objects]
        for o, st in zip(self.objects, self.states):
            for k in STATE_FIELDS:
                setattr(o, k, st[k])

    def undo(self) -> None:
        for o, st in zip(self.objects, self.old):
            for k in STATE_FIELDS:
                setattr(o, k, st[k])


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
