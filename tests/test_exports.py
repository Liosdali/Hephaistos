import zipfile
from pathlib import Path

import pytest
import trimesh

from hephaistos.core.formats import uvtools
from hephaistos.core.formats.zip_png import export_zip, read_zip_layer


def test_zip_png_export(tmp_path):
    box = trimesh.creation.box((10, 10, 1))
    box.apply_translation((50, 40, 0.5))
    out = tmp_path / "kutu.zip"
    assert export_zip(box, out) == 20
    with zipfile.ZipFile(out) as z:
        assert {"1.png", "20.png", "run.gcode", "preview.png"} <= set(z.namelist())
        head = z.read("run.gcode").decode()
    assert ";totalLayer:20" in head and ";resolutionX:11520" in head
    bm = read_zip_layer(out, 10)
    assert bm.shape == (5120, 11520)
    assert (bm > 0).sum() * 0.019 * 0.024 == pytest.approx(100, rel=0.01)


def test_uvtools_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(uvtools, "find", lambda: None)
    with pytest.raises(uvtools.UVtoolsNotFound):
        uvtools.convert(tmp_path / "a.goo", tmp_path / "a.ctb")


def test_uvtools_command():
    cmd = uvtools.build_command(Path("C:/UV/UVtoolsCmd.exe"), Path("x.goo"), Path("y.CTB"))
    assert cmd[1:] == ["convert", "x.goo", "ctb", "y.CTB"]
