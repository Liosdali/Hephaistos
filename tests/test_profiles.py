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


def test_printer_catalog_consistent():
    ps = profiles.printers()
    ids = [p["id"] for p in ps]
    assert ids[0] == "saturn3ultra" and {"mars5", "mars5ultra", "saturn4ultra16k"} <= set(ids)
    for p in ps:
        (rx, ry), (px, py) = p.resolution, p.pixel_mm
        x, y, _ = p.build_volume
        assert abs(rx * px - x) < 0.5 and abs(ry * py - y) < 0.5, p["id"]   # ekran = piksel × çözünürlük


def test_unknown_printer_lists_ids():
    import pytest
    with pytest.raises(ValueError, match="saturn3ultra"):
        profiles.printer("yok")


def test_slice_for_other_printer(tmp_path):
    import trimesh
    from hephaistos.core.formats import goo
    from hephaistos.core.slicing.export_goo import export_goo
    p = profiles.printer("saturn4ultra16k")
    box = trimesh.creation.box((10, 10, 0.5))
    box.apply_translation((100, 50, 0.25))
    export_goo(box, tmp_path / "a.goo", printer=p)
    g = goo.GooFile.read(tmp_path / "a.goo")
    assert g.layer_bitmap(0).shape == (6230, 15120)
    assert abs((g.layer_bitmap(0) > 0).sum() * 0.014 * 0.019 - 100) < 2


def test_resin_catalog_and_per_printer_override(tmp_path):
    import json
    rs = profiles.resins()
    assert rs[0]["id"] == "normal" and len(rs) >= 6
    for r in rs:
        assert 0 < r["exposure_s"] < r["bottom_exposure_s"] and r["density_g_ml"] > 1
    d = dict(profiles.resin().data, per_printer={"mars5": {"exposure_s": 1.8, "normal": {"after_retract_s": 0.5}}})
    f = tmp_path / "r.json"
    f.write_text(json.dumps(d), "utf-8")
    a, b = profiles.resin(path=f), profiles.resin(path=f, printer="mars5")
    assert a["exposure_s"] == 2.5 and b["exposure_s"] == 1.8
    assert b["normal"]["after_retract_s"] == 0.5 and b["normal"]["lift"] == a["normal"]["lift"]   # derin birleşme


def test_user_profiles_shadow_and_validate(tmp_path, monkeypatch):
    import pytest
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path))
    mine = dict(profiles.resin().data, id="normal", exposure_s=2.2, name="Benim normalim")
    profiles.save_user(mine, "resins")
    assert profiles.resin("normal")["exposure_s"] == 2.2          # kullanıcı yerleşiği gölgeler
    assert sum(r["id"] == "normal" for r in profiles.resins()) == 1
    p = dict(profiles.printer().data, id="benim_s3u", name="S3U (FEP yeni)")
    profiles.save_user(p, "printers")
    assert profiles.printer("benim_s3u").data.get("user") and "benim_s3u" in [x["id"] for x in profiles.printers()]
    with pytest.raises(ValueError, match="eksik"):
        profiles.save_user({"id": "x"}, "resins")
    with pytest.raises(ValueError, match="id"):
        profiles.save_user(dict(mine, id="../kaçış"), "resins")
    (profiles.user_dir("resins") / "bozuk.json").write_text("{", "utf-8")
    assert profiles.resin("8k")["id"] == "8k"                      # bozuk dosya diğerlerini bozmaz
    assert profiles.delete_user("normal", "resins") and profiles.resin("normal")["exposure_s"] == 2.5
