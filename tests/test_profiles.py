import pytest

from hephaistos.core import profiles
from hephaistos.core.formats import goo


def test_printer_matches_reference_goo(small_goo):
    p = profiles.printer()
    g = goo.GooFile.read(small_goo, layers=False)
    assert p.resolution == (g.width, g.height)
    sx, sy, sz = p.build_volume
    assert (g.params["x_size"], g.params["y_size"], g.params["z_size"]) == pytest.approx((sx, sy, sz), abs=1e-3)
    assert p.pixel_mm[0] == pytest.approx(sx / g.width, rel=1e-3)
    assert p.pixel_mm[1] == pytest.approx(sy / g.height, rel=1e-3)
    assert p["mirror"]["y"] == g.params["y_mirror"]


def test_resin_matches_reference_goo(small_goo):
    r = profiles.resin()
    gp = goo.GooFile.read(small_goo, layers=False).params
    assert gp["layer_thickness"] == pytest.approx(r["layer_thickness_mm"])
    assert gp["bottom_layers"] == r["bottom_layers"]
    assert gp["transition_layers"] == r["transition_layers"]
    assert gp["bottom_exposure_time"] == pytest.approx(r["bottom_exposure_s"])
    (d1, v1), (d2, v2) = r["normal"]["lift"]
    assert (gp["lift_distance"], gp["lift_speed"], gp["second_lift_distance"], gp["second_lift_speed"]) == pytest.approx((d1, v1, d2, v2))
    (d1, v1), (d2, v2) = r["normal"]["retract"]
    assert (gp["retract_distance"], gp["retract_speed"], gp["second_retract_distance"], gp["second_retract_speed"]) == pytest.approx((d1, v1, d2, v2))
