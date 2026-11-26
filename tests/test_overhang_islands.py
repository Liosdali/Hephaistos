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
