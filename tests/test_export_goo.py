import numpy as np
import pytest
import trimesh

from hephaistos.core import profiles
from hephaistos.core.formats import goo
from hephaistos.core.formats.vxp import VxpProject
from hephaistos.core.slicing.export_goo import export_goo, layer_exposures
from hephaistos.core.slicing.slicer import rasterize, slice_mesh
from tests.conftest import GOO_DIR, REF_DIR

DVA = REF_DIR / "D.va.vxp"
REF3 = GOO_DIR / "Meka-D.va_3.goo"
need_ref = pytest.mark.skipif(not (DVA.exists() and REF3.exists()), reason="referans dosyalar yok")


def test_transition_exposures_match_tango(small_goo):
    ref = goo.GooFile.read(small_goo)
    ours = layer_exposures(len(ref.layers), profiles.resin())
    assert ours[:12] == pytest.approx([l.params["exposure_time"] for l in ref.layers[:12]], abs=1e-4)


def test_export_small_box(tmp_path):
    box = trimesh.creation.box((10, 10, 2))
    box.apply_translation((50, 40, 1))
    out = tmp_path / "kutu.goo"
    g = export_goo(box, out)
    back = goo.GooFile.read(out)
    assert len(back.layers) == 40
    assert back.params["total_layers"] == 40
    assert goo.text(back.header["software_info"]) == "Hephaistos"
    assert back.params["total_volume"] == pytest.approx(200, rel=0.01)
    bm = back.layer_bitmap(20)
    assert (bm > 0).sum() * 0.019 * 0.024 == pytest.approx(100, rel=0.01)
    assert back.layers[0].params["z"] == pytest.approx(0.05)


@need_ref
@pytest.mark.slow
def test_dva_plate3_matches_tango(tmp_path):
    """Kendi .goo'muz ↔ Tango çıktısı: katman sayısı, katman parametreleri ve bitmap'ler."""
    with VxpProject(DVA) as p:
        m = p.plate_mesh((1, 0))
    out = tmp_path / "dva3.goo"
    export_goo(m, out)
    ours, ref = goo.GooFile.read(out), goo.GooFile.read(REF3)
    assert len(ours.layers) == len(ref.layers) == 769
    for a, b in zip(ours.layers, ref.layers):
        for k, v in b.params.items():
            assert float(a.params[k]) == pytest.approx(float(v), abs=1e-4), k
    for k in ("x_resolution", "y_resolution", "y_mirror", "layer_thickness", "bottom_layers", "transition_layers"):
        assert ours.params[k] == ref.params[k]
    for i in range(0, 769, 48):
        a, b = ours.layer_bitmap(i) > 0, ref.layer_bitmap(i) > 0
        assert (a & b).sum() / max(1, (a | b).sum()) > 0.999


@need_ref
@pytest.mark.slow
@pytest.mark.parametrize("k,cell", [(1, (0, 0)), (2, (0, 1)), (3, (1, 0))])
def test_dva_slices_match_tango(k, cell):
    ref = goo.GooFile.read(GOO_DIR / f"Meka-D.va_{k}.goo")
    with VxpProject(DVA) as p:
        sr = slice_mesh(p.plate_mesh(cell), 0.05)
    assert sr.n_layers == len(ref.layers)
    for i in np.linspace(0, sr.n_layers - 1, 8).astype(int):
        a = rasterize(sr.layer_segments(i), (11520, 5120), (0.019, 0.024)) > 0
        b = ref.layer_bitmap(i) > 0
        assert (a & b).sum() / max(1, (a | b).sum()) > 0.999


@pytest.mark.slow
def test_time_estimate_matches_all_tango_files():
    from hephaistos.core.slicing.export_goo import estimate_time
    from tests.conftest import goo_files
    files = goo_files()
    if not files:
        pytest.skip("referans yok")
    for p in files:
        g = goo.GooFile.read(p)
        est = estimate_time([l.params for l in g.layers], 2.5)
        assert est == pytest.approx(g.params["printing_time"], abs=1.5), p.name


def test_estimate_print_and_format():
    from hephaistos.core.slicing.export_goo import estimate_print, format_duration
    t = estimate_print(769, profiles.resin(), profiles.printer())
    assert t == pytest.approx(8469, abs=2)  # Meka-D.va_3 ile aynı katman sayısı ve profil
    assert format_duration(t) == "2 sa 21 dk"
    assert format_duration(90) == "2 dk"


def test_layer_analysis_and_adaptive_lift(tmp_path):
    from hephaistos.core.slicing.export_goo import analyze_layers
    rpt = analyze_layers([10, 10, 12, 400, 400, 20], 0.05)
    assert rpt["max_area_mm2"] == 400 and [w[0] for w in rpt["jumps"]] == [3]
    # ince sap + ani geniş tabla (mantar): sıçrama uyarısı ve yavaş kaldırma
    stem = trimesh.creation.box((3, 3, 2))
    stem.apply_translation((60, 50, 1))
    cap = trimesh.creation.box((40, 40, 1))
    cap.apply_translation((60, 50, 2.5))
    m = trimesh.util.concatenate([stem, cap])
    r = profiles.resin()
    r.data["adaptive_lift"] = {"enabled": True, "area_threshold_mm2": 1000, "slow_lift_speed": 40}
    g = export_goo(m, tmp_path / "mantar.goo", resin=r)
    assert g.report["jumps"] and g.report["jumps"][0][1] == pytest.approx(2.05, abs=0.06)
    back = goo.GooFile.read(tmp_path / "mantar.goo")
    assert back.params["per_layer_setting"] is True
    assert back.layers[-1].params["lift_speed"] == pytest.approx(40)
    assert back.layers[10].params["lift_speed"] == pytest.approx(90)  # sap katmanı normal


def test_elephant_foot_compensation(tmp_path):
    box = trimesh.creation.box((10, 10, 1))
    box.apply_translation((50, 40, 0.5))
    plain = export_goo(box, tmp_path / "a.goo")
    r = profiles.resin()
    r.data["elephant_foot"] = {"layers": 4, "pixels": 3}
    comp = export_goo(box, tmp_path / "b.goo", resin=r)
    a, b = goo.GooFile.read(tmp_path / "a.goo"), goo.GooFile.read(tmp_path / "b.goo")
    n0a, n0b = (a.layer_bitmap(0) > 0).sum(), (b.layer_bitmap(0) > 0).sum()
    assert n0b < n0a * 0.98                     # 3 px aşındırma: (526-6)(416-6)/(526·416) ≈ 0.974
    assert (a.layer_bitmap(10) > 0).sum() == (b.layer_bitmap(10) > 0).sum()  # üst katmanlar aynı


def test_resin_cost():
    from hephaistos.core.slicing.export_goo import resin_cost
    r = profiles.resin()
    assert resin_cost(10_000, r) == pytest.approx(10 * 1.3 / 1000 * 30.0)          # 10 ml, kg fiyatından
    r2 = profiles.Resin(dict(r.data, price_per_liter=40.0))
    assert resin_cost(10_000, r2) == pytest.approx(0.4)                            # litre fiyatı öncelikli


def test_goo_preview_is_rendered_3d(tmp_path):
    from hephaistos.core.preview import render_preview
    box = trimesh.creation.box((20, 20, 10))
    box.apply_translation((60, 40, 5))
    sup = trimesh.creation.cylinder(radius=1, height=3)
    sup.apply_translation((60, 40, 1.5))
    img = render_preview(box, sup)
    assert img.shape == (290, 290, 3)
    model_px = (np.abs(img.astype(int) - [154, 158, 240]).sum(axis=2) < 200) & (img[..., 2] > 120)
    assert model_px.sum() > 5000                                   # model görünür, lavanta tonlu
    shades = np.unique(img[model_px][:, 2] // 16)
    assert len(shades) >= 2                                        # en az iki farklı yüz gölgesi (3B)
    export_goo(box, tmp_path / "p.goo", preview_meshes=(box, None))
    g = goo.GooFile.read(tmp_path / "p.goo")
    big = goo.preview_to_rgb(g.big_preview, goo.BIG_PREVIEW)
    assert big.shape == (290, 290, 3) and (big.sum(axis=2) > 200).sum() > 5000
