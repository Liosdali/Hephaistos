import pytest

from hephaistos.core.formats.vxp import VxpProject
from tests.conftest import REF_DIR

DVA = REF_DIR / "D.va.vxp"
pytestmark = pytest.mark.skipif(not DVA.exists(), reason="D.va.vxp yok")


@pytest.fixture(scope="module")
def dva():
    with VxpProject(DVA) as p:
        yield p


def test_settings(dva):
    assert dva.machine["PrinterType"] == "ELEGOO Saturn 3 Ultra"
    assert dva.machine["ResolutionX"] == pytest.approx(11520)
    assert dva.machine["PixelY"] == pytest.approx(24)
    assert dva.resin["layerthickness"] == pytest.approx(0.05)
    assert dva.resin["bottomLayerCount"] == 2


def test_parts_and_supports(dva):
    assert len(dva.parts) == 19
    p = dva.parts[0]
    assert p.hollowed
    assert len(p.mesh.faces) > 1000
    assert p.mesh.volume > 0
    assert p.supports is not None and p.supports.bounds[0][2] == pytest.approx(0, abs=1e-3)
    # model desteklerin üstünde (Z kaldırma)
    assert p.mesh.bounds[0][2] > p.supports.bounds[0][2]


def test_plates_match_goo_count(dva):
    plates = dva.plates()
    assert len(plates) == 3  # Meka-D.va_1/2/3.goo
    for cell in plates:
        m = dva.plate_mesh(cell, supports=True)
        lo, hi = m.bounds
        assert lo[0] > -1 and lo[1] > -1
        assert hi[0] < 218.88 + 1 and hi[1] < 122.88 + 1
