"""Nesne dönüşümleri. Tümü saf fonksiyon: yeni 4×4 matris döner, mesh'e dokunmaz.

Konvansiyon (Tango ile aynı): "konum" = sınır kutusunun XY merkezi ve alt Z'si.
"""
from __future__ import annotations

import numpy as np
import trimesh
from trimesh import transformations as tf

from .scene import SceneObject

AXES = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}


def _bounds(obj: SceneObject, matrix: np.ndarray | None = None) -> np.ndarray:
    m = obj.matrix if matrix is None else matrix
    v = trimesh.transform_points(obj.mesh.vertices, m)
    return np.array([v.min(axis=0), v.max(axis=0)])


def position(obj: SceneObject) -> np.ndarray:
    lo, hi = _bounds(obj)
    return np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])


def size(obj: SceneObject) -> np.ndarray:
    lo, hi = _bounds(obj)
    return hi - lo


def pivot(obj: SceneObject) -> np.ndarray:
    lo, hi = _bounds(obj)
    return (lo + hi) / 2


def translate(obj: SceneObject, delta) -> np.ndarray:
    return tf.translation_matrix(np.asarray(delta, float)) @ obj.matrix


def move_to(obj: SceneObject, pos) -> np.ndarray:
    return translate(obj, np.asarray(pos, float) - position(obj))


def rotate(obj: SceneObject, axis, degrees: float, about=None) -> np.ndarray:
    ax = AXES[axis] if isinstance(axis, str) else axis
    c = pivot(obj) if about is None else np.asarray(about, float)
    return tf.rotation_matrix(np.radians(degrees), ax, c) @ obj.matrix


def scale(obj: SceneObject, factors, about=None) -> np.ndarray:
    """factors: tek sayı (uniform) veya (sx, sy, sz). Pivot: XY merkez, alt Z (model plakada kalır)."""
    f = np.broadcast_to(np.asarray(factors, float), (3,))
    if np.any(f <= 0):
        raise ValueError("Ölçek çarpanı pozitif olmalı")
    c = position(obj) if about is None else np.asarray(about, float)
    s = np.diag([*f, 1.0])
    return tf.translation_matrix(c) @ s @ tf.translation_matrix(-c) @ obj.matrix


def scale_to_size(obj: SceneObject, target, uniform: bool = True) -> np.ndarray:
    """Hedef boyuta (mm) ölçekle; uniform=True ise verilen ilk eksene göre orantılı."""
    cur = size(obj)
    tgt = np.array([np.nan if t is None else t for t in target], float)
    ratios = tgt / cur
    if uniform:
        return scale(obj, ratios[~np.isnan(ratios)][0])
    ratios[np.isnan(ratios)] = 1.0
    return scale(obj, ratios)


def mirror(obj: SceneObject, axis: str) -> np.ndarray:
    return tf.reflection_matrix(pivot(obj), np.asarray(AXES[axis], float)) @ obj.matrix


def drop_to_plate(obj: SceneObject, z: float = 0.0) -> np.ndarray:
    lo, _ = _bounds(obj)
    return translate(obj, (0, 0, z - lo[2]))


def rest_on_plate(obj: SceneObject) -> np.ndarray:
    """Nesneyi destekleriyle birlikte plakaya oturtur (en alçak nokta z = 0)."""
    z = _bounds(obj)[0][2]
    if obj.supports is not None and len(obj.supports.vertices):
        z = min(z, obj.supports.bounds[0][2])
    return translate(obj, (0, 0, -z))


def center_on_plate(obj: SceneObject, volume) -> np.ndarray:
    p = position(obj)
    return translate(obj, (volume[0] / 2 - p[0], volume[1] / 2 - p[1], 0))


def lay_flat(obj: SceneObject, normal_world) -> np.ndarray:
    """Dünya koordinatındaki `normal_world` yönünü -Z'ye çevirir ve plakaya indirir."""
    n = np.asarray(normal_world, float)
    n = n / np.linalg.norm(n)
    target = np.array([0.0, 0.0, -1.0])
    if np.allclose(n, target):
        r = np.eye(4)
    elif np.allclose(n, -target):
        r = tf.rotation_matrix(np.pi, (1, 0, 0), pivot(obj))
    else:
        axis = np.cross(n, target)
        ang = np.arccos(np.clip(np.dot(n, target), -1, 1))
        r = tf.rotation_matrix(ang, axis, pivot(obj))
    tmp = SceneObject(obj.name, obj.mesh, r @ obj.matrix)
    return drop_to_plate(tmp)


def lay_flat_face(obj: SceneObject, face_index: int) -> np.ndarray:
    """Seçilen üçgenin yüzeyine yatırır (yüz seçerek plakaya oturtma)."""
    n_world = np.linalg.inv(obj.matrix[:3, :3]).T @ obj.mesh.face_normals[face_index]    # normal: ters devrik
    return lay_flat(obj, n_world)


def lay_flat_largest(obj: SceneObject) -> np.ndarray:
    """En büyük düz yüzey grubunu (facet) plakaya yatırır."""
    m = obj.world_mesh()          # alan ve normal ölçeklenmiş halden
    if len(m.facets):
        n = m.facets_normal[int(np.argmax(m.facets_area))]
    else:
        n = m.face_normals[int(np.argmax(m.area_faces))]
    return lay_flat(obj, n)
