"""Uzun işler (Yönlendir, Onar, Mesh azalt, Boşalt, Tuzak denetimi) arka planda: pencere donmaz, eski sonuç uygulanmaz."""
import os
import threading

import numpy as np
import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.app import main_window as MW  # noqa: E402
from hephaistos.core import orient as O  # noqa: E402
from hephaistos.core import repair as R  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(app):
    w = MW.MainWindow(use_3d=False)
    m = trimesh.creation.icosphere(subdivisions=3, radius=10)
    m.apply_translation((100, 60, 10))
    w.scene.add("küre", m)
    w._history_changed()
    w.background_jobs = True
    yield w
    w.wait_job()
    w.dirty = False
    w.close()


def slow(monkeypatch, module, name):
    """İşi kapıda bekletir: sürerken ne olduğu denetlenebilsin. Çalıştığı iş parçacığını da kaydeder."""
    real, gate, seen = getattr(module, name), threading.Event(), []

    def f(*a, **k):
        seen.append(threading.current_thread())
        assert gate.wait(30)
        return real(*a, **k)
    monkeypatch.setattr(module, name, f)
    return gate, seen


def test_repair_runs_off_the_ui_thread_as_one_step(win, monkeypatch):
    gate, seen = slow(monkeypatch, R, "repair")
    o, n = win.scene.objects[0], len(win.history.history())
    mesh = o.mesh
    win.repair_panel.run_repair()                       # hemen döner
    assert o.mesh is mesh and win._job is not None
    win.auto_orient()                                   # ikinci iş başlamaz, nedeni söylenir
    assert "Önce süren iş bitsin: Onar" in win.hint.text()
    gate.set()
    assert win.wait_job() and seen[0] is not threading.main_thread()
    assert win.history.history()[n:] == ["otomatik onar"] and win.repair_panel.last_report is not None
    win.undo()
    assert o.mesh is mesh


@pytest.mark.parametrize("change", ["taşındı", "silindi"])
def test_stale_result_is_not_applied(win, monkeypatch, change):
    gate, _ = slow(monkeypatch, O, "candidates")
    o, n = win.scene.objects[0], len(win.history.history())
    win.auto_orient()
    if change == "taşındı":
        o.matrix = trimesh.transformations.translation_matrix((5, 0, 0)) @ o.matrix
    else:
        win.scene.objects.remove(o)
    m = np.array(o.matrix)
    gate.set()
    assert win.wait_job()
    assert len(win.history.history()) == n and np.allclose(o.matrix, m)
    assert "bu arada değişti" in win.hint.text()


def test_hollow_and_trap_check_report_when_done(win):
    hp, o = win.hollow_panel, win.scene.objects[0]
    v0 = o.mesh.volume
    hp.auto_drain.setChecked(False)
    hp.run()
    assert win.wait_job() and o.mesh.volume < v0 and "Boşluk" in hp.info.text()
    hp.check()
    assert win.wait_job() and "1 kapalı tuzak" in hp.info.text()


def test_failed_job_leaves_scene_and_lets_next_one_run(win, monkeypatch):
    rp, o = win.repair_panel, win.scene.objects[0]
    mesh = o.mesh

    def boom(*_a, **_k):
        raise MemoryError()
    with monkeypatch.context() as mp:
        mp.setattr(R, "decimate", boom)
        rp.run_decimate()
        assert win.wait_job()
    assert o.mesh is mesh and "Mesh azalt yapılamadı: MemoryError" in win.hint.text()
    rp.run_decimate()
    assert win.wait_job() and len(o.mesh.faces) < len(mesh.faces) and "Üçgen" in rp.log.text()


def test_health_report_does_not_block_and_follows_selection(win, app, monkeypatch):
    from hephaistos.core import analysis
    gate, seen = slow(monkeypatch, analysis, "check")
    rp = win.repair_panel
    win.on_tool("repair")                               # panel hemen açılır
    assert "Denetleniyor" in rp.status.text() and rp.report.isHidden()
    ico = trimesh.creation.icosphere(subdivisions=2)
    win.scene.objects[0].mesh = trimesh.Trimesh(ico.vertices, ico.faces[1:], process=False)   # sürerken model değişti
    rp.sync()
    gate.set()
    for _ in range(500):
        app.processEvents()
        if rp._checking is None:
            break
        threading.Event().wait(0.01)
    assert rp.status.text() == "Onarım gerekiyor" and not rp.report.isHidden()                 # eski modelin raporu değil
    n = len(seen)
    rp.sync()
    assert len(seen) == n and threading.main_thread() not in seen                              # yinelenmez
