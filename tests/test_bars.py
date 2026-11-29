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


def _old_frustum(p_top, p_bot, r_top, r_bot, sections):
    """Eski tek tek kurulum (referans)."""
    axis = np.asarray(p_top, float) - np.asarray(p_bot, float)
    h = float(np.linalg.norm(axis))
    if h < 1e-6:
        axis, h = np.array([0, 0, 1e-3]), 1e-3
    ang = np.linspace(0, 2 * np.pi, sections, endpoint=False)
    ring = np.c_[np.cos(ang), np.sin(ang), np.zeros(sections)]
    v = np.vstack([ring * r_bot, ring * r_top + [0, 0, h], [[0, 0, 0], [0, 0, h]]])
    f = []
    for i in range(sections):
        j = (i + 1) % sections
        f += [[i, j, sections + j], [i, sections + j, sections + i]]
        f += [[2 * sections, j, i], [2 * sections + 1, sections + i, sections + j]]
    m = trimesh.Trimesh(v, np.array(f), process=False)
    d = axis / np.linalg.norm(axis)
    if not np.allclose(d, [0, 0, 1]):
        m.apply_transform(trimesh.geometry.align_vectors([0, 0, 1.0], d))
    m.apply_translation(p_bot)
    return m


def test_vectorized_frustums_match_old():
    from hephaistos.core.supports.geometry import frustums
    rng = np.random.default_rng(0)
    tops = rng.uniform(-5, 5, (60, 3))
    bots = tops + rng.normal(size=(60, 3)) * 3
    bots[:20] = tops[:20] - [0, 0, 4.0]          # dikey (çoğunluk) → bit düzeyinde aynı olmalı
    bots[20] = tops[20] + [0, 0, 2.0]            # ters yön
    bots[21] = tops[21]                          # sıfır uzunluk
    rt, rb = rng.uniform(0.2, 1, 60), rng.uniform(0.2, 1, 60)
    V, F = frustums(tops, bots, rt, rb, 8)
    nv = 18
    for k in range(60):
        old = _old_frustum(tops[k], bots[k], rt[k], rb[k], 8)
        v = V[k * nv:(k + 1) * nv]
        assert np.array_equal(F[k * 32:(k + 1) * 32] - k * nv, old.faces)
        new = trimesh.Trimesh(v, old.faces, process=False)
        if k < 20:
            assert np.allclose(v, old.vertices, atol=1e-12)
        assert np.allclose(v[16:], old.vertices[16:], atol=1e-9)           # eksen uçları aynı
        assert new.volume == pytest.approx(old.volume, rel=1e-9, abs=1e-12)  # aynı yön (pozitif hacim)
        assert np.allclose(np.sort(np.linalg.norm(v - v[16], axis=1)), np.sort(np.linalg.norm(
            old.vertices - old.vertices[16], axis=1)), atol=1e-9)


def test_structure_mesh_same_size_as_parts():
    from hephaistos.core.supports.geometry import _bar_mesh
    m = trimesh.creation.box((10, 10, 2)); m.apply_translation((0, 0, 8))
    st = build_bars(m, generate_anchors(m), BarSettings(ball_contact=True))
    whole = st.mesh()
    parts = [p for b in st.bars for p in _bar_mesh(b, st.settings)]
    assert len(whole.faces) == sum(len(p.faces) for p in parts)
    assert whole.volume == pytest.approx(sum(p.volume for p in parts), rel=1e-9)
