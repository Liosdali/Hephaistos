"""Tek tık hazırla (CHITUBOX ChituAction benzeri, onaylı tasarım A): Onar → Yönlendir → (Boşalt) → Diz →
Destek; ardından arayüz DİLİMLEME'ye geçer.

Nesnelerin KOPYALARI üzerinde çalışır (arka plan iş parçacığında güvenli, sahneye dokunmaz). Sonuç her nesne
için bir durum sözlüğüdür (commands.STATE_FIELDS) ve `SetObjectStates` ile tek geri-al adımı olarak uygulanır.
Durdurulursa (`cancel` olayı) `Cancelled` fırlatılır; sahne hiç değişmez.

Diz, Destek'ten önce çalışır: destekler dünya koordinatında tutulur ve dizerken yapılan döndürme onları
geçersiz kılar. Diz, destek tabanına yer bırakmak için 2.5 mm taban payıyla yerleştirir (arrange_plate ile aynı).

Kilitli nesne (19.12) yerinde kalır: yönlendirilmez, dizilmez, desteği silinip yeniden üretilmez; Diz'de engel
sayılır. Desteği varken boşaltılmaz (drenaj delikleri temas noktalarını bozabilir). Onarım (yerinde) uygulanır.
"""
from __future__ import annotations

import threading
import time
from dataclasses import asdict, dataclass, fields
from typing import Callable

import numpy as np
import trimesh
import trimesh.transformations as tf

from . import arrange as A
from . import holes as H
from . import repair as R
from . import transform as T
from .commands import STATE_FIELDS
from .scene import SceneObject

STEPS: tuple[tuple[str, str], ...] = (("repair", "Onar"), ("orient", "Yönlendir"), ("hollow", "Boşalt"),
                                      ("arrange", "Diz"), ("support", "Destek"), ("slice", "Dilimle ve önizle"))
BASE_MARGIN = 2.5


@dataclass
class PrepareSettings:
    repair: bool = True
    orient: bool = True
    hollow: bool = False
    arrange: bool = True
    support: bool = True
    slice: bool = True
    wall: float = 2.0
    support_preset: str = "tango"
    scope: str = "selected"          # selected | plate

    def enabled(self) -> list[str]:
        return [k for k, _ in STEPS if getattr(self, k)]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict | None) -> "PrepareSettings":
        s = cls()
        for f in fields(cls):
            if d and f.name in d:
                v, cur = d[f.name], getattr(s, f.name)
                if isinstance(cur, float) and isinstance(v, (int, float)) and not isinstance(v, bool):
                    setattr(s, f.name, float(v))
                elif type(v) is type(cur):
                    setattr(s, f.name, v)
        if s.scope not in ("selected", "plate"):
            s.scope = "selected"
        s.wall = min(max(s.wall, 0.8), 6.0)
        return s


class Cancelled(Exception):
    pass


@dataclass
class PrepareResult:
    states: list[dict]               # girdi nesneleriyle aynı sırada
    plate_count: int
    notes: dict[str, str]            # adım → kısa özet
    seconds: dict[str, float]
    # nesne başına kalan desteksiz adalar (dünya koordinatı, son durumda); destek adımı o nesnede
    # çalışmadıysa None (bilinmiyor) — arayüz ada gezginine ve uygunluk rozetine aktarır
    islands: list = None
    # nesne başına destek yolları (yerel; elle düzenlemede tıklanan desteği bulmak için) ya da None
    paths: list = None


Progress = Callable[[str, str, str], None]   # (adım, durum: run|done|skip, ayrıntı)


def _clone(o: SceneObject) -> SceneObject:
    return SceneObject(o.name, o.mesh, np.array(o.matrix, float), o.plate, o.visible, o.supports, o.anchors,
                       locked=o.locked, no_support=o.no_support, id=o.id)


def _strip_supports(w: SceneObject) -> None:
    """Desteği kaldır ve modeli plakaya indir (Z kaldırması birikmesin)."""
    w.supports = w.anchors = None
    w.matrix = T.drop_to_plate(w)


def run(objs: list[SceneObject], others: list[SceneObject], volume, plate_count: int, active_plate: int,
        s: PrepareSettings, progress: Progress | None = None,
        cancel: threading.Event | None = None) -> PrepareResult:
    """`objs` hazırlanır; `others` (sahnedeki diğer nesneler) yalnızca Diz'de dolu yer olarak sayılır."""
    def say(step, state, detail=""):
        if progress is not None:
            progress(step, state, detail)

    def check():
        if cancel is not None and cancel.is_set():
            raise Cancelled()

    work = [_clone(o) for o in objs]
    islands: list = [None] * len(work)
    paths: list = [None] * len(work)
    n_locked = sum(w.locked for w in work)
    locked_note = f" · {n_locked} kilitli atlandı" if n_locked else ""
    notes: dict[str, str] = {}
    secs: dict[str, float] = {}
    count = max(plate_count, 1)

    for step, _label in STEPS:
        if step == "slice":
            continue                      # dilimleme arayüzde (DİLİMLEME sekmesi)
        if not getattr(s, step) or not work:
            say(step, "skip")
            continue
        t0 = time.time()
        say(step, "run", f"0 / {len(work)}")
        if step == "repair":
            changed = 0
            for i, w in enumerate(work):
                check()
                m, rep = R.repair(w.mesh)
                m, n_small = R.filter_small_shells(m)
                changed += rep.changed or n_small > 0
                w.mesh = m
                say(step, "run", f"{i + 1} / {len(work)}")
            notes[step] = f"{changed} model onarıldı" if changed else "onarım gerekmedi"
        elif step == "orient":
            from .orient import candidates
            for i, w in enumerate(work):
                check()
                if w.locked:                            # kilitli nesnenin yönü korunur
                    continue
                best = candidates(w.world_mesh(), should_stop=check)[0]
                w.matrix = best.rotation @ w.matrix
                w.supports = w.anchors = None          # döndürme eski destekleri geçersiz kılar
                w.matrix = T.drop_to_plate(w)
                say(step, "run", f"{i + 1} / {len(work)}")
            notes[step] = f"{len(work) - n_locked} model yönlendirildi{locked_note}"
        elif step == "hollow":
            from .hollow import HollowSettings, hollow
            cavity = 0.0
            skipped = 0
            for i, w in enumerate(work):
                check()
                if w.locked and w.supports is not None:
                    skipped += 1
                    continue
                world = w.world_mesh()
                res = hollow(world, HollowSettings(wall=s.wall))
                out = res.mesh
                cavity += res.cavity_volume
                if res.inner is not None:
                    out = H.drill_many(out, H.auto_drain_holes(world, res.inner, 2.0, 2))
                local = out.copy()
                local.apply_transform(np.linalg.inv(w.matrix))
                w.mesh, w.supports, w.anchors = local, None, None
                say(step, "run", f"{i + 1} / {len(work)}")
            notes[step] = f"boşluk {cavity / 1000:.1f} ml" + (f" · {skipped} kilitli atlandı" if skipped else "")
        elif step == "arrange":
            check()
            if s.support:
                for w in work:
                    if not w.locked:                # kilitlinin desteği korunur (yeniden üretilmez)
                        _strip_supports(w)
            movable = [w for w in work if not w.locked]          # kilitliler yerinde kalır, engel sayılır
            fixed = others + [w for w in work if w.locked]
            pl, count = (A.place_new(movable, fixed, count, active_plate, volume, base_margin=BASE_MARGIN,
                                     nest_shapes=True)
                         if movable else ([], count))
            for p in pl:
                w = p.obj
                m = np.array(p.matrix, float)
                if w.supports is not None:          # destek adımı kapalıysa mevcut destek korunur
                    delta = m @ np.linalg.inv(w.matrix)
                    if np.allclose(delta[:3, :3], np.eye(3), atol=1e-9):
                        w.supports = w.supports.copy()
                        w.supports.apply_translation(delta[:3, 3])
                    else:
                        w.supports = w.anchors = None
                w.matrix = m
                w.plate = p.plate
            extra = count - max(plate_count, 1)
            notes[step] = (f"{len(pl)} model dizildi" + (f" · {extra} yeni plaka" if extra > 0 else "")
                           + locked_note)
            say(step, "run", f"{len(work)} / {len(work)}")
        elif step == "support":
            from .supports import presets as P
            from .supports.base import auto_support, verify_support
            from .supports.points import transform_anchors
            from .supports.regions import exclude
            st = P.to_settings(P.get(s.support_preset))
            anchors_n = bars_n = islands_n = 0
            for i, w in enumerate(work):
                check()
                if w.locked:                        # kilitli: desteği ve Z konumu olduğu gibi kalır
                    continue
                _strip_supports(w)
                world = w.world_mesh()
                lifted, res = auto_support(world, exclude(st, w.no_support, w.matrix, world))
                new_m = tf.translation_matrix((0, 0, res.lift)) @ w.matrix
                sup = res.mesh()
                if res.islands is not None:
                    isl = res.islands
                else:
                    isl = verify_support(lifted, sup) if sup is not None else []
                w.matrix, w.supports = new_m, sup
                w.anchors = transform_anchors(res.anchors, np.linalg.inv(new_m))
                anchors_n += len(res.anchors)
                bars_n += len(res.structure.bars)
                islands_n += len(isl)
                islands[i] = list(isl)
                from .supports.geometry import local_bar_paths
                paths[i] = local_bar_paths(res.structure, new_m)
                say(step, "run", f"{i + 1} / {len(work)}")
            notes[step] = f"{anchors_n} temas, {bars_n} çubuk · kalan ada {islands_n}" + locked_note
        secs[step] = time.time() - t0
        say(step, "done", f"{secs[step]:.1f} s")

    states = [{k: getattr(w, k) for k in STATE_FIELDS} for w in work]
    return PrepareResult(states, count, notes, secs, islands, paths)


def within_volume(states: list[dict], volume) -> bool:
    """Hazırlanan her nesne (destekleriyle) yapı hacminin içinde mi? (testler ve uyarı için)"""
    W, Hh, Z = (float(v) for v in volume)
    for st in states:
        v = trimesh.transform_points(st["mesh"].vertices, st["matrix"])
        lo, hi = v.min(0), v.max(0)
        if st["supports"] is not None and len(st["supports"].vertices):
            lo = np.minimum(lo, st["supports"].bounds[0])
            hi = np.maximum(hi, st["supports"].bounds[1])
        if (lo < -1e-6).any() or hi[0] > W + 1e-6 or hi[1] > Hh + 1e-6 or hi[2] > Z:
            return False
    return True
