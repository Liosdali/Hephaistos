import time

import numpy as np
import trimesh

from hephaistos.core.orient import OrientSettings, candidates, evaluate, fibonacci_sphere, rotation_down


def test_fibonacci_unit_and_spread():
    d = fibonacci_sphere(100)
    assert np.allclose(np.linalg.norm(d, axis=1), 1)
    assert abs(d.mean(axis=0)).max() < 0.05


def test_rotation_down():
    r = rotation_down([1, 0, 0])
    assert np.allclose(r[:3, :3] @ [1, 0, 0], [0, 0, -1])


def test_flat_plate_is_not_printed_flat():
    plate = trimesh.creation.box((30, 30, 1.5))
    best = candidates(plate, OrientSettings(n_directions=60))[0]
    flat = evaluate(plate, np.eye(4), OrientSettings())
    assert best.metrics["peel"] < 0.5 * flat["peel"]  # dik/eğik yerleştirme, küçük kesit
    tilt = np.degrees(np.arccos(abs(best.down[2])))
    assert tilt > 30


def test_mushroom_prefers_cap_down():
    stem = trimesh.creation.cylinder(radius=1.5, height=15, sections=32)
    stem.apply_translation((0, 0, 7.5))
    cap = trimesh.creation.cylinder(radius=8, height=3, sections=48)
    cap.apply_translation((0, 0, 16.5))
    m = trimesh.util.concatenate([stem, cap])
    s = OrientSettings(n_directions=60, weights={"overhang": 1.0, "support": 2.0, "peel": 0.5, "height": 0.2})
    best = candidates(m, s)[0]
    assert best.down[2] > 0.5  # şapka aşağıda (yerel +Z plakaya bakar)


def test_top3_distinct_and_described():
    m = trimesh.creation.box((10, 20, 30))
    top = candidates(m, OrientSettings(n_directions=40), top=3)
    assert len(top) == 3
    assert top[0].score <= top[1].score <= top[2].score
    assert "puan" in top[0].describe()


def test_speed_on_dense_mesh():
    m = trimesh.creation.icosphere(subdivisions=6, radius=15)  # 80k üçgen
    t = time.time()
    candidates(m)
    assert time.time() - t < 15


def test_protected_face_never_faces_down():
    # ince levha: korumasız en iyi yön eğik; "üst" yüz korunursa o yüz aşağı bakmamalı
    plate = trimesh.creation.box((30, 30, 1.5))
    top_faces = plate.face_normals[:, 2] > 0.9
    best = candidates(plate, OrientSettings(n_directions=60), protect_faces=top_faces)[0]
    assert best.metrics["protected"] == 0.0
    n_top = best.rotation[:3, :3] @ [0, 0, 1.0]
    assert n_top[2] > -np.cos(np.radians(45))  # korunan yüz destek isteyecek kadar aşağı bakmıyor
