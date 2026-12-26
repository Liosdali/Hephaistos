import pytest
import trimesh

from hephaistos.cli import main
from hephaistos.core.formats import goo
from tests.conftest import REF_DIR


def test_slice_stl(tmp_path, capsys):
    p = tmp_path / "kup.stl"
    trimesh.creation.box((10, 10, 3)).export(p)
    out = tmp_path / "kup.goo"
    assert main(["slice", str(p), "-o", str(out)]) == 0
    g = goo.GooFile.read(out)
    assert len(g.layers) == 60
    assert "60 katman" in capsys.readouterr().out


def test_info(tmp_path, capsys, small_goo):
    assert main(["info", str(small_goo)]) == 0
    assert "Voxeldance Tango" in capsys.readouterr().out


@pytest.mark.skipif(not (REF_DIR / "D.va.vxp").exists(), reason="referans yok")
def test_slice_vxp_plate(tmp_path):
    out = tmp_path / "p3.goo"
    assert main(["slice", str(REF_DIR / "D.va.vxp"), "--plate", "3", "-o", str(out)]) == 0
    assert len(goo.GooFile.read(out, layers=False).params) and goo.GooFile.read(out, layers=False).params["total_layers"] == 769


def test_bad_plate():
    if not (REF_DIR / "D.va.vxp").exists():
        pytest.skip()
    with pytest.raises(SystemExit):
        main(["slice", str(REF_DIR / "D.va.vxp"), "--plate", "9", "-o", "x.goo"])


def test_slice_with_repair_and_supports(tmp_path, capsys):
    p = tmp_path / "top.stl"
    trimesh.creation.icosphere(subdivisions=3, radius=6).export(p)
    out = tmp_path / "top.goo"
    assert main(["slice", str(p), "--repair", "--supports", "-o", str(out)]) == 0
    g = goo.GooFile.read(out)
    # 6 mm kaldırma + 12 mm küre → ~360 katman, ilk katmanda taban var
    assert 335 <= len(g.layers) <= 342  # 5 mm kaldırma + 12 mm küre
    assert g.layer_bitmap(0).any()
    assert "çubuk" in capsys.readouterr().err


def test_slice_formats_by_extension(tmp_path, monkeypatch):
    from hephaistos.core.formats import uvtools
    p = tmp_path / "k.stl"
    trimesh.creation.box((5, 5, 1)).export(p)
    assert main(["slice", str(p), "-o", str(tmp_path / "k.zip")]) == 0
    assert (tmp_path / "k.zip").exists()
    assert main(["slice", str(p), "--supports", "-o", str(tmp_path / "ks.3mf")]) == 0
    assert (tmp_path / "ks.3mf").exists()
    monkeypatch.setattr(uvtools, "find", lambda: None)
    assert main(["slice", str(p), "-o", str(tmp_path / "k.ctb")]) == 2  # UVtools yok → açık hata
    assert not (tmp_path / "k.goo").exists() and not (tmp_path / "k.ctb").exists()   # dilimlemeden önce söylenir


def test_slice_hep_project_all_plates_uses_project_profiles(tmp_path):
    import trimesh
    from hephaistos.cli import main
    from hephaistos.core import profiles
    from hephaistos.core import project as P
    from hephaistos.core.formats import goo
    from hephaistos.core.scene import Scene
    sc = Scene(profiles.printer("mars5ultra"))
    a = trimesh.creation.box((10, 10, 1)); a.apply_translation((40, 30, 0.5))
    b = trimesh.creation.box((10, 10, 2)); b.apply_translation((40, 30, 1.0))
    sc.add("a", a, center=False)
    sc.add("b", b, center=False)
    sc.objects[1].plate = 2                      # plaka 2 boş, plaka 3 dolu
    sc.plate_count = 3
    r = dict(profiles.resin().data, exposure_s=3.3)
    hep = tmp_path / "p.hep"
    P.save(sc, hep, resin_id="normal", extra={"resin_data": r})
    out = tmp_path / "o.goo"
    assert main(["slice", str(hep), "-o", str(out), "--all"]) == 0
    g1, g3 = goo.GooFile.read(tmp_path / "o_plaka1.goo"), goo.GooFile.read(tmp_path / "o_plaka3.goo")
    assert not (tmp_path / "o_plaka2.goo").exists()
    assert g1.params["total_layers"] == 20 and g3.params["total_layers"] == 40
    assert g1.width == 8520                                 # projenin yazıcısı (Mars 5 Ultra)
    assert abs(g1.params["exposure_time"] - 3.3) < 1e-6     # projenin reçine verisi
    assert main(["slice", str(hep), "-o", str(tmp_path / "x.goo"), "--plate", "1", "--printer", "saturn3ultra"]) == 0
    assert goo.GooFile.read(tmp_path / "x.goo").width == 11520   # açık bayrak önceliklidir
