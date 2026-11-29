import math

import numpy as np
import pytest

from hephaistos.app.camera_rig import DIRS, EL_LIMIT, SNAP, Turntable, tween


def _rig():
    return Turntable(np.array([100.0, 60.0, 20.0]), az=math.radians(-60), el=math.radians(35), dist=300.0)


def test_camera_roundtrip_and_up_is_z():
    r = _rig()
    pos, focal, up = r.camera()
    assert up == (0.0, 0.0, 1.0)
    assert np.allclose(focal, r.target)
    assert np.linalg.norm(pos - focal) == pytest.approx(300.0)
    back = Turntable.from_camera(pos, focal)
    assert back.az == pytest.approx(r.az) and back.el == pytest.approx(r.el) and back.dist == pytest.approx(300.0)


def test_orbit_turns_and_tilts_but_never_passes_the_pole():
    r = _rig()
    r.orbit(100, 0)                                   # yatay: yalnızca yön
    assert r.el == pytest.approx(math.radians(35))
    assert r.az == pytest.approx(math.radians(-60) - 100 * 0.0085)
    r.orbit(0, 10_000)                                # çok aşağı sürükle: eğim sınırda durur
    assert r.el == pytest.approx(EL_LIMIT)
    r.orbit(0, -100_000)
    assert r.el == pytest.approx(-EL_LIMIT)
    pos, focal, up = r.camera()
    assert up == (0.0, 0.0, 1.0)


def test_snap_rounds_to_15_degrees():
    r = _rig()
    r.orbit(37, -11, snap=True)
    assert (r.az / SNAP) == pytest.approx(round(r.az / SNAP))
    assert (r.el / SNAP) == pytest.approx(round(r.el / SNAP))


def test_tween_takes_short_way_around():
    a = Turntable(np.zeros(3), math.radians(350), 0.2, 100)
    b = Turntable(np.ones(3), math.radians(10), 0.4, 200)
    m = tween(a, b, 0.5)
    assert math.cos(m.az) == pytest.approx(1.0) and math.sin(m.az) == pytest.approx(0.0, abs=1e-9)
    assert m.el == pytest.approx(0.3) and m.dist == pytest.approx(150) and np.allclose(m.target, 0.5)
    end = tween(a, b, 1.0)
    assert math.cos(end.az - b.az) == pytest.approx(1.0)


def test_presets_match_existing_view_directions():
    c = np.array([109.44, 61.44, 20.8])
    assert Turntable.preset("top", c, 273.6).el == pytest.approx(EL_LIMIT)
    for name, d in DIRS.items():
        pos, focal, _ = Turntable.preset(name, c, 273.6).camera()
        v = (pos - focal) / np.linalg.norm(pos - focal)
        want = np.asarray(d, float) / np.linalg.norm(d)
        if name in ("top", "bottom"):
            assert abs(v[2]) == pytest.approx(math.sin(EL_LIMIT))   # kutup sınırı
            assert np.sign(v[2]) == np.sign(want[2])
        else:
            assert np.allclose(v, want, atol=1e-9)


def test_pan_moves_target_perpendicular_to_view():
    r = _rig()
    pos0, f0, _ = r.camera()
    view = (f0 - pos0) / np.linalg.norm(f0 - pos0)
    r.pan(40, -25)
    d = r.target - f0
    assert np.linalg.norm(d) > 0 and abs(float(d @ view)) < 1e-9


def test_zoom_is_clamped():
    r = _rig()
    r.zoom(-1e6)
    assert r.dist == pytest.approx(25.0)
    r.zoom(1e6)
    assert r.dist == pytest.approx(1400.0)
