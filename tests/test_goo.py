import numpy as np
import pytest

from hephaistos.core.formats import goo
from tests.conftest import goo_files


def test_header_small(small_goo):
    g = goo.GooFile.read(small_goo)
    s = goo.summary(g)
    assert s["version"] == "V3.0"
    assert s["printer_name"] == "ELEGOO Saturn 3 Ultra"
    assert (g.width, g.height) == (11520, 5120)
    assert s["y_mirror"] is True
    assert len(g.layers) == s["total_layers"]


def test_all_layers_decode(small_goo):
    g = goo.GooFile.read(small_goo)
    for layer in g.layers:
        assert layer.data[0] == 0x55
        assert goo.checksum_ok(layer.data)
        bm = layer.bitmap(g.width, g.height)
        assert bm.shape == (5120, 11520)
    assert g.layer_bitmap(0).any()


def test_reencode_matches_tango(small_goo):
    """Tango katmanı çöz → bizim kodlayıcıyla kodla → aynı baytlar."""
    g = goo.GooFile.read(small_goo)
    for i in (0, len(g.layers) // 2, len(g.layers) - 1):
        bm = g.layer_bitmap(i)
        assert goo.encode_layer(bm) == g.layers[i].data


def test_encode_decode_grey_and_long_runs():
    rng = np.random.default_rng(0)
    bm = np.zeros((300, 400), np.uint8)
    bm[10:200, 20:390] = 255
    bm[50:60, :] = rng.integers(1, 255, size=(10, 400), dtype=np.uint8)
    bm[250:, :] = 128
    data = goo.encode_layer(bm)
    assert goo.checksum_ok(data)
    assert np.array_equal(goo.decode_layer(data, 400, 300), bm)


def test_full_black_layer_roundtrip():
    bm = np.zeros((5120, 11520), np.uint8)
    data = goo.encode_layer(bm)
    assert len(data) < 16
    assert np.array_equal(goo.decode_layer(data, 11520, 5120), bm)


def test_preview_roundtrip(small_goo):
    g = goo.GooFile.read(small_goo, layers=False)
    rgb = goo.preview_to_rgb(g.big_preview, goo.BIG_PREVIEW)
    assert rgb.shape == (290, 290, 3)
    assert goo.rgb_to_preview(rgb) == g.big_preview


@pytest.mark.slow
@pytest.mark.parametrize("path", goo_files(), ids=lambda p: p.name)
def test_file_roundtrip_bytes(path):
    """Her referans .goo: oku → yaz → bayt bayt aynı."""
    raw = path.read_bytes()
    assert goo.GooFile.from_bytes(raw).to_bytes() == raw
