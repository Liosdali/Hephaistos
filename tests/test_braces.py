"""Çapraz bağlantılar (19.16, 04 #8): uzun dikey çubuklar zikzak çaprazla bağlanır."""
import numpy as np
import pytest
import trimesh

from hephaistos.core.supports import presets as P
from hephaistos.core.supports.base import SupportSettings, auto_support
from hephaistos.core.supports.geometry import BarSettings


def _slab():
    s = trimesh.creation.box((30, 20, 2))
    s.apply_translation((50, 50, 1))
    return s


def test_braces_on_long_bars_only():
    s = SupportSettings(z_lift=20.0)
    s.bars = BarSettings(braces=True)
    m, res = auto_support(_slab(), s)
    br = res.structure.braces
    assert 0 < len(br) < len(res.structure.bars)                       # seyrek, kafes duvarı değil
    for p0, p1 in br:
        v = p1 - p0
        assert abs(v[2] - np.linalg.norm(v[:2])) < 1e-6                 # 45°
        assert 5.0 - 1e-6 <= np.linalg.norm(v[:2]) <= 10.0 + 1e-6
        assert max(p0[2], p1[2]) < m.bounds[0][2]                       # modelin altında
    assert not res.islands
    off = SupportSettings(z_lift=20.0)
    assert auto_support(_slab(), off)[1].structure.braces == []
    short = SupportSettings(z_lift=5.0)
    short.bars = BarSettings(braces=True)
    assert auto_support(_slab(), short)[1].structure.braces == []      # < 10 mm gövde: bağlanmaz


def test_heavy_preset_enables_braces():
    assert P.to_settings(P.get("heavy")).bars.braces and not P.to_settings(P.get("tango")).bars.braces


def test_lattice_connects_short_bars_densely():
    br = SupportSettings(z_lift=5.0)
    br.bars = BarSettings(braces=True)
    assert auto_support(_slab(), br)[1].structure.braces == []         # çapraz: kısa gövde bağlanmaz
    lat = SupportSettings(z_lift=5.0)
    lat.bars = BarSettings(lattice=True)
    m, res = auto_support(_slab(), lat)
    segs = res.structure.braces
    assert len(segs) > len(res.structure.bars)                         # sık ızgara
    for p0, p1 in segs:
        v = p1 - p0
        assert abs(v[2]) < 1e-6 or abs(v[2] - np.linalg.norm(v[:2])) < 1e-6   # yatay bağ ya da 45° zikzak
        assert np.linalg.norm(v[:2]) <= 6.0 + 1e-6
        assert max(p0[2], p1[2]) < m.bounds[0][2]
    assert not res.islands
    assert res.structure.mesh() is not None
    tall = SupportSettings(z_lift=20.0)
    tall.bars = BarSettings(lattice=True)
    tall_segs = auto_support(_slab(), tall)[1].structure.braces
    assert any(abs((q - p)[2]) > 1e-6 for p, q in tall_segs)          # uzun gövdede zikzak


def test_lattice_and_crease_survive_user_save(tmp_path, monkeypatch):
    monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path))
    P.save_user(dict(P.get("tango"), id="u_lat", name="Kafes", lattice=True, creases=False,
                     critical_spacing_factor=0.6))
    d = P.get("u_lat")
    assert d["lattice"] is True and d["creases"] is False and d["critical_spacing_factor"] == 0.6
    s = P.to_settings(d)
    assert s.bars.lattice and not s.anchors.creases and s.anchors.critical_spacing_factor == 0.6


def test_feet_connectors_minimal_and_grid():
    from hephaistos.core.supports.base import BaseSettings, feet_connectors
    xy = np.array([[0, 0], [5, 0], [10, 0], [0, 5], [5, 5], [10, 5], [40, 40]], float)
    mst = feet_connectors(xy, BaseSettings(kind="none", feet_connect="minimal"), z=0.3)
    grid = feet_connectors(xy, BaseSettings(kind="none", feet_connect="grid"), z=0.3)
    assert len(mst) == 5                                    # 6 yakın ayak → 5 kenarlı ağaç; uzak ayak (>12 mm) ayrı
    assert len(grid) > len(mst)
    for p0, p1 in mst + grid:
        assert p0[2] == p1[2] == 0.3 and np.linalg.norm(p1 - p0) <= 12.0
    assert feet_connectors(xy, BaseSettings(kind="projected", feet_connect="grid"), z=0.3) == []  # taban varken yok
    line = feet_connectors(xy[:3], BaseSettings(kind="none", feet_connect="grid"), z=0.3)
    assert len(line) == 2                                   # aynı doğrudaki ayaklar: zincir


def test_auto_support_adds_feet_rails_without_base():
    s = SupportSettings(z_lift=5.0)
    s.base = P.to_settings(dict(P.get("tango"), base_kind="none", feet_connect="minimal")).base
    m, res = auto_support(_slab(), s)
    rails = [b for b in res.structure.braces if abs(b[0][2] - 0.3) < 1e-9 and abs(b[1][2] - 0.3) < 1e-9]
    assert len(rails) >= len([b for b in res.structure.bars if not b.on_model]) - 1 - 2   # neredeyse bağlı ağaç
    assert res.base is None and not res.islands
    with pytest.raises(ValueError):
        P.validate(dict(P.get("tango"), feet_connect="spider"))
