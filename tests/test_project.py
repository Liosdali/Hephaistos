import json
import zipfile

import numpy as np
import pytest
import trimesh

from hephaistos.core import project
from hephaistos.core.arrange import duplicate
from hephaistos.core.scene import Scene


def test_roundtrip(tmp_path):
    s = Scene()
    a = s.add("küp", trimesh.creation.box((10, 10, 10)))
    a.matrix[0, 3] += 12.5
    b = s.add("küre", trimesh.creation.icosphere(radius=4), plate=1)
    b.visible = False
    b.supports = trimesh.creation.cylinder(radius=0.5, height=3)
    s.objects += duplicate(a, 2)
    s.plate_count = 2
    p = tmp_path / "deneme.hep"
    project.save(s, p, resin_id="normal")
    s2, doc = project.load(p)
    assert doc["resin"] == "normal" and s2.plate_count == 2
    assert [o.name for o in s2.objects] == [o.name for o in s.objects]
    for o1, o2 in zip(s.objects, s2.objects):
        assert np.allclose(o1.matrix, o2.matrix)
        assert o1.plate == o2.plate and o1.visible == o2.visible
        assert o2.mesh.volume == pytest.approx(o1.mesh.volume, rel=1e-5)
    assert s2.objects[1].supports is not None
    assert s2.objects[2].mesh is s2.objects[3].mesh  # paylaşılan mesh tek kez yazıldı/okundu


def test_atomic_save_keeps_old_file_on_error(tmp_path, monkeypatch):
    s = Scene()
    s.add("k", trimesh.creation.box())
    p = tmp_path / "p.hep"
    project.save(s, p)
    before = p.read_bytes()

    def boom(m):
        raise RuntimeError("disk dolu")
    monkeypatch.setattr(project, "_mesh_bytes", boom)
    with pytest.raises(RuntimeError):
        project.save(s, p)
    assert p.read_bytes() == before
    assert not list(tmp_path.glob("*.tmp"))


def test_newer_version_rejected(tmp_path):
    p = tmp_path / "yeni.hep"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("project.json", json.dumps({"version": 99, "objects": []}))
    with pytest.raises(ValueError):
        project.load(p)


def test_autosave_location(tmp_path, monkeypatch):
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path))
    assert project.autosave_path().parent == tmp_path
    assert not project.has_recovery()
    s = Scene()
    s.add("k", trimesh.creation.box())
    project.save(s, project.autosave_path())
    assert project.has_recovery()
    project.clear_recovery()
    assert not project.has_recovery()
