# Kesme bağlantıları (CatPin + PrusaSlicer) Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hephaistos'un düzlemsel kesme aracına altıgen/kare ve konik pim, parçaya bağlı geçme pim (plug), kırlangıçkuyruğu ray ve kesik yüz boşluğu eklemek.

**Architecture:** Tüm geometri `core/cut.py` içinde kalır. Yeni bağlantılar mevcut `cut()` akışına `connector` dalları olarak eklenir. Erkek çıkıntı "malzeme taşıma" ile üretilir: `peg = şekil ∩ pos` A parçasından alınır, B'ye eklenir, A'dan toleranslı şekil çıkarılır. `CutPanel` yalnız yeni alanları `CutSettings`'e geçirir.

**Tech Stack:** Python, trimesh, manifold3d (`Manifold.cylinder`, `CrossSection`, `extrude`), shapely, PySide6, pytest.

**Spec:** `docs/superpowers/specs/2026-11-29-kes-uygunluk-taslak.md` (K-A, ilk kesme tasarımı) ve bu belgedeki "Karşılaştırma" bölümü. Kaynaklar: CatPin ürün sayfası, SSS, 80.lv yazısı ve PrusaSlicer kaynak dosyaları `CutConnector.hpp` ile `CutUtils.cpp` (yalnız fikir alındı, AGPL kod kopyalanmaz).

## Karşılaştırma (CatPin + PrusaSlicer → Hephaistos)

| Özellik | CatPin | PrusaSlicer | Hephaistos bugün | Bu planda |
|---|---|---|---|---|
| Düz kesim + eğim | ✓ | ✓ | ✓ `cut.plane` | — |
| Ayrı pim (dowel) | ✓ | ✓ Dowel | ✓ `connector="pin"` | — |
| Parçaya bağlı pim + yuva | ✓ pin/socket | ✓ Plug | ✗ | **Task 2** |
| Konik pim | ✓ trapez | ✓ Frustum | ✗ | **Task 1** |
| Altıgen/kare kesit (dönmez) | ✗ | ✓ (+üçgen) | ✗ | **Task 1** |
| Kırlangıçkuyruğu | ✗ | ✓ Groove | ✗ | **Task 3** |
| Kesik yüz boşluğu (Cut Gap) | ✓ | ✗ | ✗ | **Task 4** |
| Tolerans yalnız yuvaya | ✓ Clearance | ✓ radius/height tol | ✓ | — |
| Kesimde birden çok pim | ✓ (5'e kadar) | ✓ | ✓ otomatik 1–4 | — |
| İki kesim tek işlemde | ✓ | ✗ | parça seçilip yeniden kesilebiliyor | gereksiz |
| Geçmeli (snap) pim | ✗ | ✓ Snap | ✗ | Faz 2 (reçinede kırılabilir, önce deneme baskısı) |
| Elle pim yeri / ek pim | ✓ | ✓ | ✗ | Faz 2 |
| Eğri / elle çizilen kesim | ✓ | ✗ | ✗ | Faz 2 (ayrı plan) |
| Çokgen kesim (göz, ağız) | ✓ | ✗ | ✗ | Faz 2 (ayrı plan) |
| Taslak kesimler (yıkıcı olmayan) | ✓ | — | önizleme + tek geri-al | gereksiz |
| Tüm parçaları dışa aktar | ✓ | ✓ | sahne dışa aktarımı | — |

## Global Constraints

- Mevcut çağrılar bozulmaz: `connector` değerleri `"none"` ve `"pin"` aynı davranışı korur, yeni alanların varsayılanları bugünkü sonucu değiştirmez.
- Testler: `.venv/Scripts/python.exe -m pytest tests/test_cut.py tests/test_stage1_fixes.py -q` her task sonunda geçer. Son task'ta tüm takım geçer.
- Ölçüler mm, açılar derece. Arayüz metinleri Türkçe.
- Her parça `is_watertight` olmalı.
- Commit'ler yerelde yapılır, push yok (`🏰 300-Projects/Hephaistos/Kurallar.md`).

## Review Focus

- **Geçmeli parçanın yatırılması:** Çıkıntı taşıyan parça kesik yüzü aşağı bakacak şekilde yatırılırsa çıkıntı plakaya gömülür. Kullanıcı bu parçanın kesik yüzü yukarı bakarak basılmasını bekler. Bunun testi Task 2'de.
- **İnce kesit:** Ray ya da yuva, kesit kenarına yaklaşırsa dış yüzeyi deler. Bu durumda pimde olduğu gibi açık bir `ValueError` beklenir. Testi Task 3'te.
- **Altıgen yuvanın düz kenar boşluğu:** Tolerans çevrel yarıçapa eklenirse düz kenarlardaki boşluk `tol·cos(π/6)` kadar kalır, yani istenenden az olur. Kullanıcı ise düz kenarda tam `tol` boşluk bekler. Testi Task 1'de.
- **Boşluk + geçme pim birlikte:** `cut_gap > 0` iken çıkıntının boyu `gap` kadar uzamazsa pim yuvaya kısa gelir. Testi Task 4'te.
- **Kapalı olmayan model:** `_manifold_or_repair` zaten onarıyor. Yeni boolean'lar onarılmış manifold üzerinde çalışmalı. Yeni test yok, mevcut halka testi (`test_stage1_fixes`) bunu kapsıyor.

---

### Task 1: Pim kesiti (altıgen, kare) ve konik pim

**Files:**
- Modify: `hephaistos/core/cut.py` (`CutSettings`, `_cyl` yerine `_prism`, `cut` pim dalı)
- Test: `tests/test_cut.py`

**Interfaces:**
- Produces: `CutSettings.pin_shape: str = "circle"` (`circle | hex | square`), `CutSettings.taper: float = 1.0` (uç yarıçapı / kesit düzlemindeki yarıçap; 1.0 düz, <1 konik).
- Produces: `_prism(center, normal, radius, length, shape="circle", taper=1.0)`. Kesit düzleminde (center) yarıçapı `radius`, iki ucunda `radius·taper` olan, normal boyunca simetrik bir manifold döndürür. `shape` segment sayısını belirler: circle=32, hex=6, square=4.
- Produces: `_hole_radius(r, tol, shape) -> float = r + tol / cos(π/n)`. Daire için n=32 (≈ r+tol). Düz kenarlarda boşluk tam `tol` olur.

- [ ] **Step 1: Failing testleri yaz**

```python
def test_hex_pin_volume_and_flat_clearance():
    c = _cyl()
    r = cut(c, CutSettings(axis="z", offset=30.0, pin_shape="hex", max_pins=1))
    pin = r.pins[0]
    area = 3 * np.sqrt(3) / 2 * 1.5 ** 2
    assert pin.volume == pytest.approx(area * 7.8, rel=0.02)
    from hephaistos.core.cut import _hole_radius
    assert _hole_radius(1.5, 0.15, "hex") * np.cos(np.pi / 6) == pytest.approx(1.5 * np.cos(np.pi / 6) + 0.15)

def test_tapered_dowel_is_narrow_at_tips():
    r = cut(_cyl(), CutSettings(axis="z", offset=30.0, taper=0.7, max_pins=1, lay_flat=False))
    pin = r.pins[0]
    tip = pin.section(plane_origin=pin.bounds[1] - [0, 0, 0.05], plane_normal=[0, 0, 1])
    assert tip.to_2D()[0].area < np.pi * 1.5 ** 2 * 0.7 ** 2 * 1.1
    assert pin.is_watertight
```

- [ ] **Step 2: Çalıştır, FAIL gör**

Run: `.venv/Scripts/python.exe -m pytest tests/test_cut.py -k "hex or tapered" -v`
Expected: FAIL (`unexpected keyword argument 'pin_shape'`)

- [ ] **Step 3: Uygula**

`_prism`, simetrik konik için iki yarım kesik koniden oluşur: `Manifold.cylinder(L/2, r, r·taper, n)` ve onun Z'de aynalanmışı birleştirilir, sonra `align_vectors` ile normale döndürülür (bugünkü `_cyl` gibi). Yuva için `_prism(p, n, _hole_radius(...), 2*(pin_depth+tol), shape, taper)`, pim için `_prism(p, n, pin_d/2, 2*pin_depth-0.2, shape, taper)` kullanılır. Yuvanın koniği pimle aynı açıda olur, çünkü `taper` oranı aynı kalır. `_cyl` silinir, tek çağıranı `cut` (grep ile doğrulandı).

- [ ] **Step 4: Test et**

Run: `.venv/Scripts/python.exe -m pytest tests/test_cut.py tests/test_stage1_fixes.py -q`
Expected: tümü PASS

- [ ] **Step 5: Commit**

```bash
git add hephaistos/core/cut.py tests/test_cut.py
git commit -m "feat(cut): altıgen/kare ve konik pim; düz kenarda tam tolerans"
```

### Task 2: Parçaya bağlı geçme pim (plug)

**Files:**
- Modify: `hephaistos/core/cut.py`
- Test: `tests/test_cut.py`

**Interfaces:**
- Consumes: `_prism`, `_hole_radius` (Task 1).
- Produces: `connector="plug"`, `CutSettings.plug_side: str = "b"`. Çıkıntı `"b"` (normalin karşı tarafı, `parts[1]`) ya da `"a"` (`parts[0]`) parçada olur. `CutResult.pins` boş kalır.
- Produces: yardımcı `_move_material(src, dst, shape, clearance_shape) -> (src, dst)`. `peg = shape ∩ src_orijinal`, `dst += peg`, `src -= clearance_shape`. Task 3 de bunu kullanır.

- [ ] **Step 1: Failing testleri yaz**

```python
def test_plug_moves_peg_to_b_and_keeps_volume():
    c = _cyl()
    r = cut(c, CutSettings(axis="z", offset=30.0, connector="plug", max_pins=1, lay_flat=False))
    a, b = r.parts
    assert not r.pins and a.is_watertight and b.is_watertight
    assert b.bounds[1][2] == pytest.approx(30.0 + 4.0, abs=0.05)       # çıkıntı a'ya 4 mm girer
    clearance = np.pi * (1.65 ** 2 * 4.15 - 1.5 ** 2 * 4.0)
    assert a.volume + b.volume == pytest.approx(c.volume - clearance, rel=0.01)

def test_plug_part_is_laid_with_cut_face_up():
    r = cut(_cyl(), CutSettings(axis="z", offset=30.0, connector="plug", max_pins=1))
    b = r.parts[1]
    assert b.bounds[0][2] == pytest.approx(0.0, abs=1e-6)
    top = b.section(plane_origin=[0, 0, b.bounds[1][2] - 0.05], plane_normal=[0, 0, 1])
    assert top.to_2D()[0].area < 10                                       # en üstte yalnız pim kesiti var
```

- [ ] **Step 2: Çalıştır, FAIL gör**

Run: `.venv/Scripts/python.exe -m pytest tests/test_cut.py -k plug -v`
Expected: FAIL (pim üretiliyor ya da `parts[1]` çıkıntısız)

- [ ] **Step 3: Uygula**

Pim noktaları için `pin_points` aynen kullanılır. Her nokta için `_move_material` çağrılır. Şekil, çıkıntının kesit düzleminden A tarafına `pin_depth` uzanan yarısıdır (`_prism` sonrası düzlemin A tarafına kırpılır, `split_by_plane` ile). Boşluk şekli ise aynı yarının `_hole_radius` ile ve `pin_depth+tol` derinlikle olanıdır. `plug_side="a"` ise kaynak ve hedef yer değiştirir, şekil B tarafına bakar. `lay_flat`: çıkıntı taşıyan parça `_lay_flat(part, ±n yerine ∓n)` ile kesik yüz yukarı bakacak şekilde yatırılır. Diğer parça bugünkü gibi yatırılır.

- [ ] **Step 4: Test et**

Run: `.venv/Scripts/python.exe -m pytest tests/test_cut.py tests/test_stage1_fixes.py -q`
Expected: tümü PASS

- [ ] **Step 5: Commit**

```bash
git add hephaistos/core/cut.py tests/test_cut.py
git commit -m "feat(cut): parçaya bağlı geçme pim (plug); çıkıntılı parça kesik yüz yukarı yatar"
```

### Task 3: Kırlangıçkuyruğu ray

**Files:**
- Modify: `hephaistos/core/cut.py`
- Test: `tests/test_cut.py`

**Interfaces:**
- Consumes: `_move_material`, `plug_side`, yatırma kuralı (Task 2).
- Produces: `connector="dovetail"`, `CutSettings.dovetail_width: float = 6.0` (kesit düzlemindeki dar taban), `dovetail_depth: float = 3.0`, `dovetail_angle: float = 15.0` (kanatların normale göre açısı). Tolerans mevcut `tolerance` alanından gelir.
- Produces: `_dovetail_shape(mesh, n, o, width, depth, angle, grow=0.0) -> Manifold`. `grow`, boşluk şekli için kesitin her kenarına eklenen tolerans payıdır.

- [ ] **Step 1: Failing testleri yaz**

```python
def test_dovetail_rail_spans_section_and_is_watertight():
    box = trimesh.creation.box((60, 20, 40)); box.apply_translation((100, 60, 20))
    r = cut(box, CutSettings(axis="z", offset=20.0, connector="dovetail", lay_flat=False))
    a, b = r.parts
    assert a.is_watertight and b.is_watertight and not r.pins
    assert b.bounds[1][2] == pytest.approx(23.0, abs=0.05)
    assert b.extents[0] == pytest.approx(60.0, abs=0.05)                  # ray uzun eksende, dışarı taşmaz
    top = b.section(plane_origin=[0, 0, 22.9], plane_normal=[0, 0, 1]).to_2D()[0]
    assert top.bounds[3] - top.bounds[1] > 6.0                            # uçta tabandan geniş

def test_dovetail_too_wide_for_section_raises():
    box = trimesh.creation.box((60, 5, 40))
    with pytest.raises(ValueError, match="kırlangıç"):
        cut(box, CutSettings(axis="z", offset=0.0, connector="dovetail", dovetail_width=6.0))
```

- [ ] **Step 2: Çalıştır, FAIL gör**

Run: `.venv/Scripts/python.exe -m pytest tests/test_cut.py -k dovetail -v`
Expected: FAIL

- [ ] **Step 3: Uygula**

Kesit `mesh.section(...).to_2D()` ile alınır ve en büyük poligon seçilir. Rayın yönü `minimum_rotated_rectangle`'ın uzun kenarıdır, merkezi poligonun ağırlık merkezidir. Rayın 2B kesiti, düzleme dik bir yamuktur. Tabanı `width`, tepesi `width + 2·depth·tan(angle)`, yüksekliği `depth` olur. Bu kesit, uzun kenar boyunca kesitin çapı kadar `extrude` edilir. Sonra `to_3d` ve normalle dünya koordinatına taşınır. Taşma `∩ src` ile kendiliğinden kırpılır. Ön kontrol: `poly.buffer(-(width/2 + depth·tan(angle) + tolerance))` boşsa `ValueError("Kesit kırlangıç ray için fazla dar …")` atılır.

- [ ] **Step 4: Test et**

Run: `.venv/Scripts/python.exe -m pytest tests/test_cut.py tests/test_stage1_fixes.py -q`
Expected: tümü PASS

- [ ] **Step 5: Commit**

```bash
git add hephaistos/core/cut.py tests/test_cut.py
git commit -m "feat(cut): kırlangıçkuyruğu ray bağlantısı"
```

### Task 4: Kesik yüz boşluğu

**Files:**
- Modify: `hephaistos/core/cut.py`
- Test: `tests/test_cut.py`

**Interfaces:**
- Produces: `CutSettings.cut_gap: float = 0.0`. A yüzü `off + gap/2`, B yüzü `off − gap/2` olur. Yuvalar, çıkıntılar ve pimler orta düzleme göre `gap/2` kadar uzar.

- [ ] **Step 1: Failing testleri yaz**

```python
def test_cut_gap_removes_slab():
    c = _cyl()
    r = cut(c, CutSettings(axis="z", offset=30.0, connector="none", cut_gap=1.0, lay_flat=False))
    a, b = r.parts
    assert a.bounds[0][2] == pytest.approx(30.5, abs=1e-3) and b.bounds[1][2] == pytest.approx(29.5, abs=1e-3)

def test_cut_gap_lengthens_plug():
    r = cut(_cyl(), CutSettings(axis="z", offset=30.0, connector="plug", cut_gap=1.0, max_pins=1, lay_flat=False))
    assert r.parts[1].bounds[1][2] == pytest.approx(30.5 + 4.0, abs=0.05)
```

- [ ] **Step 2: Çalıştır, FAIL gör**

Run: `.venv/Scripts/python.exe -m pytest tests/test_cut.py -k gap -v`
Expected: FAIL

- [ ] **Step 3: Uygula**

`pos` kesimi `split_by_plane(n, off + gap/2)` ile, `neg` kesimi ayrı bir `split_by_plane(n, off − gap/2)` ile yapılır. Pim, plug ve ray şekillerinin merkezi orta düzlemde kalır. Boyları `gap` kadar artar: B tarafına bağlı çıkıntı `gap + pin_depth` boyunda olur. Ayrı pimde boy `2·pin_depth − 0.2 + gap` olur.

- [ ] **Step 4: Test et**

Run: `.venv/Scripts/python.exe -m pytest tests/test_cut.py tests/test_stage1_fixes.py -q`
Expected: tümü PASS

- [ ] **Step 5: Commit**

```bash
git add hephaistos/core/cut.py tests/test_cut.py
git commit -m "feat(cut): kesik yüz boşluğu"
```

### Task 5: Kes panelinde yeni alanlar + belgeler

**Files:**
- Modify: `hephaistos/app/modeling_panels.py:219-388` (`CutPanel`)
- Modify: `docs/KULLANIM.md`, `docs/DEVLOG.md`, `docs/04-rakip-ozellik-boslugu.md` (#3 satırına bu plana işaretçi)
- Test: `tests/test_cut.py::test_cut_panel_replaces_object_in_one_undo_step` + yeni panel testi

**Interfaces:**
- Consumes: Task 1–4'teki tüm `CutSettings` alanları.

- [ ] **Step 1: Failing testi yaz**

```python
def test_cut_panel_plug_hex_makes_no_pin_objects(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from hephaistos.app.main_window import MainWindow
    p = tmp_path / "c.stl"; trimesh.creation.cylinder(radius=10, height=40).export(p)
    w = MainWindow(use_3d=False); w.load_paths([p]); w.on_tool("cut")
    cp = w.cut_panel
    next(b for b in cp.connector.buttons() if b.property("conn") == "plug").setChecked(True)
    cp.pin_shape.setCurrentIndex(cp.pin_shape.findData("hex"))
    s = cp.settings()
    assert (s.connector, s.pin_shape, s.cut_gap) == ("plug", "hex", 0.0)
    new = cp.run()
    assert len(new) == 2 and not any("pim" in o.name for o in w.scene.objects)
```

- [ ] **Step 2: Çalıştır, FAIL gör**

Run: `.venv/Scripts/python.exe -m pytest tests/test_cut.py -k panel -v`
Expected: FAIL (`AttributeError: pin_shape`)

- [ ] **Step 3: Uygula**

Bağlantı radyoları `Yok | Pim | Geçme | Kırlangıç` olur (`conn`: none/pin/plug/dovetail). Eklenecek alanlar:
- `pin_shape` QComboBox (Daire/Altıgen/Kare, data circle/hex/square)
- `taper` `_spin(0.5, 1.0, 1.0, 2, "")` ("Koniklik")
- `cut_gap` `_spin(0.0, 2.0, 0.0, 2, " mm")` ("Yüz boşluğu")
- kırlangıç için `dovetail_width`, `dovetail_depth`, `dovetail_angle`

Kırlangıç alanları yalnız Kırlangıç seçiliyken görünür, pim alanları yalnız Pim ve Geçme seçiliyken görünür (`setVisible`). Bilgi metni bağlantıya göre değişir: Geçme için "Çıkıntılı parça kesik yüzü yukarı bakacak şekilde yatırılır." `run()` içindeki mesaj plug ve kırlangıçta pim sayısını yazmaz. KULLANIM.md'deki Kes bölümüne yeni seçenekler, DEVLOG'a tek kayıt eklenir.

- [ ] **Step 4: Tüm takımı çalıştır**

Run: `.venv/Scripts/python.exe -m pytest -q`
Expected: tümü PASS (önceki toplam 382 + yeni testler)

- [ ] **Step 5: Commit**

```bash
git add hephaistos/app/modeling_panels.py tests/test_cut.py docs/KULLANIM.md docs/DEVLOG.md docs/04-rakip-ozellik-boslugu.md
git commit -m "feat(cut): Kes panelinde pim şekli, geçme, kırlangıç ve yüz boşluğu"
```

---

## Faz 2 (ayrı plan, bu planın kapsamı dışında)

1. **Snap pim:** PrusaSlicer'daki gibi yarık ve uçta şişkinlik. Reçine kırılgan olduğu için önce bir deneme baskısı gerekiyor.
2. **Elle pim yeri:** Ölçüm panelindeki `surface_hit` tıklamasıyla `CutSettings.pin_points_override` alanını doldurmak.
3. **Eğri ve polyline kesim:** Kesim yüzeyi ekstrüde edilmiş bir katı olur, parçalar boolean fark ve kesişimle elde edilir. Bağlantılar her parçada yerel normale göre yerleştirilir.
4. **Çokgen kesim:** Yüzey üzerinde çizilen kapalı bir eğri normali boyunca ekstrüde edilip çıkarılır.
