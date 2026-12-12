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


def test_clicks_are_queued_and_processed_in_background(app, tmp_path):
    """Elle düzenleme tıklamaları arayüzü dondurmaz: sıraya alınır; hesaplama sürerken birikenler tek hesaplamada
    birleşir (Aşama 1 Hata 5: her biri ayrı yeniden kurma + çizim pencereyi donduruyordu)."""
    w = MainWindow(use_3d=False)
    w.load_paths([_t_model(tmp_path)])
    o = w.scene.objects[0]
    w.on_tool("support")
    sp = w.support_panel
    sp.run()
    n0 = len(o.anchors)
    lo, hi = T._bounds(o)
    c = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2] + 10.0])
    sp.mode_add.setChecked(True)           # tasarım A: tıkla-ekle 'Nokta ekle' kipinde (varsayılan 'Seç')
    sp._picked(c + [5.0, 1.5, 0])          # üç hızlı tıklama: ikisi sırada bekler
    sp._picked(c + [-5.0, 1.5, 0])
    sp._picked(c + [6.5, -1.5, 0])
    assert sp._busy and len(sp._edits) == 2
    assert sp.wait(60) and not sp._edits
    assert len(o.anchors) == n0 + 3                                     # hiçbiri kaybolmadı
    assert w.history.history()[-2:] == ["temas noktası ekle", "temas noktası ekle (2 tık)"]
    for _ in range(2):
        w.undo()
    assert len(o.anchors) == n0                                         # ilk tık + biriken ikisi: iki adım
    w.close()


def test_array_line_adds_spaced_anchors_in_one_step(app, tmp_path):
    from PySide6.QtCore import Qt
    w = MainWindow(use_3d=False)
    w.load_paths([_t_model(tmp_path)])
    o = w.scene.objects[0]
    w.on_tool("support")
    sp = w.support_panel
    sp.run()
    n0 = len(o.anchors)
    lo, hi = T._bounds(o)
    c = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2] + 10.0])   # kanat altı
    sp.mode_add.setChecked(True)
    sp.array_shape.setCurrentIndex(sp.array_shape.findData("line"))
    sp._picked(c + [3.0, 1.5, 0])
    assert sp._add_key(Qt.Key_Escape, 0) and not sp._array   # Esc: yarım dizi iptal
    assert len(o.anchors) == n0
    sp._picked(c + [3.0, 1.5, 0])
    sp._picked(c + [7.0, 1.5, 0])                                      # 4 mm, aralık 2 → 3 nokta
    assert sp.wait(60)
    assert len(o.anchors) == n0 + 3
    assert w.history.history()[-1] == "dizi: temas noktası ekle (3)"
    w.undo()
    assert len(o.anchors) == n0                                         # tek geri-al adımı
    w.close()


def test_linked_copies_receive_manual_edit(app, tmp_path):
    from hephaistos.core.arrange import duplicate, linked_copies
    w = MainWindow(use_3d=False)
    w.load_paths([_t_model(tmp_path)])
    o = w.scene.objects[0]
    w.on_tool("support")
    sp = w.support_panel
    sp.run()
    from hephaistos.core.commands import AddObjects
    copy = duplicate(o, 1)[0]
    assert copy.anchors is o.anchors                                   # kopya düzenlenebilir kalır
    copy.matrix = T.translate(copy, (40, 0, 0))
    w.history.push(AddObjects(w.scene, [copy], "çoğalt"))
    assert [x for x, _ in linked_copies(o, w.scene.objects)] == [copy]
    n0 = len(o.anchors)
    sp.link_copies.setChecked(True)
    lo, hi = T._bounds(o)
    target = np.array([(lo[0] + hi[0]) / 2 + 1.0, (lo[1] + hi[1]) / 2 + 1.5, lo[2] + 10.0])
    assert sp.add_point(target) == n0 + 1
    assert len(copy.anchors) == n0 + 1 and copy.supports is not None
    shift = copy.world_bounds().mean(axis=0) - o.world_bounds().mean(axis=0)
    assert np.allclose(shift, [40, 0, 0], atol=1e-6)                   # aynı kaldırma, XY'de ötelenmiş
    assert np.allclose(copy.supports.bounds - o.supports.bounds, [[40, 0, 0], [40, 0, 0]], atol=1e-6)
    assert w.history.history()[-1].endswith("(+1 kopya)")
    w.undo()
    assert len(copy.anchors) == n0 and len(o.anchors) == n0            # tek geri-al adımı
    w.close()
