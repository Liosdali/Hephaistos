import numpy as np
import pytest
import trimesh

from hephaistos.core.analysis import check
from hephaistos.core.repair import repair


def soup(mesh):
    """STL gibi: her üçgen kendi köşelerine sahip (birleştirilmemiş)."""
    return trimesh.Trimesh(mesh.triangles.reshape(-1, 3), np.arange(len(mesh.faces) * 3).reshape(-1, 3), process=False)


def raw(v, f):
    return trimesh.Trimesh(v, f, process=False)


def test_clean_mesh_is_ok():
    h = check(trimesh.creation.icosphere())
    assert h.ok and h.problems() == []


def test_hole_detected_and_filled():
    box = trimesh.creation.box((10, 10, 10))
    broken = raw(box.vertices, box.faces[2:])
    h = check(broken)
    assert not h.watertight and h.holes == 1
    fixed, rep = repair(broken)
    assert fixed.is_watertight
    assert fixed.volume == pytest.approx(1000, rel=1e-6)
    assert any("delik" in s for s in rep.steps)


def test_flipped_faces():
    s = trimesh.creation.icosphere(subdivisions=2, radius=5)
    f = s.faces.copy()
    f[::3] = f[::3, ::-1]
    broken = raw(s.vertices, f)
    assert not check(broken).winding_consistent
    fixed, _ = repair(broken)
    h = check(fixed)
    assert h.ok and fixed.volume > 0


def test_inverted_mesh():
    s = trimesh.creation.box((5, 5, 5))
    inv = raw(s.vertices, s.faces[:, ::-1])
    assert check(inv).inverted
    fixed, _ = repair(inv)
    assert fixed.volume == pytest.approx(125)


def test_soup_duplicate_and_degenerate():
    box = soup(trimesh.creation.box((10, 10, 10)))
    v = np.vstack([box.vertices, [[0, 0, 0], [1, 1, 1], [2, 2, 2]]])
    f = np.vstack([box.faces, box.faces[:3], [[36, 37, 38]]])
    broken = raw(v, f)
    h = check(broken)
    assert h.degenerate_faces >= 1
    fixed, rep = repair(broken)
    assert fixed.is_watertight and fixed.volume == pytest.approx(1000)
    assert any("birleştirildi" in s for s in rep.steps)


def test_hollowed_inner_shell_kept_inward():
    outer = trimesh.creation.icosphere(subdivisions=3, radius=10)
    inner = trimesh.creation.icosphere(subdivisions=3, radius=8)
    m = trimesh.util.concatenate([outer, inner])
    fixed, _ = repair(m)
    assert fixed.body_count == 2
    expected = 4 / 3 * np.pi * (10 ** 3 - 8 ** 3)
    assert fixed.volume == pytest.approx(expected, rel=0.02)


def test_make_solid_union():
    a = trimesh.creation.box((10, 10, 10))
    b = trimesh.creation.box((10, 10, 10))
    b.apply_translation((5, 0, 0))
    m = trimesh.util.concatenate([a, b])
    fixed, rep = repair(m, make_solid=True)
    assert fixed.body_count == 1
    assert fixed.volume == pytest.approx(1500, rel=1e-4)


def test_original_untouched():
    box = trimesh.creation.box((10, 10, 10))
    broken = raw(box.vertices, box.faces[2:])
    n = len(broken.faces)
    repair(broken)
    assert len(broken.faces) == n
