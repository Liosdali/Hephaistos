import zipfile
from pathlib import Path

import numpy as np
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


def test_zip_uses_same_layer_pipeline_as_goo(tmp_path):
    """ZIP katmanları .goo ile aynı: XY telafisi ve fil ayağı uygulanır (önceden ZIP'te yoktu)."""
    from hephaistos.core import profiles
    from hephaistos.core.formats import goo
    from hephaistos.core.slicing.export_goo import export_goo
    box = trimesh.creation.box((10, 10, 2))
    box.apply_translation((50, 40, 1))
    r = profiles.resin()
    r.data["xy_compensation"] = {"outer_mm": -0.1, "hole_mm": 0.0}
    r.data["elephant_foot"] = {"layers": 3, "pixels": 2}
    export_zip(box, tmp_path / "a.zip", resin=r)
    export_goo(box, tmp_path / "a.goo", resin=r)
    g = goo.GooFile.read(tmp_path / "a.goo")
    for i in (0, 20):
        assert (read_zip_layer(tmp_path / "a.zip", i) == g.layer_bitmap(i)).all()


def test_vector_slices_svg_and_cli(tmp_path):
    from hephaistos.core.formats.vector_slices import export_cli, export_svg, layer_contours
    ring = trimesh.creation.annulus(r_min=3, r_max=6, height=1)
    ring.apply_translation((50, 40, 0.5))
    n = export_svg(ring, tmp_path / "r.svg")
    svg = (tmp_path / "r.svg").read_text("utf-8")
    assert n == 20 and svg.count("<g id=") == 20 and 'fill-rule="evenodd"' in svg
    assert export_cli(ring, tmp_path / "r.cli") == 20
    cli = (tmp_path / "r.cli").read_text("ascii").splitlines()
    assert cli[0] == "$$HEADERSTART" and "$$LAYERS/20" in cli and cli[-1] == "$$GEOMETRYEND"
    layer = cli.index("$$LAYER/550")                               # 11. katman z = 0.55 mm
    polys = [l for l in cli[layer + 1:] if l.startswith("$$POLYLINE")][:2]
    dirs = sorted(int(p.split("/")[1].split(",")[1]) for p in polys)
    assert dirs == [0, 1]                                           # bir dış, bir delik
    for p in polys:                                                 # halka yarıçapları (µm, ±1 piksel)
        v = np.array(p.split("/")[1].split(",")[3:], int).reshape(-1, 2) / 1000.0
        r = np.linalg.norm(v - [50, 40], axis=1).mean()
        assert min(abs(r - 3), abs(r - 6)) < 0.05
        assert (v[0] == v[-1]).all()                                # kapalı
    bm = np.zeros((10, 10), np.uint8)
    assert layer_contours(bm, (0.05, 0.05)) == []
