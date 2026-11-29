"""Otomatik ayar önerileri (19.14)."""
import os

import trimesh

from hephaistos.core import profiles
from hephaistos.core.suggest import suggestions


def _texts(s):
    return " | ".join(t for _, t in s)


def test_verified_profile_and_normal_part_gives_no_suggestions():
    assert suggestions([400.0] * 100, profiles.resin()) == []


def test_rules_fire():
    r = profiles.resin("elegoo_abs_like_3")
    d = dict(r.data, exposure_s=4.0, transition_layers=0, bottom_layers=2)
    s = suggestions([10.0] + [2000.0] * 600, profiles.Resin(d))
    t = _texts(s)
    assert "aralığının dışında" in t and "doğrulanmadı" in t and "geçiş katmanı" in t
    assert "temas alanı küçük (10 mm²)" in t and "Boşalt" in t
    assert {lvl for lvl, _ in s} == {"uyarı", "öneri"}


def test_shown_in_slicing_tab(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hephaistos.app.main_window import MainWindow
    p = tmp_path / "b.stl"
    trimesh.creation.box((10, 10, 3)).export(p)
    w = MainWindow(use_3d=False)
    w.resin = profiles.resin("siraya_fast")
    w.load_paths([p])
    w._module_changed(1)
    assert "Pozlama merdiveni" in w.slice_view.warnings.text()
