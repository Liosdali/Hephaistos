# Döner tabla + görünüm küpü (B) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 3B görünümde serbest (trackball) döndürmeyi, Z'si hep yukarıda kalan döner tabla + tıklanabilir görünüm küpüyle değiştirmek.

**Architecture:** Kamera matematiği GUI'den bağımsız saf bir sınıfta (`camera_rig.Turntable`); `Viewport` Qt fare olaylarını bu sınıfa verir ve VTK'nin kendi kamera hareketini kapatır (`vtkInteractorStyleUser`), seçme/tıklama gözlemcileri olduğu gibi kalır. Küp, tema renkleriyle QPainter ile çizilen bir Qt kaplaması (`view_cube.ViewCube`).

**Tech Stack:** Python 3.12, numpy, PySide6, PyVista 0.49 / pyvistaqt 0.14 (VTK).

**Spec:** `docs/superpowers/specs/2026-11-28-dondurme-b-design.md`

## Global Constraints
- Z hep yukarı; eğim −89°…+89°; Shift ile 15° adım; geçiş ~0.35 s.
- Görünüm yönleri `Viewport.view()` içindeki mevcut `dirs` ile birebir aynı (1/7 ön, 2 alt, 4 sol, 5 izometrik, 6 sağ, 8 üst, 9 arka).
- Küp etiketleri: ÜST, ALT, ÖN, ARKA, SAĞ, SOL. Renkler `theme.py` tokenları.
- Yeni bağımlılık yok.

## Review Focus
1. Sürükleme ile seçim çakışması: sol tıkla basma anında seçim (PyVista gözlemcisi) bugünkü gibi çalışmalı → elle düzenleme ve seçim testleri değişmeden geçmeli.
2. Dış kod kamerayı değiştirince (PyVista `reset_camera` vb.) bir sonraki sürükleme sıçramamalı → `Turntable.from_camera` her basışta.
3. Kutup: eğim sınırı aşılınca takla/ters dönme olmamalı → `orbit` testi ±89° sınırı.
4. Yön açısı sarması (359°→1°) geçişte uzun yoldan dönmemeli → `tween` en kısa yol testi.
5. Pencere boyutu değişince küp sağ üstte kalmalı → `Viewport.resizeEvent` küp konumu.

---

### Task 1: Saf döner tabla matematiği

**Files:** Create `hephaistos/app/camera_rig.py` · Test `tests/test_camera_rig.py`

**Interfaces — Produces:**
- `class Turntable(target: np.ndarray, az: float, el: float, dist: float)` (radyan)
- `Turntable.from_camera(position, focal) -> Turntable` (eğim sınırlanır)
- `Turntable.camera() -> tuple[np.ndarray, np.ndarray, tuple]` → (konum, odak, (0,0,1))
- `orbit(dx_px, dy_px, snap: bool = False) -> None` (0.0085 rad/piksel, prototiple aynı), `pan(dx_px, dy_px)`, `zoom(steps: float)` (uzaklık 25…1400 mm)
- `preset(name, center, dist) -> Turntable`; `tween(a, b, t) -> Turntable` (yönde en kısa yol, smoothstep çağıranda)
- Sabitler `EL_LIMIT = radians(89)`, `SNAP = radians(15)`, `DIRS` (viewport'tan taşınan yönler)

- [ ] Test: `from_camera` ↔ `camera()` gidiş-dönüş; `orbit` sonrası `up == (0,0,1)` ve eğim ±89°'yi aşmaz; `snap=True` açıları 15°'nin katı; `tween(az=350°, az=10°, 0.5)` ≈ 0°; `preset("top")` eğimi 89°; `pan` hedefi kamera düzleminde kaydırır (görüş yönüne dik).
- [ ] Çalıştır → FAIL; uygula; çalıştır → PASS.

### Task 2: Görünüm küpü kaplaması

**Files:** Create `hephaistos/app/view_cube.py` · Test `tests/test_view_cube.py`

**Interfaces — Produces:** `class ViewCube(QWidget)`, sinyal `face_clicked(str)` (yön adı: `front/back/left/right/top/bottom`), `set_orientation(az, el)`; saf yardımcı `visible_faces(az, el, size) -> list[(name, QPolygonF, depth)]` (arkadan öne sıralı, yalnızca kameraya bakan yüzler); `face_at(pos) -> str | None`.

- [ ] Test (offscreen Qt): izometrik yönde görünen yüzler {top, front, right}; üstten bakışta merkez noktası `top`; merkeze tıklama `face_clicked("top")` yayar; boş köşe `None`.
- [ ] FAIL → uygula (QPainter, tema renkleri, üzerine gelince vurgu) → PASS.

### Task 3: Viewport'a bağlama

**Files:** Modify `hephaistos/app/viewport.py` (kurucu, `view`, yeni fare olayları), `hephaistos/app/main_window.py` (`HINTS["default"]`) · Test `tests/test_viewport_turntable.py`

**Interfaces — Consumes:** Task 1 `Turntable`, Task 2 `ViewCube`.
**Produces:** `Viewport.view(name, animate=True)`, `Viewport.rig() -> Turntable`, `Viewport.set_pivot_at(display_xy) -> bool`.

- [ ] Kurucu: `add_camera_orientation_widget` yerine `ViewCube` + ⌂ düğmesi (sağ üst, `resizeEvent`'te konum); etkileşim stili `vtkInteractorStyleUser`.
- [ ] `mousePressEvent/MoveEvent/ReleaseEvent/wheelEvent/mouseDoubleClickEvent` geçersiz kılınır: sol → orbit (Shift → snap), orta/sağ → pan, tekerlek → zoom, çift tık → `set_pivot_at`; her olay ayrıca `super()`'e iletilir (seçim gözlemcileri için), tekerlek iletilmez.
- [ ] Geçiş: `QTimer` 16 ms, 350 ms, smoothstep; her karede `camera.position/focal_point/up` + `ResetCameraClippingRange` + küp yönü.
- [ ] Test (VTK offscreen açılabiliyorsa; açılamıyorsa `pytest.skip`): sürükleme sonrası kamera `up` ≈ (0,0,1); `view("top", animate=False)` sonra yön doğru; küp tıklaması kamerayı değiştirir.
- [ ] Tüm test takımı + selftest + gerçek parçayla elle duman testi (offscreen).
