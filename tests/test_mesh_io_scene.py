import numpy as np
import pytest
import trimesh

from hephaistos.core import mesh_io
from hephaistos.core.scene import Scene


@pytest.mark.parametrize("ext", [".stl", ".obj", ".3mf", ".ply"])
def test_roundtrip_formats(tmp_path, ext):
    box = trimesh.creation.box((10, 20, 30))
    p = tmp_path / f"kutu{ext}"
    mesh_io.save(box, p)
    res = mesh_io.load(p)
    assert len(res) == 1
    assert res[0].mesh.volume == pytest.approx(6000, rel=1e-4)
    assert res[0].warnings == []


def test_ascii_stl(tmp_path):
    p = tmp_path / "a.stl"
    p.write_bytes(trimesh.exchange.stl.export_stl_ascii(trimesh.creation.icosphere(radius=5)).encode())
    assert mesh_io.load(p)[0].mesh.is_watertight


def test_multi_object_3mf(tmp_path):
    p = tmp_path / "coklu.3mf"
    a = trimesh.creation.box((5, 5, 5))
    b = trimesh.creation.box((5, 5, 5))
    b.apply_translation((20, 0, 0))
    mesh_io.save([a, b], p)
    assert len(mesh_io.load(p)) == 2


def test_unit_warnings():
    tiny = trimesh.creation.box((0.05, 0.05, 0.05))
    huge = trimesh.creation.box((5000, 10, 10))
    assert mesh_io.unit_warnings(tiny)
    assert mesh_io.unit_warnings(huge)
    assert not mesh_io.unit_warnings(trimesh.creation.box((20, 20, 20)))


def test_unsupported(tmp_path):
    with pytest.raises(ValueError):
        mesh_io.load(tmp_path / "x.step")


def test_scene_add_centers_on_plate():
    s = Scene()
    o = s.add("kutu", trimesh.creation.box((10, 10, 10)))
    lo, hi = o.world_bounds()
    assert lo[2] == pytest.approx(0)
    assert (lo[:2] + hi[:2]) / 2 == pytest.approx(s.volume[:2] / 2)
    assert s.fits(o)
    # orijinal mesh değişmedi
    assert o.mesh.bounds[0][2] == pytest.approx(-5)


def test_scene_fits_and_plate_mesh():
    s = Scene()
    big = s.add("büyük", trimesh.creation.box((300, 10, 10)))
    assert not s.fits(big)
    s.add("küçük", trimesh.creation.box((10, 10, 10)), plate=1)
    assert len(s.on_plate(1)) == 1
    pm = s.plate_mesh(1)
    assert pm.volume == pytest.approx(1000)
    assert s.plate_mesh(5) is None
