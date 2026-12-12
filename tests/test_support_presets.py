"""Destek betikleri (ön ayarlar, 19.6): yerleşikler, kullanıcı betiği, SupportSettings dönüşümü, panel."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.core.supports import presets as P  # noqa: E402
from hephaistos.core.supports.base import SupportSettings  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_builtin_presets_valid_and_default_matches_calibration():
    ps = P.presets()
    assert ps[0]["id"] == "tango" and len(ps) >= 5
    for p in ps:
        P.validate(p)
    s, d = P.to_settings(P.get("tango")), SupportSettings()
    assert (s.anchors.spacing, s.bars.tip_top_width, s.bars.body_width, s.z_lift, s.style) == \
           (d.anchors.spacing, d.bars.tip_top_width, d.bars.body_width, d.z_lift, d.style)
    t = P.to_settings(P.get("tree_mini"))
    assert t.style == "tree" and t.bars.tip_top_width < d.bars.tip_top_width
    assert t.anchors.samples_per_mm2 == d.anchors.samples_per_mm2      # betikte olmayan alanlar korunur


def test_user_presets_shadow_validate_and_delete(tmp_path, monkeypatch):
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path))
    mine = dict(P.get("tango"), id="u_bust", name="Büst · orta", spacing=1.8)
    P.save_user(mine)
    assert P.get("u_bust")["spacing"] == 1.8 and P.get("u_bust").get("user")
    P.save_user(dict(P.get("tango"), body_width=1.4))                  # aynı id → yerleşiği gölgeler
    assert P.presets()[0]["body_width"] == 1.4 and sum(p["id"] == "tango" for p in P.presets()) == 1
    with pytest.raises(ValueError, match="sınır"):
        P.save_user(dict(mine, spacing=50))
    with pytest.raises(ValueError, match="biçim"):
        P.save_user(dict(mine, style="lattice"))
    (P.profiles.user_dir("supports") / "bozuk.json").write_text("{", "utf-8")
    assert P.get("u_bust")                                             # bozuk dosya listeyi bozmaz
    assert P.delete_user("tango") and P.presets()[0]["body_width"] == P.BUILTIN[0]["body_width"]


def test_support_panel_script_fills_and_saves(app, tmp_path, monkeypatch):
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path))
    from hephaistos.app.main_window import MainWindow
    w = MainWindow(use_3d=False)
    sp = w.support_panel
    assert sp.script.currentData() == "tango"
    sp.apply_preset("mini_light")
    v = sp.preset_values()
    assert v["tip_top_width"] == pytest.approx(0.35) and v["spacing"] == pytest.approx(1.6) and v["z_lift"] == 3.0
    assert sp.settings().bars.tip_top_width == pytest.approx(0.35)    # üretim bu değerleri kullanır
    sp.apply_preset("tree")
    assert sp.settings().style == "tree"
    sp.body.setValue(1.7)
    pid = sp.save_preset("Benim ağacım")
    assert sp.script.currentData() == pid and P.get(pid)["body_width"] == pytest.approx(1.7)
    sp.reload_presets()
    assert sp.script.findData(pid) >= 0 and sp.script.currentData() == pid


def test_preset_carries_crease_and_flat_factor():
    d = dict(P.get("tango"), creases=False, critical_spacing_factor=0.5)
    s = P.to_settings(d)
    assert s.anchors.creases is False and s.anchors.critical_spacing_factor == 0.5
    assert P.to_settings(P.get("tango")).anchors.creases is True      # eski betik: varsayılan
    with pytest.raises(ValueError):
        P.validate(dict(d, id="x", name="x", critical_spacing_factor=0.1))
