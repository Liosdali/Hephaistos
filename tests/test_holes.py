import numpy as np
import pytest
import trimesh

from hephaistos.core.holes import _from_manifold, _to_manifold, auto_drain_holes, drill, drill_many, find_traps
from hephaistos.core.hollow import HollowSettings, hollow


def test_drill_round_removes_volume():
    box = trimesh.creation.box((20, 20, 10))
    out = drill(box, (0, 0, -5), (0, 0, 1), diameter=2.0, depth=10)  # boydan boya
    assert out.volume == pytest.approx(4000 - np.pi * 10, rel=0.01)
    assert out.is_watertight


def test_slot_hole_bigger_than_round():
    box = trimesh.creation.box((20, 20, 10))
    r = drill(box, (0, 0, -5), (0, 0, 1), 2.0, 10)
    s = drill(box, (0, 0, -5), (0, 0, 1), 2.0, 10, kind="slot", length=6.0)
    assert s.volume < r.volume


def test_sealed_hollow_is_trap_then_drained():
    sph = trimesh.creation.icosphere(subdivisions=4, radius=10)
    sph.apply_translation((0, 0, 10))
    h = hollow(sph, HollowSettings(wall=2.0, voxel=0.25))
    traps = find_traps(h.mesh, voxel=0.4)
    assert len(traps) == 1 and traps[0].kind == "tuzak"
    assert traps[0].volume == pytest.approx(4 / 3 * np.pi * 8 ** 3, rel=0.15)
    holes = auto_drain_holes(sph, h.inner, diameter=2.0, count=1)
    assert len(holes) == 1 and holes[0]["point"][2] == pytest.approx(0, abs=0.3)
    drained = drill_many(h.mesh, holes)
    assert find_traps(drained, voxel=0.4) == []


def test_cup_facing_fep_is_suction():
    outer = trimesh.creation.box((20, 20, 12))
    outer.apply_translation((0, 0, 6))
    cavity = trimesh.creation.box((14, 14, 12))
    cavity.apply_translation((0, 0, 9))  # 3 mm taban, üstten açık
    cup = _from_manifold(_to_manifold(outer) - _to_manifold(cavity))
    traps = find_traps(cup, voxel=0.4)
    assert any(t.kind == "vantuz" for t in traps)
    flipped = cup.copy()  # açıklık plakaya bakarsa sorun yok
    flipped.apply_transform(trimesh.transformations.rotation_matrix(np.pi, (1, 0, 0)))
    flipped.apply_translation((0, 0, -flipped.bounds[0][2]))
    assert find_traps(flipped, voxel=0.4) == []


def test_solid_has_no_traps():
    assert find_traps(trimesh.creation.box((10, 10, 10)), voxel=0.5) == []


def test_gyroid_and_honeycomb_drain_every_cavity():
    from hephaistos.core.holes import drain_every_cavity
    box = trimesh.creation.box((24, 24, 16))
    box.apply_translation((0, 0, 8))
    for infill in ("gyroid", "honeycomb"):
        h = hollow(box, HollowSettings(wall=2.0, voxel=0.4, infill=infill, infill_spacing=8, infill_thickness=1.0,
                                       honeycomb_windows=False))
        assert find_traps(h.mesh, voxel=0.5, min_volume=5) != []
        holes = drain_every_cavity(box, h.inner, diameter=2.0, min_volume=5)
        assert len(holes) >= 2
        drained = drill_many(h.mesh, holes)
        assert find_traps(drained, voxel=0.5, min_volume=5) == [], infill


def test_honeycomb_windows_connect_cells():
    from hephaistos.core.holes import drain_every_cavity
    box = trimesh.creation.box((30, 30, 20))
    box.apply_translation((0, 0, 10))
    closed = hollow(box, HollowSettings(wall=2.0, voxel=0.3, infill="honeycomb", infill_spacing=8,
                                        infill_thickness=0.9, honeycomb_windows=False))
    open_ = hollow(box, HollowSettings(wall=2.0, voxel=0.3, infill="honeycomb", infill_spacing=8,
                                       infill_thickness=0.9, honeycomb_windows=True))
    big = lambda inner: sum(1 for b in inner.split(only_watertight=False, repair=False) if abs(b.volume) > 5)
    assert big(closed.inner) > 4
    assert big(open_.inner) <= 2          # pencereler hücreleri birleştirdi
    holes = drain_every_cavity(box, open_.inner, min_volume=5)
    assert len(holes) <= 2
    assert find_traps(drill_many(open_.mesh, holes), voxel=0.5, min_volume=5) == []
