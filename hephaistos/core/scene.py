"""Sahne modeli: plakalar, nesneler, dönüşüm matrisleri.

Mesh'ler orijinal halleriyle saklanır; konum/dönüş/ölçek 4×4 matristedir ve yalnızca
`world_mesh()` çağrılınca "pişirilir" (kayıpsız geri alma için).
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field

import numpy as np
import trimesh

from . import profiles

_ids = itertools.count(1)


@dataclass
class SceneObject:
    name: str
    mesh: trimesh.Trimesh
    matrix: np.ndarray = field(default_factory=lambda: np.eye(4))
    plate: int = 0
    visible: bool = True
    supports: trimesh.Trimesh | None = None  # dünya koordinatında (matristen bağımsız)
    anchors: object = None  # destek temas noktaları (Anchors), nesnenin YEREL koordinatında
    locked: bool = False    # kilitli: taşı/döndür/ölçekle/yönlendir/diz/plakaya dokunmaz (PreForm "lock")
    no_support: np.ndarray | None = None  # desteksiz bölgeler, YEREL (k, 4): merkez + yarıçap (supports/regions.py)
    id: int = field(default_factory=lambda: next(_ids))

    def world_mesh(self) -> trimesh.Trimesh:
        m = self.mesh.copy()
        m.apply_transform(self.matrix)
        return m

    def world_volume(self) -> float:
        """Dünya hacmi (işaretli), world_mesh().volume ile aynı — mesh kopyalamadan, kütle özellikleri ve
        su geçirmezlik testi olmadan (bilgi paneli her geçmiş değişikliğinde çağırır).

        trimesh'in formülü (F = (x, 0, 0) alanının ıraksaması: Σ (e1×e2)ₓ·(x0+x1+x2)/6) dönüştürülmüş
        köşelere uygulanır; kapalı ve açık mesh'te trimesh ile aynı sonucu verir. Aynalamada (det < 0)
        trimesh yüz sarımını çevirdiği için işaret düzeltilir."""
        m = self.mesh
        if len(m.faces) == 0:
            return 0.0
        tri = trimesh.transform_points(m.vertices, self.matrix)[m.faces]
        cr_x = ((tri[:, 1, 1] - tri[:, 0, 1]) * (tri[:, 2, 2] - tri[:, 0, 2])
                - (tri[:, 1, 2] - tri[:, 0, 2]) * (tri[:, 2, 1] - tri[:, 0, 1]))
        sign = -1.0 if np.linalg.det(self.matrix[:3, :3]) < 0 else 1.0
        return sign * float((cr_x * tri[:, :, 0].sum(axis=1)).sum()) / 6.0

    def world_bounds(self) -> np.ndarray:
        # Hızlı: yalnızca noktaları dönüştür
        v = trimesh.transform_points(self.mesh.vertices, self.matrix)
        return np.array([v.min(axis=0), v.max(axis=0)])


@dataclass
class Scene:
    printer: profiles.Printer = field(default_factory=profiles.printer)
    objects: list[SceneObject] = field(default_factory=list)
    plate_count: int = 1

    @property
    def volume(self) -> np.ndarray:
        return np.array(self.printer.build_volume, dtype=float)

    def add(self, name: str, mesh: trimesh.Trimesh, plate: int = 0, center: bool = True) -> SceneObject:
        obj = SceneObject(name, mesh, plate=plate)
        if center:
            b = obj.world_bounds()
            size = self.volume
            shift = np.array([size[0] / 2 - (b[0][0] + b[1][0]) / 2,
                              size[1] / 2 - (b[0][1] + b[1][1]) / 2,
                              -b[0][2]])
            obj.matrix = trimesh.transformations.translation_matrix(shift) @ obj.matrix
        self.objects.append(obj)
        return obj

    def remove(self, obj: SceneObject) -> None:
        self.objects.remove(obj)

    def on_plate(self, plate: int) -> list[SceneObject]:
        return [o for o in self.objects if o.plate == plate]

    def fits(self, obj: SceneObject, tol: float = 1e-6) -> bool:
        """Nesne destekleriyle birlikte baskı hacminde mi?"""
        lo, hi = obj.world_bounds()
        if obj.supports is not None and len(obj.supports.vertices):
            lo, hi = np.minimum(lo, obj.supports.bounds[0]), np.maximum(hi, obj.supports.bounds[1])
        return bool(np.all(lo >= -tol) and np.all(hi <= self.volume + tol))

    def plate_parts(self, plate: int = 0) -> tuple:
        """Önizleme için (modeller, destekler|None) ayrı ayrı."""
        objs = [o for o in self.on_plate(plate) if o.visible]
        if not objs:
            return None
        sups = [o.supports for o in objs if o.supports is not None]
        return (trimesh.util.concatenate([o.world_mesh() for o in objs]),
                trimesh.util.concatenate(sups) if sups else None)

    def plate_mesh(self, plate: int = 0, supports: bool = True, hidden: bool = False) -> trimesh.Trimesh | None:
        parts = []
        for o in self.on_plate(plate):
            if not (o.visible or hidden):
                continue
            parts.append(o.world_mesh())
            if supports and o.supports is not None:
                parts.append(o.supports)
        return trimesh.util.concatenate(parts) if parts else None
