"""Baskı günlüğü: dışa aktarma kaydı, sonuç/not, bozuk dosya."""
import os
import time

import pytest
import trimesh

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.app import main_window as MW  # noqa: E402
from hephaistos.app.journal_dialog import NOTE_COL, RESULT_COL, JournalDialog  # noqa: E402
from hephaistos.core import journal  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(app):
    w = MW.MainWindow(use_3d=False)
    w.scene.add("k", trimesh.creation.box((10, 10, 1)))
    w._history_changed()
    w.slice_view.load(block=True)
    yield w
    w.dirty = False
    w.close()


def export(win, app, path):
    sv, t0 = win.slice_view, time.time()
    sv.export_async(sv.export_jobs(path))
    while sv._export_busy and time.time() - t0 < 60:
        app.processEvents()
        time.sleep(0.01)
    assert sv.last_exported == [str(path)], win.hint.text()


def test_export_is_logged_and_result_is_kept(win, app, tmp_path):
    export(win, app, tmp_path / "a.goo")
    (e,) = journal.load()
    assert e["file"].endswith("a.goo") and e["layers"] == 20 and e["exposure_s"] == win.resin["exposure_s"]
    assert e["ml"] == pytest.approx(0.1, abs=0.01) and e["seconds"] > 0 and e["result"] == ""
    d = JournalDialog()
    d.table.item(0, NOTE_COL).setText("ince detay iyi")
    export(win, app, tmp_path / "a.goo")                     # sonuç girilmedi: aynı satır, not kalır
    (e2,) = journal.load()
    assert e2["id"] == e["id"] and e2["note"] == "ince detay iyi"
    d.table.cellWidget(0, RESULT_COL).setCurrentIndex(1)     # pencere açıkken gelen kayıt ezilmez
    export(win, app, tmp_path / "a.goo")                     # sonucu girilmiş baskı korunur, yeni satır açılır
    a, b = journal.load()
    assert a["result"] == "ok" and a["note"] == "ince detay iyi" and b["result"] == ""
    assert JournalDialog().table.rowCount() == 2


def test_only_printer_files_are_logged(win, app, tmp_path):
    export(win, app, tmp_path / "a.zip")
    assert journal.load() == []


def test_calibration_export_is_logged(win, tmp_path, monkeypatch):
    from hephaistos.core import calibration as C
    from hephaistos.core.slicing.export_goo import export_goo
    m = win.scene.plate_mesh(0)
    monkeypatch.setattr(C, "export_ladder", lambda p, pr, rs, _ex: (export_goo(m, p, pr, rs), []))
    win.export_ladder(tmp_path / "merdiven", block=True)
    assert [e["project"] for e in journal.load()] == ["Pozlama merdiveni"]


def test_broken_journal_is_set_aside(win, app, tmp_path):
    journal.path().parent.mkdir(parents=True, exist_ok=True)
    journal.path().write_text("{bozuk", "utf-8")
    export(win, app, tmp_path / "a.goo")
    assert len(journal.load()) == 1
    (old,) = journal.path().parent.glob("print_journal.bozuk-*.json")
    assert old.read_text("utf-8") == "{bozuk"


def test_unwritable_journal_does_not_fail_export(win, app, tmp_path):
    journal.path().mkdir(parents=True)                       # dosya yerine klasör: okunamaz/yazılamaz
    export(win, app, tmp_path / "a.goo")
    assert "günlüğüne yazılamadı" in win.hint.text() and (tmp_path / "a.goo").exists()
