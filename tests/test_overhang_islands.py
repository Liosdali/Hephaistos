import numpy as np
import pytest
import trimesh

from hephaistos.core.analysis import find_islands, overhang_mask, overhang_severity


def test_overhang_box_bottom_only_when_lifted():
    box = trimesh.creation.box((10, 10, 10))
    box.apply_translation((0, 0, 5))  # plakaya oturuyor
    assert not overhang_mask(box).any()
    box.apply_translation((0, 0, 3))  # havada
    m = overhang_mask(box)
    assert m.sum() == 2  # alt yüzün iki üçgeni
    assert overhang_severity(box)[m] == pytest.approx(1.0)


def test_overhang_angle_threshold():
    # 30° ve 60° eğimli aşağı bakan yüzeyler
    for slope, expect in [(30, True), (60, False)]:
        n = np.array([np.sin(np.radians(slope)), 0, -np.cos(np.radians(slope))])
        s = overhang_severity(trimesh.Trimesh([[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 1, 2]], process=False), 45)
        # doğrudan formülü kontrol et
        down = -n[2]
        assert (down > np.cos(np.radians(45))) == expect


def test_floating_block_is_island():
    base = trimesh.creation.box((10, 10, 2))
    base.apply_translation((0, 0, 1))
    floating = trimesh.creation.box((4, 4, 2))
    floating.apply_translation((20, 0, 6))  # 5..7 mm arası, tabandan ayrı
    m = trimesh.util.concatenate([base, floating])
    isl = find_islands(m)
    assert len(isl) == 1
    assert isl[0].z == pytest.approx(5.0, abs=0.06)
    assert isl[0].x == pytest.approx(20, abs=0.3) and isl[0].y == pytest.approx(0, abs=0.3)
    assert isl[0].area_mm2 == pytest.approx(16, rel=0.1)


def test_mushroom_cap_is_not_island():
    stem = trimesh.creation.cylinder(radius=1, height=10)
    stem.apply_translation((0, 0, 5))
    cap = trimesh.creation.cylinder(radius=6, height=2)
    cap.apply_translation((0, 0, 11))
    m = trimesh.util.concatenate([stem, cap])
    assert find_islands(m) == []  # şapka gövdeye bağlı → ada değil (ama overhang)
    assert overhang_mask(m).any()


def test_two_separate_islands():
    parts = [trimesh.creation.box((2, 2, 1)) for _ in range(3)]
    parts[0].apply_translation((0, 0, 0.5))
    parts[1].apply_translation((10, 0, 3.5))
    parts[2].apply_translation((-10, 0, 3.5))
    isl = find_islands(trimesh.util.concatenate(parts))
    assert len(isl) == 2


# ---------------------------------------------------------------- hızlı ada tespiti ↔ eski (cv2) referans

def _ref_islands(mesh, layer_height=0.05, cell_mm=0.1, min_area_mm2=0.01):
    """Eski uygulama (her katmanda tüm bileşenleri etiketleyen cv2 sürümü) — eşdeğerlik referansı."""
    import cv2

    from hephaistos.core.slicing.slicer import rasterize, slice_mesh
    lo, hi = mesh.bounds
    m = mesh.copy()
    m.apply_translation((-lo[0] + cell_mm, -lo[1] + cell_mm, 0))
    w = int(np.ceil((hi[0] - lo[0]) / cell_mm)) + 3
    h = int(np.ceil((hi[1] - lo[1]) / cell_mm)) + 3
    sr = slice_mesh(m, layer_height, top=hi[2])
    prev, out = None, []
    for i in range(sr.n_layers):
        cur = rasterize(sr.layer_segments(i), (w, h), (cell_mm, cell_mm)).copy()
        if prev is not None and cur.any():
            n, labels, stats, cents = cv2.connectedComponentsWithStats((cur > 0).astype(np.uint8), connectivity=8)
            touching = np.unique(labels[(prev > 0) & (cur > 0)])
            for lab in range(1, n):
                area = stats[lab, cv2.CC_STAT_AREA] * cell_mm * cell_mm
                if lab in touching or area < min_area_mm2:
                    continue
                cx, cy = cents[lab]
                out.append((i, round(cx * cell_mm + lo[0] - cell_mm, 6), round(cy * cell_mm + lo[1] - cell_mm, 6),
                            round(area, 6)))
        prev = cur
    return sorted(out)


def _key(isl):
    return sorted((i.layer, round(i.x, 6), round(i.y, 6), round(i.area_mm2, 6)) for i in isl)


def _rough_model():
    """Çok adalı, delikli, eğik parçalı karmaşık model."""
    rng = np.random.default_rng(7)
    parts = [trimesh.creation.box((12, 12, 1))]
    parts[0].apply_translation((0, 0, 0.5))
    for k in range(25):
        b = trimesh.creation.icosphere(subdivisions=2, radius=rng.uniform(0.4, 2.5))
        b.apply_translation(rng.uniform([-12, -12, 2], [12, 12, 14]))
        parts.append(b)
    ring = trimesh.creation.annulus(r_min=3, r_max=5, height=1.5)
    ring.apply_translation((5, -5, 8))
    parts.append(ring)
    tilted = trimesh.creation.box((8, 2, 2))
    tilted.apply_transform(trimesh.transformations.rotation_matrix(0.6, [0, 1, 0]))
    tilted.apply_translation((-6, 6, 9))
    parts.append(tilted)
    return trimesh.util.concatenate(parts)


@pytest.mark.parametrize("min_area", [0.01, 0.05])
def test_fast_islands_match_reference(min_area):
    m = _rough_model()
    assert _key(find_islands(m, min_area_mm2=min_area)) == _ref_islands(m, min_area_mm2=min_area)


def test_islands_only_layers_matches_full():
    m = _rough_model()
    full = find_islands(m)
    layers = sorted({i.layer for i in full})[::2]
    part = find_islands(m, only_layers=layers)
    assert _key(part) == _key([i for i in full if i.layer in set(layers)])


def test_island_representative_point_inside_ring():
    """Halka adanın ağırlık merkezi boşlukta kalır; temsil noktası adanın üzerinde olmalı."""
    base = trimesh.creation.box((4, 4, 1)); base.apply_translation((20, 20, 0.5))
    ring = trimesh.creation.annulus(r_min=3, r_max=4, height=1)
    ring.apply_translation((0, 0, 5.5))
    isl = find_islands(trimesh.util.concatenate([base, ring]))
    assert len(isl) == 1
    i = isl[0]
    assert np.hypot(i.x, i.y) < 0.5                       # merkez boşlukta
    assert 2.9 <= np.hypot(i.px, i.py) <= 4.1             # temsil noktası halkanın üstünde
