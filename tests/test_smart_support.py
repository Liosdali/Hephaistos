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


def _step_scene():
    """Geniş alt kat (tabana yol yok) + üstünde basamak (x<0) + ankrajın olduğu tavan; ankraj basamak
    kenarının hemen sağında: sütunun bir kenarı basamağa (z=6), merkezi alt kata (z=3) çarpar."""
    floor = trimesh.creation.box((60, 60, 1)); floor.apply_translation((0, 0, 2.5))      # üst yüz z=3
    step = trimesh.creation.box((20, 60, 3)); step.apply_translation((-10, 0, 4.5))      # x<0, üst yüz z=6
    roof = trimesh.creation.box((10, 10, 1)); roof.apply_translation((0, 0, 11.5))       # alt yüz z=11
    return trimesh.util.concatenate([floor, step, roof])


def test_on_model_foot_reaches_surface_at_ledge_edge():
    """Eski hata: çubuk sütunun en yüksek çarpmasına (basamak, z=6) oturup ters ucu z=5.3'te, yüzeyin
    (z=3) 2.3 mm üstünde havada bırakıyordu — havada uç kendisi ada olur, baskıda sarkar."""
    from hephaistos.core.supports.raycast import caster
    m = _step_scene()
    st = build_bars(m, one((0.3, 0, 11.0)), BarSettings(base_z=0.0))
    assert st.skipped == 0 and len(st.bars) == 1
    b = st.bars[0]
    assert b.on_model
    surface = caster(m).down_hit_z(np.array([[b.end[0], b.end[1], b.end[2] + 1e-3]]))[0]
    assert b.land_z == pytest.approx(surface, abs=1e-6)
    assert b.end[2] - b.land_z <= st.settings.max_foot_gap          # kenara değil düz bir yere oturdu
    sup = st.mesh()
    # destek, ayağın merkezindeki yüzeye gömülür
    foot = sup.vertices[np.linalg.norm(sup.vertices[:, :2] - b.end[:2], axis=1) < 0.3]
    assert foot[:, 2].min() <= surface - st.settings.penetration + 1e-6


def test_flat_landing_unchanged():
    shelf = trimesh.creation.box((40, 40, 1)); shelf.apply_translation((0, 0, 3.5))       # üst yüz z=4
    roof = trimesh.creation.box((6, 6, 1)); roof.apply_translation((0, 0, 10.5))
    m = trimesh.util.concatenate([shelf, roof])
    st = build_bars(m, one((0, 0, 10.0)), BarSettings(base_z=0.0, slanted=False))
    b = st.bars[0]
    assert b.on_model and b.knee is None and b.end[2] == pytest.approx(4.0) and b.land_z == pytest.approx(4.0)
    sup = st.mesh()
    assert sup.bounds[0][2] == pytest.approx(4.0 - st.settings.penetration - 0.5, abs=1e-6)
