import numpy as np
import pytest
import trimesh

from hephaistos.core.supports.geometry import BarSettings, _tip_dirs, build_bars
from hephaistos.core.supports.points import Anchors


def one(p, n=(0, 0, -1.0)):
    return Anchors(np.array([p], float), np.array([n], float), np.array([2]))


def test_tip_follows_normal_but_limited():
    s = BarSettings()
    d = _tip_dirs(np.array([[0, 0, -1.0], [1, 0, -1.0], [1, 0, 0.0]]), s)
    assert np.allclose(d[0], [0, 0, -1])
    assert np.degrees(np.arccos(-d[1][2])) == pytest.approx(45, abs=1e-6)
    assert np.degrees(np.arccos(-d[2][2])) == pytest.approx(45, abs=1e-6)  # yatay normal sınırlandı


def test_slanted_support_around_obstacle():
    shelf = trimesh.creation.box((12, 12, 4))
    shelf.apply_translation((0, 0, 2))
    top = trimesh.creation.box((4, 4, 1))
    top.apply_translation((0, 0, 9))
    m = trimesh.util.concatenate([shelf, top])
    st = build_bars(m, one((0, 0, 8.5)), BarSettings(base_z=0.0))
    assert st.skipped == 0 and len(st.bars) == 1
    b = st.bars[0]
    if b.on_model:
        assert b.end[2] == pytest.approx(4.0, abs=1e-3)
    else:
        assert b.knee is not None and b.end[2] == 0.0
        assert max(abs(b.knee[0]), abs(b.knee[1])) > 6 - 1e-6  # rafın dışına çıkmış


def test_slanted_disabled_lands_on_model():
    shelf = trimesh.creation.box((40, 40, 4))
    shelf.apply_translation((0, 0, 2))
    st = build_bars(shelf, one((0, 0, 12.0)), BarSettings(slanted=False))
    assert st.bars[0].on_model and st.bars[0].end[2] == pytest.approx(4.0, abs=1e-3)


def test_bounds_respected():
    s = BarSettings(bounds_xy=(0, 0, 50, 50))
    st = build_bars(trimesh.creation.box((1, 1, 1)), one((0.2, 25, 10)), s)
    assert all(b.end[0] >= 1.0 - 1e-6 for b in st.bars) or st.skipped == 1


def test_ball_contact_adds_geometry():
    a = one((0, 0, 10))
    m = trimesh.creation.box((1, 1, 1))
    m.apply_translation((0, 0, 30))
    n0 = len(build_bars(m, a, BarSettings()).mesh().faces)
    n1 = len(build_bars(m, a, BarSettings(ball_contact=True)).mesh().faces)
    assert n1 > n0
