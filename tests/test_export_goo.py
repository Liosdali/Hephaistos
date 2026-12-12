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


def test_xy_compensate_outer_and_hole_independent():
    from hephaistos.core.slicing.export_goo import xy_compensate
    px = (0.02, 0.02)
    bm = np.zeros((200, 200), np.uint8)
    bm[50:150, 50:150] = 255                      # 2 mm kare
    bm[90:110, 90:110] = 0                        # 0.4 mm delik
    grow = xy_compensate(bm, 0.1, 0.0, px)        # dış +5 px, delik aynı
    assert grow[45, 100] == 255 and grow[40, 100] == 0
    assert (grow[90:110, 90:110] == 0).all() and grow[88, 100] == 255
    hole = xy_compensate(bm, 0.0, 0.1, px)        # delik +5 px, dış aynı
    assert hole[86, 100] == 0 and hole[50, 100] == 255 and hole[49, 100] == 0
    both = xy_compensate(bm, -0.1, 0.1, px)       # fazla kürlenme telafisi: parça küçülür, delik büyür
    assert both[52, 100] == 0 and both[60, 100] == 255 and both[86, 100] == 0
    assert xy_compensate(bm, 0.005, 0.0, px) is bm  # 1 pikselden küçük → değişmez


def test_xy_compensate_keeps_antialiased_edges():
    from hephaistos.core.slicing.export_goo import xy_compensate
    bm = np.zeros((100, 100), np.uint8)
    bm[20:80, 20:80] = 255
    bm[19, 20:80] = 128                           # gri kenar
    out = xy_compensate(bm, 0.04, 0.0, (0.02, 0.02))
    assert out[17, 50] == 128 and out[18, 50] == 255  # gri kenar 2 px dışarı taşındı


def test_xy_compensation_in_export(tmp_path):
    ring = trimesh.creation.annulus(r_min=2, r_max=5, height=1)
    ring.apply_translation((50, 40, 0.5))
    export_goo(ring, tmp_path / "a.goo")
    r = profiles.resin()
    r.data["xy_compensation"] = {"outer_mm": -0.1, "hole_mm": 0.1}
    export_goo(ring, tmp_path / "b.goo", resin=r)
    a, b = goo.GooFile.read(tmp_path / "a.goo"), goo.GooFile.read(tmp_path / "b.goo")
    na, nb = (a.layer_bitmap(10) > 0).sum(), (b.layer_bitmap(10) > 0).sum()
    # alan π(R²−r²)=66 mm²; −0.1 dış, +0.1 delik → π((4.9²)−(2.1²))=61.6 mm² (≈ %6.7 az)
    assert 0.90 < nb / na < 0.96


def test_shrinkage_scaled():
    from hephaistos.core.slicing.export_goo import shrinkage_scaled
    box = trimesh.creation.box((10, 20, 5))
    box.apply_translation((50, 40, 2.5))
    r = profiles.resin()
    assert shrinkage_scaled(box, r) is None                    # ayar yok → dokunma
    r.data["shrinkage_pct"] = {"x": 1.0, "y": 0.0, "z": 2.0}
    m = shrinkage_scaled(box, r)
    ext = m.bounds[1] - m.bounds[0]
    assert ext == pytest.approx([10 / 0.99, 20, 5 / 0.98])
    assert m.bounds[0][2] == pytest.approx(0)                  # taban plakada
    assert m.bounds.mean(axis=0)[:2] == pytest.approx([50, 40])  # XY merkez yerinde
    assert box.bounds[1][0] == pytest.approx(55)               # özgün mesh değişmedi


def test_shrinkage_in_export_reslices(tmp_path):
    box = trimesh.creation.box((10, 10, 2))
    box.apply_translation((50, 40, 1))
    r = profiles.resin()
    r.data["shrinkage_pct"] = {"z": 5.0}
    stale = slice_mesh(box, r["layer_thickness_mm"])           # önizleme dilimi (ölçeksiz)
    g = export_goo(box, tmp_path / "s.goo", resin=r, slice_result=stale)
    assert len(goo.GooFile.read(tmp_path / "s.goo").layers) == 42  # 2/0.95 mm → 42 katman, 40 değil
    assert g.params["total_layers"] == 42


def _mushroom(cap_h: float) -> trimesh.Trimesh:
    stem = trimesh.creation.box((2, 2, 4))          # sap kapağın üstüne çıkar → kapaktan sonra da katman var
    stem.apply_translation((50, 40, 2))
    cap = trimesh.creation.box((10, 10, cap_h))
    cap.apply_translation((50, 40, 2 + cap_h / 2))
    return trimesh.util.concatenate([stem, cap])


@pytest.mark.parametrize("threads", [1, 3])
def test_z_bleed_drops_first_layers_of_overhang(tmp_path, threads):
    m = _mushroom(2.0)                              # kapak alt yüzeyi z=2 → katman 40
    export_goo(m, tmp_path / "a.goo", threads=threads)
    r = profiles.resin()
    r.data["z_bleed"] = {"depth_mm": 0.1}           # 0.05 mm katman → 2 katman
    export_goo(m, tmp_path / "b.goo", resin=r, threads=threads)
    a, b = goo.GooFile.read(tmp_path / "a.goo"), goo.GooFile.read(tmp_path / "b.goo")
    cnt = lambda g, i: int((g.layer_bitmap(i) > 0).sum())
    stem = cnt(a, 30)
    assert cnt(b, 40) == cnt(b, 41) == stem         # kapağın ilk 2 katmanı yalnız sap kadar
    assert cnt(b, 42) == cnt(a, 42) > stem * 10      # sonra tam kapak
    assert all(cnt(a, i) == cnt(b, i) for i in (0, 10, 39, 60))


def test_z_bleed_keeps_thin_overhang(tmp_path):
    m = _mushroom(0.1)                              # 2 katmanlık ince kanat: sızmayla dolmaz → dokunma
    r = profiles.resin()
    r.data["z_bleed"] = {"depth_mm": 0.1}
    export_goo(m, tmp_path / "a.goo")
    export_goo(m, tmp_path / "b.goo", resin=r)
    a, b = goo.GooFile.read(tmp_path / "a.goo"), goo.GooFile.read(tmp_path / "b.goo")
    assert all((a.layer_bitmap(i) == b.layer_bitmap(i)).all() for i in range(len(a.layers)))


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


def test_pixel_dim_keeps_walls_full():
    from hephaistos.core.slicing.export_goo import _offset_kernel, pixel_dim
    bm = np.zeros((100, 100), np.uint8)
    bm[10:90, 10:90] = 255
    out = pixel_dim(bm, 25, _offset_kernel(0.2, (0.02, 0.02)))     # duvar 10 px
    assert out[50, 50] == 191 and out[12, 50] == 255 and out[5, 50] == 0
    thin = np.zeros((100, 100), np.uint8)
    thin[40:50, 10:90] = 255                                          # duvardan ince: hiç karartılmaz
    assert (pixel_dim(thin, 25, _offset_kernel(0.2, (0.02, 0.02))) == thin).all()


def test_pixel_dimming_in_export_skips_bottom(tmp_path):
    box = trimesh.creation.box((10, 10, 2))
    box.apply_translation((50, 40, 1))
    r = profiles.resin()
    r.data["pixel_dimming"] = {"pct": 20, "wall_mm": 0.5}
    export_goo(box, tmp_path / "d.goo", resin=r)
    g = goo.GooFile.read(tmp_path / "d.goo")
    top, bottom = g.layer_bitmap(30), g.layer_bitmap(0)
    assert top.max() == 255 and (top == 204).sum() > 0.6 * (top > 0).sum()   # iç %20 karartılmış
    assert set(np.unique(bottom)) <= {0, 255}                               # alt katman tam güç


def test_light_mask_factor_and_export(tmp_path):
    from hephaistos.core.slicing.export_goo import apply_light_mask, light_mask_factor
    f = light_mask_factor({"points_x": 2, "points_y": 2, "values": [1.0, 0.8, 0.8, 0.8]}, (40, 20))
    assert f.shape == (20, 40) and f[0, 0] == round(0.8 * 256) and f[-1, -1] == 256   # güçlü köşe kısılır
    bm = np.full((20, 40), 255, np.uint8)
    out = apply_light_mask(bm, f)
    assert out[0, 0] == 204 and out[-1, -1] == 255
    with pytest.raises(ValueError):
        light_mask_factor({"points_x": 2, "points_y": 2, "values": [1, 0, 1, 1]}, (4, 4))
    p = profiles.printer()
    p.data["light_mask"] = {"points_x": 2, "points_y": 1, "values": [1.0, 1.0]}   # 2×1: düz, değişmez
    with pytest.raises(ValueError):
        profiles.validate(dict(p.data), "printers")                             # 2×2'den küçük ızgara
    p.data["light_mask"] = {"points_x": 2, "points_y": 2, "values": [0.5, 1.0, 0.5, 1.0]}  # sağ yarı 2× güçlü
    profiles.validate(dict(p.data), "printers")
    box = trimesh.creation.box((10, 10, 2))
    box.apply_translation((50, 40, 1))
    box.apply_translation((120, 0, 0))                                          # plakanın sağ yarısına (güçlü)
    export_goo(box, tmp_path / "m.goo", printer=p)
    g = goo.GooFile.read(tmp_path / "m.goo")
    lay = g.layer_bitmap(20)
    f = light_mask_factor(p.data["light_mask"], p.resolution)
    on = lay > 0
    expect = ((255 * f[on].astype(np.uint32)) >> 8).astype(np.uint8)
    assert np.abs(lay[on].astype(int) - expect.astype(int)).max() <= 1 and lay[on].max() < 255
