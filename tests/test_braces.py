"""Çapraz bağlantılar (19.16, 04 #8): uzun dikey çubuklar zikzak çaprazla bağlanır."""
import numpy as np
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
