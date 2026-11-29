# Çoklu plaka Y2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Plakaları 3B'de yan yana göstermek (etkin plaka odakta), içe aktarılan modelleri mevcutları oynatmadan otomatik yerleştirmek, çok plakayı `_plakaN` adlarıyla dışa aktarmak.

**Architecture:** Yerleştirme saf fonksiyon (`core/arrange.place_new`). Viewport plaka ötelemesini kendi içinde tutar (nesneler VTK aktör konumuyla ötelenir; tıklanan noktalar etkin plakaya geri çevrilir). MainWindow görünüm eşitlemesini imzalı önbellekle yapar.

**Tech Stack:** Python 3.12, numpy, trimesh, PySide6, PyVista/pyvistaqt.

**Spec:** `docs/superpowers/specs/2026-11-28-coklu-plaka-y2-design.md`

## Global Constraints
- Plaka arası 30 mm (`PLATE_GAP`); öteleme `i·(W + PLATE_GAP)` yalnızca çizimde.
- Aralık 3 mm + taban payı 2.5 mm (`arrange` ile aynı); 90° deneme yalnızca desteksiz yeni modellerde.
- Dosya adı: çok dolu plakada `<ad>_plaka<i+1>.goo`.
- Geçiş 350 ms (B ile aynı); `0` tümünü çerçeveler.

## Review Focus
1. Destek elle düzenleme/ölçüm: etkin plaka 2 iken tıklanan nokta plaka koordinatına çevrilmeli (aksi hâlde nokta 250 mm kayık eklenir).
2. Başka plakadaki nesneye tıklama: önce plaka değişmeli, sonra seçim — liste yalnız etkin plakayı gösterir.
3. Proje açma / yazıcı değişimi / plaka ekleme: plaka sayısı görünümle eşit kalmalı.
4. İçe aktarmada mevcut destekli modeller yerinden ve desteklerinden olmamalı.
5. Çıkıntı görünümü aç/kapa ve seçim değişimi: yalnızca renk değişmeli, imza önbelleği bayatlamamalı.

---

### Task 1: `place_new` (core/arrange.py)
**Produces:** `place_new(new: list[SceneObject], existing: list[SceneObject], plate_count: int, active: int, volume, spacing=3.0, base_margin=2.5) -> tuple[list[Placement], int]` (yerleşimler, yeni plaka sayısı).
- [ ] Testler (`tests/test_arrange.py`): boş etkin plakada ortalanmış ve örtüşmesiz; dolu plakada mevcutlarla (taban paylı) örtüşme yok ve mevcut matrisler değişmez; sığmayan → boş/yeni plaka, plaka sayısı artar; diğer dolu plakadaki boşluk yeni plakadan önce kullanılır; 90° gerektiren uzun model döndürülerek sığar.
- [ ] FAIL → uygula (numpy ızgara taraması, 2 mm adım, önden-soldan ilk uyan) → PASS.

### Task 2: Viewport çoklu plaka
**Produces:** `PLATE_GAP`, `Viewport.plate_offset(i) -> float`, `set_plates(count, active)`, `set_active_plate(i, animate=True)`, `frame_all()`, `set_object(..., plate=0)`, `object_sig(oid)`, `set_selected(ids)` (soluk/etkin renk), `start_picking` (etkin plakaya çevrilmiş nokta; başka plaka → yok sayılır), `show_measure` (ötelemeli), `plate_clicked` geri çağrısı (sürüklemesiz sol tık zemin düzlemine).
- [ ] Testler (`tests/test_viewport_plates.py`, ekransız): 3 plaka çizilir; nesne plaka 2'de doğru ötelemeyle; etkin değişince kamera hedefi o plakanın ortası; seçilen nokta çevirisi; başka plakadaki nokta yok sayılır; zemin tıklaması `plate_clicked(i)`; `frame_all` tüm plakaları kapsar; soluk renkler.

### Task 3: MainWindow + dışa aktarma
- [ ] `_history_changed` → tüm görünür nesneler, imza önbelleği; `switch_plate` → `set_active_plate`; plaka sayısı değişimleri → `set_plates`; `_viewport_pick` başka plaka → önce geç; `0` kısayolu; `load_paths` → `place_new` (tek geri-al adımı, yeni plaka sekmeleri); `export_dialog` çok plakada hepsi, ikinci düğme "Yalnızca bu plaka…".
- [ ] Testler (`tests/test_app.py`): 5 kutu yükle → mevcutlar oynamaz, taşanlar yeni plakaya, tek geri-al; ikinci yüklemede ilk modeller yerinde; çok plakalı dışa aktarma dosya adları; başka plakadaki nesne seçimi plakayı değiştirir.
- [ ] Tüm takım + selftest + gerçek D.va ile ekransız uçtan uca.
