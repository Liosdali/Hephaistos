import numpy as np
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


# ---------------------------------------------------------------- place_new: mevcutları oynatmadan yerleştir

def _footprint(o, margin=2.5):
    lo, hi = o.world_bounds()
    return lo[0] - margin, lo[1] - margin, hi[0] + margin, hi[1] + margin


def _clear(a, b, gap=3.0 - 1e-6):
    ax0, ay0, ax1, ay1 = _footprint(a)
    bx0, by0, bx1, by1 = _footprint(b)
    return ax1 + gap <= bx0 or bx1 + gap <= ax0 or ay1 + gap <= by0 or by1 + gap <= ay0


def _place(s, new, active=0, count=1):
    from hephaistos.core.arrange import place_new
    existing = [o for o in s.objects if o not in new]
    pl, n = place_new(new, existing, count, active, VOL)
    apply(pl)
    return n


def test_place_new_on_empty_plate_is_centered():
    s = Scene()
    new = [s.add("k", trimesh.creation.box((30, 20, 10))), s.add("k", trimesh.creation.box((40, 30, 10)))]
    assert _place(s, new) == 1
    lo = min(o.world_bounds()[0][0] for o in new)
    hi = max(o.world_bounds()[1][0] for o in new)
    assert (lo + hi) / 2 == pytest.approx(VOL[0] / 2, abs=1.0) and _clear(*new)


def test_place_new_keeps_existing_and_fills_free_space():
    s = Scene()
    a = s.add("a", trimesh.creation.box((60, 50, 20)))         # plaka ortasında
    before = a.matrix.copy()
    new = [s.add("n", trimesh.creation.box((30, 30, 10))) for _ in range(3)]
    assert _place(s, new) == 1
    assert (a.matrix == before).all() and a.plate == 0
    objs = [a, *new]
    assert all(o.plate == 0 and s.fits(o) for o in new)
    assert all(_clear(p, q) for i, p in enumerate(objs) for q in objs[i + 1:])


def test_place_new_overflows_to_new_plate_and_uses_other_free_space_first():
    s = Scene()
    big = s.add("dolu", trimesh.creation.box((200, 110, 10)))   # plaka 1'i doldurur
    other = s.add("yarım", trimesh.creation.box((60, 100, 10)))   # ortada; iki yanında ~74 mm boşluk
    other.plate = 1
    new = [s.add("n", trimesh.creation.box((60, 60, 10))), s.add("n", trimesh.creation.box((100, 100, 10)))]
    n = _place(s, new, active=0, count=2)
    small = new[0]
    assert small.plate == 1 and _clear(small, other)            # diğer dolu plakanın boşluğu önce
    assert new[1].plate == 2 and n == 3                           # sığmayan yeni plakaya
    assert big.plate == 0 and all(s.fits(o) for o in new)


def test_place_new_rotates_long_model_to_fit():
    s = Scene()
    a = s.add("a", trimesh.creation.box((100, 110, 10)))
    a.matrix[0, 3] -= 55                                          # sola yasla: sağda 100 x 120 boşluk
    new = [s.add("uzun", trimesh.creation.box((20, 110, 10)))]    # 110 boy taban payıyla dik sığmaz... döndür
    new[0].matrix = trimesh.transformations.rotation_matrix(1.5707963, [0, 0, 1]) @ new[0].matrix
    _place(s, new)
    assert new[0].plate == 0 and s.fits(new[0]) and _clear(a, new[0])


def _true_overlap(a, b, cell=0.25) -> bool:
    """İki nesnenin gerçek XY izleri (pay yok) kesişiyor mu?"""
    from hephaistos.core.arrange import _footprint_mask
    ma, oa = _footprint_mask(a.mesh, a.matrix, cell, 0.0)
    mb, ob = _footprint_mask(b.mesh, b.matrix, cell, 0.0)
    lo = np.minimum(oa, ob)
    hi = np.maximum(oa + np.array(ma.shape[::-1]) * cell, ob + np.array(mb.shape[::-1]) * cell)
    n = np.ceil((hi - lo) / cell).astype(int) + 2
    A, B = np.zeros(n[::-1], np.uint8), np.zeros(n[::-1], np.uint8)
    ca, cb = np.round((oa - lo) / cell).astype(int), np.round((ob - lo) / cell).astype(int)
    A[ca[1]:ca[1] + ma.shape[0], ca[0]:ca[0] + ma.shape[1]] = ma
    B[cb[1]:cb[1] + mb.shape[0], cb[0]:cb[0] + mb.shape[1]] = mb
    return bool((A & B).any())


def test_nest_puts_small_part_inside_ring_hole():
    from hephaistos.core.arrange import nest
    ring = trimesh.creation.annulus(r_min=16, r_max=20, height=3)
    cube = trimesh.creation.box((8, 8, 8))
    vol = (46, 46, 100)
    s = Scene()
    s.add("halka", ring)
    s.add("küp", cube)
    assert max(p.plate for p in arrange(s.objects, vol, base_margin=2.5)) == 1   # raf dizme: 2 plaka
    pl = nest(s.objects, vol, base_margin=2.5)
    assert {p.plate for p in pl} == {0}                                         # şekle göre: tek plaka
    apply(pl)
    r, c = s.objects
    assert not _true_overlap(r, c)
    for o in s.objects:
        lo, hi = o.world_bounds()
        assert lo[0] >= 2.5 - 1.01 and lo[1] >= 2.5 - 1.01 and hi[0] <= 46 - 2.5 + 1.01 and hi[1] <= 46 - 2.5 + 1.01
    cc = c.world_bounds().mean(axis=0)[:2]
    assert np.linalg.norm(cc - r.world_bounds().mean(axis=0)[:2]) < 16 - 4         # küp deliğin içinde


def test_nest_many_boxes_no_overlap_and_overflow():
    from hephaistos.core.arrange import nest
    s = Scene()
    for i in range(12):
        s.add(f"k{i}", trimesh.creation.box((20, 12, 5)))
    pl = nest(s.objects, VOL, base_margin=2.5)
    apply(pl)
    for p in range(max(q.plate for q in pl) + 1):
        on = [o for o, q in zip(s.objects, pl) if q.plate == p]
        assert all(not _true_overlap(a, b) for i, a in enumerate(on) for b in on[i + 1:])
