import numpy as np
import pytest
import trimesh

from hephaistos.core.analysis import find_islands
from hephaistos.core.hollow import HollowSettings, hollow, occupancy, wall_thickness_ok
from hephaistos.core.slicing.slicer import rasterize, slice_mesh


def test_occupancy_volume():
    s = trimesh.creation.icosphere(subdivisions=4, radius=10)
    g, _ = occupancy(s, 0.25)
    assert g.sum() * 0.25 ** 3 == pytest.approx(s.volume, rel=0.03)


def test_hollow_sphere_volume_and_wall():
    s = trimesh.creation.icosphere(subdivisions=4, radius=10)
    r = hollow(s, HollowSettings(wall=2.0, voxel=0.25))
    expected = 4 / 3 * np.pi * (10 ** 3 - 8 ** 3)
    assert r.mesh.volume == pytest.approx(expected, rel=0.08)
    assert r.inner.volume < 0
    assert wall_thickness_ok(s, r.inner, 2.0) == pytest.approx(2.0, abs=0.4)


def test_hollow_slices_as_ring():
    s = trimesh.creation.icosphere(subdivisions=4, radius=10)
    s.apply_translation((50, 40, 10))
    r = hollow(s, HollowSettings(wall=2.0, voxel=0.25))
    sr = slice_mesh(r.mesh, 0.05)
    mid = sr.n_layers // 2
    bm = rasterize(sr.layer_segments(mid), (11520, 5120), (0.019, 0.024))
    area = (bm > 0).sum() * 0.019 * 0.024
    assert area == pytest.approx(np.pi * (100 - 64), rel=0.1)  # halka
    assert bm[int(40 / 0.024), int(50 / 0.019)] == 0


def test_self_supporting_cavity_ceiling_is_45deg():
    from hephaistos.core.analysis import overhang_mask
    box = trimesh.creation.box((20, 20, 16))
    box.apply_translation((0, 0, 8))
    plain = hollow(box, HollowSettings(wall=2.0, voxel=0.25))
    selfs = hollow(box, HollowSettings(wall=2.0, voxel=0.25, self_supporting=True))
    # iç kabukta destek isteyen (aşağı bakan, yatık) tavan alanı: düz tavanda büyük, 45° tavanda ~0
    def ceiling_area(inner):
        m = inner.copy()
        m.invert()  # boşluk katısı olarak bak: boşluğun tavanı = katının üst yüzü; overhang = katı model tavanı
        up = m.face_normals[:, 2] > np.cos(np.radians(40))
        return float(m.area_faces[up].sum())
    assert ceiling_area(plain.inner) > 100
    assert ceiling_area(selfs.inner) < 0.25 * ceiling_area(plain.inner)  # 246 → ~40 mm² (halka tepeleri)
    assert 0 < selfs.cavity_volume < plain.cavity_volume


def test_thin_part_not_hollowed():
    thin = trimesh.creation.box((20, 20, 3))
    r = hollow(thin, HollowSettings(wall=2.0, voxel=0.2))
    assert r.inner is None and r.cavity_volume == 0


def test_gyroid_infill_adds_material_and_stays_open():
    from scipy import ndimage
    from hephaistos.core.holes import find_traps, auto_drain_holes, drill_many
    box = trimesh.creation.box((30, 30, 24))
    box.apply_translation((0, 0, 12))
    plain = hollow(box, HollowSettings(wall=2.0, voxel=0.3))
    gyr = hollow(box, HollowSettings(wall=2.0, voxel=0.3, infill="gyroid", infill_spacing=6, infill_thickness=0.8))
    assert gyr.cavity_volume < plain.cavity_volume * 0.92   # dolgu malzeme ekledi
    assert gyr.cavity_volume > plain.cavity_volume * 0.5    # ama boşluk büyük ölçüde kaldı
    # gyroid uzayı iki iç içe labirente böler → 2 ana boşluk ağı (+ kenar parçaları); her ağa drenaj gerekir
    vols = sorted((abs(b.volume) for b in gyr.inner.split(only_watertight=False)), reverse=True)
    assert sum(vols[:2]) > 0.9 * sum(vols)


def test_honeycomb_infill_creates_closed_cells():
    box = trimesh.creation.box((30, 30, 16))
    box.apply_translation((0, 0, 8))
    hc = hollow(box, HollowSettings(wall=2.0, voxel=0.3, infill="honeycomb", infill_spacing=6, infill_thickness=0.8,
                                    honeycomb_windows=False))
    assert hc.inner.body_count >= 8  # her altıgen hücre ayrı boşluk


def test_unknown_infill():
    with pytest.raises(ValueError):
        hollow(trimesh.creation.box((20, 20, 20)), HollowSettings(voxel=0.5, infill="kare"))


def test_hollow_ceiling_gets_internal_supports_on_cavity_floor():
    """İç destek (Formware InternalSupports): boşluk tavanındaki ankrajlar plakaya değil boşluğun tabanına oturur."""
    from hephaistos.core.supports.base import SupportSettings, auto_support
    b = trimesh.creation.box((20, 20, 14))
    b.apply_translation((60, 40, 7))
    h = hollow(b, HollowSettings(wall=2.0))
    m, res = auto_support(h.mesh, SupportSettings(z_lift=5.0))
    lo, hi = m.bounds[0][2], m.bounds[1][2]
    inner = [x for x in res.structure.bars if lo + 3 < x.anchor[2] < hi - 0.5]   # tavan: tabandan yukarıda
    assert inner and all(x.on_model and x.end[2] > lo + 1 for x in inner)
    assert not res.islands
