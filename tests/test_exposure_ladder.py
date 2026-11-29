"""Pozlama merdiveni (19.9): Z bantlarına farklı pozlama, GOO katman başına pozlamayla."""
import pytest

from hephaistos.core import calibration as C
from hephaistos.core import profiles
from hephaistos.core.formats import goo


def test_default_exposures_descend_and_cover_range():
    r = profiles.resin("elegoo_abs_like_3")                     # aralık 2.8–3.2 s
    ex = C.default_ladder_exposures(r)
    assert len(ex) == 6 and ex == sorted(ex, reverse=True)      # alttan üste azalan
    assert ex[-1] <= 2.8 * 0.8 + 0.025 and ex[0] >= 3.2 * 1.2 - 0.025    # 0.05 s adıma yuvarlı
    n = C.default_ladder_exposures(profiles.resin())            # aralıksız: pozlama ±%20, genişletilmiş
    assert n[0] > profiles.resin()["exposure_s"] > n[-1]


def test_ladder_geometry():
    mesh, bands = C.exposure_ladder([3.0, 2.5, 2.0])
    assert mesh.is_watertight and mesh.volume > 0
    assert [b[2] for b in bands] == [3.0, 2.5, 2.0]
    assert bands[0][0] == 2.0 and all(a[1] == b[0] for a, b in zip(bands, bands[1:]))
    assert mesh.bounds[1][2] == pytest.approx(2.0 + 3 * 3.0)
    with pytest.raises(ValueError):
        C.exposure_ladder([2.0] * 9)


def test_export_ladder_writes_band_exposures(tmp_path):
    p, r = profiles.printer(), profiles.resin()
    g, bands = C.export_ladder(tmp_path / "m.goo", p, r, exposures=[3.0, 2.5, 2.0])
    back = goo.GooFile.read(tmp_path / "m.goo")
    lh = r["layer_thickness_mm"]
    ex = [l.params["exposure_time"] for l in back.layers]
    assert ex[0] == r["bottom_exposure_s"]                      # alt katmanlar dokunulmadı
    for z0, z1, e in bands:
        inside = [ex[i] for i in range(len(ex)) if z0 <= (i + 0.5) * lh < z1]
        assert inside and all(v == pytest.approx(e) for v in inside)
    nb = r["bottom_layers"] + r["transition_layers"]
    assert all(ex[i] == pytest.approx(r["exposure_s"]) for i in range(nb, len(ex)) if (i + 0.5) * lh < bands[0][0])
    assert "bant 3" in C.describe_ladder(bands) and "2 s" in C.describe_ladder(bands)


def test_ladder_from_app_and_cli(tmp_path, monkeypatch):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    from hephaistos.app.main_window import MainWindow
    from hephaistos.app.plate_settings import PlateSettingsDialog
    w = MainWindow(use_3d=False)
    w.resin = profiles.resin("siraya_fast")
    w.export_ladder(tmp_path / "l.goo", block=True)
    app.processEvents()
    assert (tmp_path / "l.goo").exists() and "bant 6" in w.hint.text()
    asked = []
    monkeypatch.setattr(w, "export_ladder_dialog", lambda *a: asked.append(a))
    d = PlateSettingsDialog(w, w.printer, w.resin)
    d.ladder_btn.click()          # pencere açık kalır; merdiven o an seçili profillerle istenir
    assert d.ladder_requested and asked and d.result() != PlateSettingsDialog.Accepted
    from hephaistos import cli
    rc = cli.main(["calibration", "--ladder", "--exposures", "3,2.5", "-o", str(tmp_path / "c.goo")])
    assert rc == 0 and [l.params["exposure_time"] for l in goo.GooFile.read(tmp_path / "c.goo").layers][-1] == 2.5
