"""Destek elle düzenleme (12.11): temas noktası ekle/sil, kaldırma korunur, nesneyle birlikte taşınır."""
import os

import numpy as np
import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.app.main_window import MainWindow  # noqa: E402
from hephaistos.core import transform as T  # noqa: E402
from hephaistos.core.commands import SetMatrices  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _t_model(tmp_path):
    stem = trimesh.creation.box((4, 4, 10))
    stem.apply_translation((0, 0, 5))
    top = trimesh.creation.box((16, 4, 2))
    top.apply_translation((0, 0, 11))
    p = tmp_path / "t.stl"
    trimesh.util.concatenate([stem, top]).export(p)
    return p


def test_support_manual_edit(app, tmp_path):
    w = MainWindow(use_3d=False)
    w.load_paths([_t_model(tmp_path)])
    o = w.scene.objects[0]
    w.on_tool("support")
    sp = w.support_panel
    assert not sp.edit_btn.isEnabled()
    sp.run()
    assert sp.edit_btn.isEnabled() and o.anchors is not None
    n0 = len(o.anchors)
    # yerel temas noktaları dünyaya çevrilince modelin üzerinde olmalı (yüzeye uzaklık ~0)
    wa = sp.world_anchors(o)
    d = np.abs(trimesh.proximity.signed_distance(o.world_mesh(), wa.points))
    assert d.max() < 0.05
    lo, hi = T._bounds(o)
    target = np.array([(lo[0] + hi[0]) / 2 + 1.0, (lo[1] + hi[1]) / 2 + 1.5, lo[2] + 10.0])  # kanat altı
    assert sp.add_point(target) == n0 + 1
    assert T._bounds(o)[0][2] == pytest.approx(5.0, abs=1e-6)          # kaldırma korunur
    assert sp.remove_point(sp.world_anchors(o).points[0], radius=0.01) == n0
    w.undo()
    assert len(o.anchors) == n0 + 1
    before = sp.world_anchors(o).points.copy()
    w.history.push(SetMatrices([o], [T.translate(o, (5, 0, 0))], "taşı"))
    assert np.allclose(sp.world_anchors(o).points, before + [5, 0, 0])  # nesneyle birlikte taşınır
    w.history.push(SetMatrices([o], [T.rotate(o, "z", 90)], "döndür"))
    sp.sync()
    assert o.anchors is None and not sp.edit_btn.isEnabled()           # döndürme düzenlemeyi geçersiz kılar
    w.undo()
    assert o.anchors is not None
    w.close()
