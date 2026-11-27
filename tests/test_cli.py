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
    assert (tmp_path / "k.goo").exists()  # ara .goo yine de üretildi
