import numpy as np
import trimesh

from hephaistos.core.supports.raycast import caster


def _ref_first(mesh, org, dirs):
    d = np.full(len(org), np.inf)
    locs, ri, _ = mesh.ray.intersects_location(org, dirs, multiple_hits=False)
    if len(ri):
        np.minimum.at(d, ri, np.linalg.norm(locs - org[ri], axis=1))
    return d


def _mesh():
    m = trimesh.creation.icosphere(subdivisions=3, radius=10)
    shelf = trimesh.creation.box((30, 30, 1))
    shelf.apply_translation((0, 0, -15))
    return trimesh.util.concatenate([m, shelf])


def test_first_hit_matches_trimesh():
    m = _mesh()
    rng = np.random.default_rng(1)
    org = rng.uniform(-14, 14, (400, 3))
    dirs = rng.normal(size=(400, 3))
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    ref = _ref_first(m, org, dirs)
    got = caster(m).first_hit(org, dirs, max_dist=np.inf)
    both = np.isfinite(ref) & np.isfinite(got)
    assert (np.isfinite(ref) == np.isfinite(got)).mean() > 0.99
    assert np.allclose(ref[both], got[both], atol=1e-6)


def test_first_hit_max_dist_caps():
    m = _mesh()
    org = np.array([[0, 0, 20.0], [0, 0, 20.0]])
    dirs = np.array([[0, 0, -1.0], [0, 0, -1.0]])
    got = caster(m).first_hit(org, dirs, max_dist=np.array([5.0, 12.0]))
    assert np.isinf(got[0]) and abs(got[1] - 10.0) < 0.05


def test_down_hit_z_matches_trimesh():
    m = _mesh()
    rng = np.random.default_rng(2)
    pts = np.c_[rng.uniform(-16, 16, (500, 2)), rng.uniform(-20, 20, 500)]
    down = np.tile([0, 0, -1.0], (len(pts), 1))
    ref = pts[:, 2] - _ref_first(m, pts, down)
    got = caster(m).down_hit_z(pts)
    assert (np.isfinite(ref) == np.isfinite(got)).mean() > 0.99
    both = np.isfinite(ref) & np.isfinite(got)
    assert np.allclose(ref[both], got[both], atol=1e-6)


def test_caster_cached_and_invalidated():
    m = _mesh()
    assert caster(m) is caster(m)
    c = caster(m)
    m.apply_translation((0, 0, 1))
    assert caster(m) is not c


def test_rays_from_outside_and_axis_parallel_and_parallel_path():
    m = trimesh.creation.icosphere(subdivisions=4, radius=10)
    rng = np.random.default_rng(3)
    n = 6000                                        # > paralel eşik: iş parçacıklı yol da sınanır
    org = rng.uniform(-40, 40, (n, 3))
    dirs = -org + rng.normal(scale=6, size=(n, 3))  # çoğu küreye doğru
    dirs[:300] = [0, 0, -1.0]                       # eksen paralel
    dirs[300:600] = [1.0, 0, 0]
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    ref = _ref_first(m, org, dirs)
    got = caster(m).first_hit(org, dirs)
    assert (np.isfinite(ref) == np.isfinite(got)).mean() > 0.995
    both = np.isfinite(ref) & np.isfinite(got)
    assert both.sum() > 1000 and np.allclose(ref[both], got[both], atol=1e-6)


def test_flat_mesh_has_valid_grid():
    plate = trimesh.Trimesh([[0, 0, 0], [10, 0, 0], [0, 10, 0], [10, 10, 0]], [[0, 1, 2], [1, 3, 2]])
    got = caster(plate).down_hit_z(np.array([[2.0, 2.0, 5.0], [20.0, 2.0, 5.0], [8.0, 8.0, -1.0]]))
    assert got[0] == 0.0 and np.isneginf(got[1]) and np.isneginf(got[2])


def test_closest_point_matches_trimesh():
    m = _mesh()
    rng = np.random.default_rng(5)
    pts = np.vstack([m.sample(200) + rng.normal(scale=0.3, size=(200, 3)),   # yüzeye yakın (tıklama)
                     rng.uniform(-14, 14, (100, 3))])                        # içte/uzakta
    ref, dref, _ = trimesh.proximity.closest_point(m, pts)
    c = caster(m)
    for p, r, dr in zip(pts, ref, dref):
        q, f = c.closest_point(p, m.triangles)
        assert abs(np.linalg.norm(q - p) - dr) < 1e-9


def test_cache_shared_by_equal_content():
    m = _mesh()
    assert caster(m) is caster(m.copy())        # world_mesh() her çağrıda yeni nesne: önbellek paylaşılır
