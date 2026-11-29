"""Tek tık hazırla (19.5, onaylı tasarım A): çekirdek işlem hattı, iptal, tek geri-al komutu."""
import threading

import numpy as np
import pytest
import trimesh

from hephaistos.core import prepare as PR
from hephaistos.core.commands import SetObjectStates, SetPlacements, UndoStack
from hephaistos.core.scene import SceneObject

VOL = (218.88, 122.88, 260.0)


def _t(name="t", x=100.0):
    stem = trimesh.creation.box((4, 4, 10)); stem.apply_translation((0, 0, 5))
    top = trimesh.creation.box((16, 4, 2)); top.apply_translation((0, 0, 11))
    m = trimesh.util.concatenate([stem, top])
    return SceneObject(name, m, np.array(trimesh.transformations.translation_matrix((x, 60, 0))))


def test_pipeline_runs_steps_in_order_and_supports_end_in_volume():
    objs = [_t("a", 60), _t("b", 61)]                   # üst üste binmiş iki model
    before = [o.matrix.copy() for o in objs]
    events = []
    s = PR.PrepareSettings(orient=False)                # yönlendirme bu testte şekli bozmasın
    res = PR.run(objs, [], VOL, 1, 0, s, progress=lambda *e: events.append(e))
    order = [st for st, state, _ in events if state in ("done", "skip")]
    assert order == ["repair", "orient", "hollow", "arrange", "support"]
    assert [e[1] for e in events if e[0] == "orient"] == ["skip"]
    assert len(res.states) == 2 and res.plate_count == 1
    assert all(st["supports"] is not None and st["anchors"] is not None for st in res.states)
    assert PR.within_volume(res.states, VOL)
    lo = [trimesh.transform_points(st["mesh"].vertices, st["matrix"]).min(0) for st in res.states]
    assert all(l[2] == pytest.approx(5.0, abs=1e-6) for l in lo)            # Tango betiği: 5 mm Z kaldırma
    xa = [trimesh.transform_points(st["mesh"].vertices, st["matrix"])[:, 0] for st in res.states]
    assert xa[0].max() + 2 * PR.BASE_MARGIN <= xa[1].min() or xa[1].max() + 2 * PR.BASE_MARGIN <= xa[0].min()
    assert all(np.allclose(o.matrix, b) and o.supports is None for o, b in zip(objs, before))  # sahne değişmedi
    assert set(res.notes) == {"repair", "arrange", "support"} and "çubuk" in res.notes["support"]


def test_cancel_raises_and_leaves_objects_untouched():
    o = _t()
    ev = threading.Event(); ev.set()
    with pytest.raises(PR.Cancelled):
        PR.run([o], [], VOL, 1, 0, PR.PrepareSettings(), cancel=ev)
    assert o.supports is None


def test_set_object_states_is_one_undo_step():
    o = _t()
    res = PR.run([o], [], VOL, 1, 0, PR.PrepareSettings(orient=False, repair=False))
    h = UndoStack()
    old_m = o.matrix.copy()
    h.push(SetObjectStates([o], res.states))
    assert o.supports is not None and h.history() == ["tek tık hazırla"]
    h.undo()
    assert o.supports is None and o.anchors is None and np.allclose(o.matrix, old_m)
    h.redo()
    assert o.supports is not None


def test_set_placements_carries_supports():
    o = _t()
    res = PR.run([o], [], VOL, 1, 0, PR.PrepareSettings(orient=False, repair=False, arrange=False))
    SetObjectStates([o], res.states).do()
    sb = o.supports.bounds.copy()
    m = trimesh.transformations.translation_matrix((10, 0, 0)) @ o.matrix
    cmd = SetPlacements([o], [m], [1])
    cmd.do()
    assert np.allclose(o.supports.bounds, sb + [10, 0, 0]) and o.plate == 1     # destek nesneyle taşındı
    cmd.undo()
    assert np.allclose(o.supports.bounds, sb) and o.plate == 0
    rot = trimesh.transformations.rotation_matrix(np.pi / 2, (0, 0, 1)) @ o.matrix
    SetPlacements([o], [rot], [0]).do()
    assert o.supports is None and o.anchors is None                              # döndürme desteği kaldırır


def test_settings_roundtrip_and_sanitize():
    s = PR.PrepareSettings(hollow=True, wall=2.5, support_preset="tree", scope="plate")
    assert PR.PrepareSettings.from_dict(s.to_dict()) == s
    bad = PR.PrepareSettings.from_dict({"wall": 99, "scope": "her yer", "repair": "evet", "hollow": 1})
    assert bad.wall == 6.0 and bad.scope == "selected" and bad.repair is True and bad.hollow is False
    assert PR.PrepareSettings.from_dict({"wall": 3}).wall == 3.0
