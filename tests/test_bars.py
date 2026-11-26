import numpy as np
import pytest
import trimesh

from hephaistos.core.analysis import find_islands
from hephaistos.core.supports.geometry import BarSettings, build_bars
from hephaistos.core.supports.points import generate_anchors


def lifted(m, z=5.0):
    m = m.copy()
    m.apply_translation((0, 0, z - m.bounds[0][2]))
    return m


def test_lifted_box_fully_supported_no_islands():
    box = lifted(trimesh.creation.box((12, 12, 3)))
    st = build_bars(box, generate_anchors(box))
    assert len(st.bars) > 0 and st.skipped == 0
    assert all(not b.on_model and b.end[2] == 0 for b in st.bars)
    sup = st.mesh()
    assert sup.bounds[0][2] == pytest.approx(0, abs=1e-6)
    combined = trimesh.util.concatenate([box, sup])
    # destekler plakadan başlar → model artık ada değil
    assert find_islands(combined) == []


def test_bar_penetrates_model():
    box = lifted(trimesh.creation.box((4, 4, 2)))
    st = build_bars(box, generate_anchors(box))
    s = BarSettings()
    top = st.mesh().bounds[1][2]
    # dik uçta tam penetrasyon; eğik uçta (köşe normali) koni kenarı biraz daha yükselebilir
    assert 5.0 + s.penetration * 0.7 - 1e-6 <= top <= 5.0 + s.penetration + s.tip_top_width / 2 + 1e-6


def test_support_lands_on_lower_model():
    # alt basamak plakada, üstteki çıkıntı onun üstünde
    lower = trimesh.creation.box((20, 20, 4))
    lower.apply_translation((0, 0, 2))
    shelf = trimesh.creation.box((6, 6, 2))
    shelf.apply_translation((0, 0, 12))  # 11..13, alt basamağın 7 mm üstünde
    m = trimesh.util.concatenate([lower, shelf])
    st = build_bars(m, generate_anchors(m))
    on_model = [b for b in st.bars if b.on_model]
    assert on_model and all(b.end[2] == pytest.approx(4.0, abs=1e-3) for b in on_model)


def test_tip_geometry_widths():
    from hephaistos.core.supports.points import Anchors
    box = lifted(trimesh.creation.box((2, 2, 2)), 10)
    s = BarSettings()
    one = Anchors(np.array([[0.0, 0.0, 10.0]]), np.array([[0, 0, -1.0]]), np.array([2]))
    sup = build_bars(box, one, s).mesh()
    top = sup.vertices[np.isclose(sup.vertices[:, 2], 10 + s.penetration)]
    r = np.linalg.norm(top[:, :2], axis=1).max()
    assert r == pytest.approx(s.tip_top_width / 2, abs=1e-6)
    foot = sup.vertices[np.isclose(sup.vertices[:, 2], 0)]
    assert np.linalg.norm(foot[:, :2], axis=1).max() == pytest.approx(s.foot_width / 2, abs=1e-6)


def test_empty_anchors():
    from hephaistos.core.supports.points import Anchors
    st = build_bars(trimesh.creation.box(), Anchors(np.empty((0, 3)), np.empty((0, 3)), np.empty(0, int)))
    assert st.mesh() is None
