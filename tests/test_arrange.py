import pytest
import trimesh

from hephaistos.core.arrange import arrange, duplicate, overlaps
from hephaistos.core.scene import Scene

VOL = (218.88, 122.88, 260.0)


def apply(placements):
    for p in placements:
        p.obj.matrix = p.matrix
        p.obj.plate = p.plate


def test_arrange_removes_overlap_and_stays_inside():
    s = Scene()
    for size in [(30, 20, 10), (40, 40, 5), (15, 60, 8), (25, 25, 25), (10, 10, 10)]:
        s.add("k", trimesh.creation.box(size))
    assert overlaps(s.objects)
    apply(arrange(s.objects, VOL))
    assert not overlaps(s.objects)
    assert all(s.fits(o) for o in s.objects)
    assert {o.plate for o in s.objects} == {0}


def test_overflow_to_next_plate():
    s = Scene()
    for _ in range(12):
        s.add("büyük", trimesh.creation.box((60, 50, 5)))
    apply(arrange(s.objects, VOL))
    assert len({o.plate for o in s.objects}) >= 2
    assert not overlaps(s.objects)
    assert all(s.fits(o) for o in s.objects)


def test_rotation_for_long_part():
    s = Scene()
    o = s.add("uzun", trimesh.creation.box((10, 200, 5)))  # Y'ye (122.88) sığmaz, X'e sığar
    apply(arrange([o], VOL))
    assert s.fits(o)


def test_z_preserved():
    s = Scene()
    o = s.add("k", trimesh.creation.box((10, 10, 10)))
    o.matrix[2, 3] += 7
    z0 = o.world_bounds()[0][2]
    apply(arrange([o], VOL))
    assert o.world_bounds()[0][2] == pytest.approx(z0)


def test_duplicate_and_arrange():
    s = Scene()
    o = s.add("mini", trimesh.creation.icosphere(radius=6))
    copies = duplicate(o, 5)
    s.objects += copies
    assert len(s.objects) == 6 and copies[0].mesh is o.mesh
    assert copies[0].name.endswith("(2)")
    apply(arrange(s.objects, VOL, base_margin=2.5))
    assert not overlaps(s.objects)
