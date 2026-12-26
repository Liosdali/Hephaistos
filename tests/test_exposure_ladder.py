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


def test_per_layer_features_warn_before_enabling(tmp_path, monkeypatch, capsys):
    """Saturn 3 Ultra firmware riski (UVtools #838): uyarlamalı kaldırma kapalı gelir, açarken ve pozlama
    merdiveninden önce uyarı/onay; komut satırı uyarı basar."""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QFileDialog
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    from hephaistos.app import plate_settings as PS
    from hephaistos.app.main_window import MainWindow
    w = MainWindow(use_3d=False)
    asked, answer = [], [False]
    monkeypatch.setattr(PS, "confirm_per_layer_risk", lambda parent, title: asked.append(title) or answer[0])
    d = PS.PlateSettingsDialog(w, w.printer, w.resin)
    assert not d.adaptive.isChecked() and not asked                    # yerleşik profilde kapalı, soru yok
    d.adaptive.setChecked(True)                                         # reddedildi → geri kapanır
    assert asked == ["Uyarlamalı kaldırma"] and not d.adaptive.isChecked()
    assert not (d.result_profiles()[1].get("adaptive_lift") or {}).get("enabled")
    answer[0] = True
    d.adaptive.setChecked(True)
    assert d.adaptive.isChecked() and d.result_profiles()[1]["adaptive_lift"]["enabled"] is True
    r = profiles.Resin(dict(w.resin.data, adaptive_lift={"enabled": True}))
    asked.clear()
    assert PS.PlateSettingsDialog(w, w.printer, r).adaptive.isChecked() and not asked   # yüklerken sorulmaz
    opened = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: opened.append(a) or ("", ""))
    answer[0] = False
    w.export_ladder_dialog()
    assert asked[-1] == "Pozlama merdiveni" and not opened              # reddedilince kaydet penceresi açılmaz
    answer[0] = True
    monkeypatch.setattr(PS.LadderDialog, "exec", lambda self: PS.LadderDialog.Rejected)
    w.export_ladder_dialog()
    assert not opened                                                   # değer penceresinde İptal
    monkeypatch.setattr(PS.LadderDialog, "exec", lambda self: PS.LadderDialog.Accepted)
    w.export_ladder_dialog()
    assert opened
    from hephaistos import cli
    capsys.readouterr()
    assert cli.main(["calibration", "--ladder", "--exposures", "3,2.5", "-o", str(tmp_path / "c.goo")]) == 0
    err = capsys.readouterr().err
    assert "UYARI" in err and "#838" in err


def test_dimension_test_geometry_and_uncompensated_export(tmp_path):
    p, r = profiles.printer(), profiles.resin()
    mesh, feats = C.dimension_test()
    assert mesh.is_watertight and mesh.bounds[0][2] == pytest.approx(0) and mesh.volume < 10_000   # < 10 ml
    r.data["xy_compensation"] = {"outer_mm": -0.1, "hole_mm": 0.1}
    r.data["shrinkage_pct"] = {"z": 5.0}
    plain = C.uncompensated(r)
    assert "xy_compensation" not in plain.data and "shrinkage_pct" not in plain.data
    g, _ = C.export_dimension_test(tmp_path / "d.goo", p, r)
    assert g.params["total_layers"] == round(20 / r["layer_thickness_mm"])    # büzülme uygulanmadı (Z 20 mm)
    g2, _ = C.export_dimension_test(tmp_path / "d2.goo", p, r, compensated=True)
    assert g2.params["total_layers"] > g.params["total_layers"]                # doğrulama baskısı telafili


def test_compute_compensation_recovers_known_errors():
    s, off, hole, sz, bleed = 0.992, 0.03, 0.02, 0.998, 0.08
    m = {"a_x": 10 * s + 2 * off, "a_y": 10 * s + 2 * off, "b_x": 25 * s + 2 * off, "b_y": 25 * s + 2 * off,
         "a_hole": 4 * s - 2 * hole, "b_hole": 17 * s - 2 * hole, "a_z": 10 * sz + 0.1, "b_z": 20 * sz + 0.1,
         "bridge": 1.0 + bleed}
    m["b_foot"] = m["b_x"] + 2 * 0.095
    comp, notes = C.compute_compensation(m, profiles.printer(), bottom_layers=4)
    assert comp["shrinkage_pct"] == pytest.approx({"x": 0.8, "y": 0.8, "z": 0.2}, abs=1e-3)
    assert comp["xy_compensation"] == pytest.approx({"outer_mm": -0.03, "hole_mm": 0.02}, abs=1e-3)
    assert comp["z_bleed"]["depth_mm"] == pytest.approx(0.08, abs=1e-3)
    assert comp["elephant_foot"] == {"layers": 4, "pixels": 5} and len(notes) == 5
    assert C.compute_compensation({}, None) == ({}, [])                 # ölçüm yok → değişiklik yok


def test_measurements_dialog_fills_fields_and_dimension_export(tmp_path, monkeypatch):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    from hephaistos.app.main_window import MainWindow
    from hephaistos.app.plate_settings import MeasureDialog, PlateSettingsDialog
    w = MainWindow(use_3d=False)
    d = PlateSettingsDialog(w, w.printer, w.resin)
    m = {"a_x": 9.98, "b_x": 24.86, "a_hole": 3.928, "b_hole": 16.824, "a_z": 10.08, "b_z": 20.06,
         "bridge": 1.08, "b_foot": 25.05}
    notes = d.apply_measurements(m)
    assert notes and d.fields[("shrinkage_pct", "x")].value() == pytest.approx(0.8, abs=0.01)
    assert d.fields[("xy_compensation", "hole_mm")].value() == pytest.approx(0.02, abs=0.001)
    assert d.fields[("z_bleed", "depth_mm")].value() == pytest.approx(0.08, abs=0.001)
    r = d.result_profiles()[1]
    assert r["elephant_foot"]["pixels"] == 5 and r["shrinkage_pct"]["z"] == pytest.approx(0.2, abs=0.01)
    md = MeasureDialog(d)
    md.inputs["a_x"].setValue(9.9)
    assert md.values() == {"a_x": 9.9}                                  # boş alanlar gönderilmez
    w.export_dimension_test(tmp_path / "o.goo", block=True)
    QApplication.processEvents()
    assert (tmp_path / "o.goo").exists() and "kumpas" in (tmp_path / "o.txt").read_text("utf-8")
    assert w.hint.text().startswith("Ölçü testi o.goo")


def test_cli_dimension_test(tmp_path):
    from hephaistos import cli
    out = tmp_path / "olcu.goo"
    assert cli.main(["calibration", "--dimensions", "-o", str(out)]) == 0
    assert out.exists() and out.with_suffix(".txt").exists()


def test_connector_test_button_and_export(tmp_path, monkeypatch):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    from hephaistos.app.main_window import MainWindow
    from hephaistos.app.plate_settings import PlateSettingsDialog
    w = MainWindow(use_3d=False)
    d = PlateSettingsDialog(w, w.printer, w.resin)
    asked = []
    monkeypatch.setattr(w, "export_connector_dialog", lambda *a: asked.append(a))
    d.conn_btn.click()
    assert len(asked) == 1
    w.export_connector_test(tmp_path / "b.goo", block=True)
    QApplication.processEvents()
    assert (tmp_path / "b.goo").exists() and "çentik" in (tmp_path / "b.txt").read_text("utf-8")
    assert w.hint.text().startswith("Bağlantı testi b.goo")


def test_socket_test_button_cli_and_export(tmp_path, monkeypatch):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    from hephaistos import cli
    from hephaistos.app.main_window import MainWindow
    from hephaistos.app.plate_settings import PlateSettingsDialog
    w = MainWindow(use_3d=False)
    d = PlateSettingsDialog(w, w.printer, w.resin)
    asked = []
    monkeypatch.setattr(w, "export_socket_dialog", lambda *a: asked.append(a))
    d.sock_btn.click()
    assert len(asked) == 1
    w.export_socket_test(tmp_path / "y.goo", block=True)
    QApplication.processEvents()
    assert (tmp_path / "y.goo").exists() and "PLAKAYA" in (tmp_path / "y.txt").read_text("utf-8")
    assert w.hint.text().startswith("Yuva yönü testi y.goo")
    out = tmp_path / "c.goo"
    assert cli.main(["calibration", "--sockets", "-o", str(out)]) == 0 and out.exists()


def test_ladder_dialog_values_reach_the_file(tmp_path, monkeypatch):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QFileDialog
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "data"))
    from hephaistos.app import plate_settings as PS
    from hephaistos.app.main_window import MainWindow
    w = MainWindow(use_3d=False)
    d = PS.LadderDialog(w, w.resin)
    assert d.exposures() == C.default_ladder_exposures(w.resin) and d.ok.isEnabled()      # önerilen aralık hazır
    d.lo.setValue(2.0)
    d.hi.setValue(3.0)
    d.steps.setValue(3)
    assert d.exposures() == [3.0, 2.5, 2.0] and "bant 1: <b>3 s</b> (en alt)" in d.table.text()
    d.hi.setValue(2.05)                                                 # 3 bant için dar: iki değer aynı olurdu
    assert not d.ok.isEnabled() and "dar" in d.table.text()
    d.hi.setValue(1.5)
    assert not d.ok.isEnabled() and "büyük olmalı" in d.table.text()

    def pick(self):
        self.lo.setValue(2.0), self.hi.setValue(3.0), self.steps.setValue(3)
        return PS.LadderDialog.Accepted
    monkeypatch.setattr(PS.LadderDialog, "exec", pick)
    monkeypatch.setattr(PS, "confirm_per_layer_risk", lambda *_a: True)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(tmp_path / "m.goo"), ""))
    run = w.export_ladder
    monkeypatch.setattr(w, "export_ladder", lambda *a, **k: run(*a, block=True, **k))
    w.export_ladder_dialog()
    g = goo.GooFile.read(tmp_path / "m.goo")
    assert [round(g.layers[int(z / 0.05)].params["exposure_time"], 2) for z in (3.5, 6.5, 9.5)] == [3.0, 2.5, 2.0]
    w.dirty = False
    w.close()
