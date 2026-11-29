import numpy as np
import pytest
import trimesh

from hephaistos.core.analysis import find_islands
from hephaistos.core.supports.base import BaseSettings, SupportSettings, auto_support, base_outline


def test_auto_support_lifts_and_connects():
    s = trimesh.creation.icosphere(subdivisions=4, radius=8)
    model, res = auto_support(s)
    assert model.bounds[0][2] == pytest.approx(5.0)
    sup = res.mesh()
    assert sup.bounds[0][2] == pytest.approx(0, abs=1e-6)
    assert res.base is not None
    assert res.base.bounds[1][2] == pytest.approx(0.5)
    feet = [b for b in res.structure.bars if not b.on_model]
    assert all(b.end[2] == pytest.approx(0.5) for b in feet)  # ayaklar tabanın üstünde
    assert find_islands(trimesh.util.concatenate([model, sup])) == []


def test_projected_vs_convex_area():
    feet = np.array([[0, 0], [20, 0], [0, 20], [20, 20]], float)
    proj = base_outline(feet, BaseSettings(kind="projected", perforate=False))
    conv = base_outline(feet, BaseSettings(kind="convex", perforate=False))
    assert conv.area > proj.area


def test_perforation_holes_avoid_feet():
    feet = np.array([[x, y] for x in range(0, 31, 10) for y in range(0, 31, 10)], float)
    o = base_outline(feet, BaseSettings(kind="convex"))
    assert len(o.interiors) > 0
    for ring in o.interiors:
        c = np.array(ring.coords).mean(0)
        assert np.min(np.linalg.norm(feet - c, axis=1)) > 1.6


def test_no_base():
    s = trimesh.creation.box((5, 5, 5))
    model, res = auto_support(s, SupportSettings(base=BaseSettings(kind="none")))
    assert res.base is None
    assert res.mesh().bounds[0][2] == pytest.approx(0, abs=1e-6)


def test_base_is_watertight():
    feet = np.array([[0, 0], [8, 3]], float)
    from hephaistos.core.supports.base import base_mesh
    m = base_mesh(base_outline(feet, BaseSettings()), BaseSettings())
    assert m.is_volume or all(b.is_watertight for b in m.split())


def test_reported_islands_equal_full_verification():
    """auto_support'un artımlı doğrulamasıyla döndürdüğü kalan adalar = son geometrinin tam doğrulaması."""
    from hephaistos.core.supports.base import verify_support
    rng = np.random.default_rng(11)
    parts = []
    for _ in range(12):
        b = trimesh.creation.icosphere(subdivisions=2, radius=rng.uniform(0.5, 2.0))
        b.apply_translation(rng.uniform([-10, -10, 1], [10, 10, 12]))
        parts.append(b)
    shelf = trimesh.creation.annulus(r_min=2, r_max=6, height=1.0)
    shelf.apply_translation((0, 0, 7))
    parts.append(shelf)
    model = trimesh.util.concatenate(parts)
    for style in ("bar", "tree"):
        m, res = auto_support(model, SupportSettings(style=style))
        full = verify_support(m, res.mesh())
        key = lambda isl: sorted((i.layer, round(i.x, 4), round(i.y, 4), round(i.area_mm2, 4)) for i in isl)
        assert res.islands is not None and key(res.islands) == key(full)
