import numpy as np
import trimesh

from hephaistos.core.analysis import find_islands
from hephaistos.core.supports.geometry import BarSettings, build_bars
from hephaistos.core.supports.points import Anchors, generate_anchors
from hephaistos.core.supports.tree import TreeSettings, build_tree


def lifted(m, z=10.0):
    m = m.copy()
    m.apply_translation((0, 0, z - m.bounds[0][2]))
    return m


def test_tree_merges_and_reduces_feet():
    box = lifted(trimesh.creation.box((16, 16, 2)), 15)
    st = build_bars(box, generate_anchors(box))
    tree, rest = build_tree(box, st)
    assert len(tree.tips) == len(st.bars)
    assert tree.n_feet < len(st.bars) / 2
    comb = trimesh.util.concatenate([box, tree.mesh()])
    assert find_islands(comb) == []


def test_branches_respect_angle():
    box = lifted(trimesh.creation.box((16, 16, 2)), 15)
    tree, _ = build_tree(box, build_bars(box, generate_anchors(box)), TreeSettings(branch_angle=35))
    for top, bot, _, _ in tree.segments:
        d = top - bot
        if np.linalg.norm(d) > 1e-6:
            ang = np.degrees(np.arccos(d[2] / np.linalg.norm(d)))
            assert ang <= 35 + 1e-3


def test_tree_avoids_model_below():
    top = lifted(trimesh.creation.box((30, 6, 1)), 20)
    block = trimesh.creation.box((6, 6, 10))
    block.apply_translation((0, 0, 5))
    m = trimesh.util.concatenate([top, block])
    a = Anchors(np.array([[-12, 0, 20.0], [12, 0, 20.0]]), np.array([[0, 0, -1.0]] * 2), np.array([2, 2]))
    tree, _ = build_tree(m, build_bars(m, a))
    pts, _ = trimesh.sample.sample_surface(tree.mesh(), 3000, seed=0)
    assert block.contains(pts).mean() < 0.01


def test_weight_increases_radius():
    box = lifted(trimesh.creation.box((12, 12, 2)), 20)
    tree, _ = build_tree(box, build_bars(box, generate_anchors(box)))
    radii = [rb for _, _, _, rb in tree.segments]
    assert max(radii) > BarSettings().body_width / 2


def test_auto_support_tree_style():
    from hephaistos.core.supports.base import SupportSettings, auto_support
    s = trimesh.creation.icosphere(subdivisions=4, radius=8)
    model, bar_res = auto_support(s)
    model2, tree_res = auto_support(s, SupportSettings(style="tree"))
    assert tree_res.tree is not None and tree_res.tree.n_feet < len(bar_res.structure.bars)
    comb = trimesh.util.concatenate([model2, tree_res.mesh()])
    assert find_islands(comb, min_area_mm2=0.05) == []
    assert tree_res.base is not None


def test_knee_bars_join_tree():
    from hephaistos.core.supports.geometry import Bar
    from hephaistos.core.supports.geometry import SupportStructure
    shelf = trimesh.creation.box((4, 4, 1))
    shelf.apply_translation((0, 0, 20))
    st = SupportStructure(settings=BarSettings())
    st.bars.append(Bar(np.array([0, 0, 19.5]), np.array([0, 0, 18.0]), np.array([5, 0, 0.0]), False, knee=np.array([5, 0, 14.0])))
    st.bars.append(Bar(np.array([1, 0, 19.5]), np.array([1, 0, 18.0]), np.array([1, 0, 0.0]), False))
    tree, rest = build_tree(shelf, st)
    assert len(rest.bars) == 0 and len(tree.tips) == 2
    assert any(np.allclose(seg[1], [5, 0, 14.0]) for seg in tree.segments)  # eğik dal korunur
    assert tree.n_feet <= 2
