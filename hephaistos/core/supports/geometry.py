"""Çubuk (bar) ve akıllı destek geometrisi.

Her ankraj için (yukarıdan aşağı):
  uç (tip)  : modele `penetration` kadar gömülü koni (`tip_top_width` → `tip_bottom_width`); yönü yüzey
              normaline dik (Tango "tip perpendicular to surface"), dikeyden en fazla `max_tip_angle`
  gövde     : uç altından tabana/model yüzeyine dikey iner; yol kapalıysa önce `knee`ye kadar eğik
              (30°/45°, 8 yön), sonra dikey iner (akıllı destek)
  ayak      : tabana oturan geniş koni; model-üstü destekte modele gömülen ters uç
  top       : isteğe bağlı küre temas (Tango "Ball contact")
Varsayılanlar Tango "Top part connection" değerleri + kullanıcının baskılarına kalibrasyon (DEVLOG 4.4).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import trimesh

from .points import Anchors


@dataclass
class BarSettings:
    penetration: float = 0.2       # Tango: Distance in part
    tip_top_width: float = 0.48    # Tango: Top width
    tip_bottom_width: float = 0.8  # Tango: Bottom width
    tip_length: float = 1.5
    max_tip_angle: float = 45.0    # uç ekseninin dikeyden en büyük sapması
    perpendicular_tip: bool = True
    body_width: float = 1.25       # Tango D.va gövde kesiti medyanı 1.26 mm
    foot_width: float = 2.0
    foot_height: float = 0.6
    base_z: float = 0.0            # gövdenin indiği yükseklik (taban üstü)
    sections: int = 8
    model_clearance: float = 0.3   # gövdenin model yüzeyine en az uzaklığı
    ball_contact: bool = False
    slanted: bool = True           # yol kapalıysa eğik gövde dene
    max_knee_length: float = 15.0
    bounds_xy: tuple | None = None  # (xmin, ymin, xmax, ymax) — ayak plaka içinde kalmalı


@dataclass
class Bar:
    anchor: np.ndarray
    tip_bottom: np.ndarray
    end: np.ndarray            # gövdenin alt ucu (taban ya da model yüzeyi)
    on_model: bool             # True: alttaki modele oturur
    knee: np.ndarray | None = None  # eğik gövdenin dikeye döndüğü nokta
    normal: np.ndarray | None = None

    @property
    def length(self) -> float:
        return float(self.tip_bottom[2] - self.end[2])


@dataclass
class SupportStructure:
    bars: list[Bar] = field(default_factory=list)
    skipped: int = 0
    settings: BarSettings = field(default_factory=BarSettings)

    def mesh(self) -> trimesh.Trimesh | None:
        parts = [p for b in self.bars for p in _bar_mesh(b, self.settings)]
        return trimesh.util.concatenate(parts) if parts else None

    def extend(self, other: "SupportStructure") -> None:
        self.bars += other.bars
        self.skipped += other.skipped


def _frustum(p_top: np.ndarray, p_bot: np.ndarray, r_top: float, r_bot: float, sections: int) -> trimesh.Trimesh:
    """İki nokta arasında kapalı kesik koni."""
    axis = np.asarray(p_top, float) - np.asarray(p_bot, float)
    h = float(np.linalg.norm(axis))
    if h < 1e-6:
        axis, h = np.array([0, 0, 1e-3]), 1e-3
    ang = np.linspace(0, 2 * np.pi, sections, endpoint=False)
    ring = np.c_[np.cos(ang), np.sin(ang), np.zeros(sections)]
    v = np.vstack([ring * r_bot, ring * r_top + [0, 0, h], [[0, 0, 0], [0, 0, h]]])
    f = []
    for i in range(sections):
        j = (i + 1) % sections
        f += [[i, j, sections + j], [i, sections + j, sections + i]]
        f += [[2 * sections, j, i], [2 * sections + 1, sections + i, sections + j]]
    m = trimesh.Trimesh(v, np.array(f), process=False)
    d = axis / np.linalg.norm(axis)
    if not np.allclose(d, [0, 0, 1]):
        m.apply_transform(trimesh.geometry.align_vectors([0, 0, 1.0], d))
    m.apply_translation(p_bot)
    return m


def _bar_mesh(b: Bar, s: BarSettings) -> list[trimesh.Trimesh]:
    out = []
    tip_dir = b.anchor - b.tip_bottom
    tip_dir = tip_dir / max(np.linalg.norm(tip_dir), 1e-9)
    top_in = b.anchor + tip_dir * s.penetration
    out.append(_frustum(top_in, b.tip_bottom, s.tip_top_width / 2, s.tip_bottom_width / 2, s.sections))
    if s.ball_contact:
        ball = trimesh.creation.icosphere(subdivisions=1, radius=s.tip_top_width * 0.6)
        ball.apply_translation(b.anchor)
        out.append(ball)
    r = s.body_width / 2
    upper = b.knee if b.knee is not None else b.end
    if np.linalg.norm(b.tip_bottom - upper) > 1e-3:
        out.append(_frustum(b.tip_bottom, upper, r, r, s.sections))
    if b.knee is not None and b.knee[2] - b.end[2] > 1e-3:
        out.append(_frustum(b.knee, b.end, r, r, s.sections))
    if b.on_model:
        out.append(_frustum(b.end, b.end - [0, 0, s.penetration + 0.5], r, s.tip_top_width / 2, s.sections))
    else:
        out.append(_frustum(b.end + [0, 0, s.foot_height], b.end, r, s.foot_width / 2, s.sections))
    return out


def _tip_dirs(normals: np.ndarray, s: BarSettings) -> np.ndarray:
    """Uç ekseni (ankrajdan aşağı): yüzey normali, dikeyden en fazla max_tip_angle."""
    down = np.array([0, 0, -1.0])
    if not s.perpendicular_tip:
        return np.tile(down, (len(normals), 1))
    n = normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    cos_max = np.cos(np.radians(s.max_tip_angle))
    out = n.copy()
    bad = n @ down < cos_max
    if bad.any():
        # normali −Z'ye doğru döndürerek sınır açıya getir
        h = n[bad] - (n[bad] @ down)[:, None] * down
        hn = np.linalg.norm(h, axis=1, keepdims=True)
        h = np.divide(h, hn, out=np.tile([1.0, 0, 0], (len(h), 1)), where=hn > 1e-9)
        sin_max = np.sin(np.radians(s.max_tip_angle))
        out[bad] = cos_max * down + sin_max * h
    return out


def _first_hit(mesh: trimesh.Trimesh, origins: np.ndarray, dirs: np.ndarray) -> np.ndarray:
    """Her ışın için ilk çarpma mesafesi (yoksa inf)."""
    dist = np.full(len(origins), np.inf)
    if len(origins) == 0:
        return dist
    locs, ray_idx, _ = mesh.ray.intersects_location(origins, dirs, multiple_hits=False)
    if len(ray_idx):
        d = np.linalg.norm(locs - origins[ray_idx], axis=1)
        np.minimum.at(dist, ray_idx, d)
    return dist


def _column_hit_z(mesh: trimesh.Trimesh, pts: np.ndarray, radius: float) -> np.ndarray:
    """Noktalardan aşağı inen silindir (5 ışın) için en yüksek çarpma z'si (yoksa −inf)."""
    offs = np.array([[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) * radius
    hit = np.full(len(pts), -np.inf)
    down = np.tile([0, 0, -1.0], (len(pts), 1))
    for o in offs:
        org = pts + np.c_[np.tile(o, (len(pts), 1)), np.zeros(len(pts))]
        d = _first_hit(mesh, org, down)
        ok = np.isfinite(d)
        hit[ok] = np.maximum(hit[ok], org[ok, 2] - d[ok])
    return hit


def _inside_bounds(p: np.ndarray, s: BarSettings) -> bool:
    if s.bounds_xy is None:
        return True
    x0, y0, x1, y1 = s.bounds_xy
    m = s.foot_width / 2
    return x0 + m <= p[0] <= x1 - m and y0 + m <= p[1] <= y1 - m


def _try_slanted(mesh: trimesh.Trimesh, a: np.ndarray, tb: np.ndarray, s: BarSettings) -> Bar | None:
    """Eğik gövde: uç altından eğik ilerle, dikey yolu açık ilk noktada dikeye dön."""
    clear = s.body_width / 2 + s.model_clearance
    best = None
    for tilt in (30.0, 45.0, 60.0):
        t = np.radians(tilt)
        for az in np.linspace(0, 2 * np.pi, 12, endpoint=False):
            d = np.array([np.sin(t) * np.cos(az), np.sin(t) * np.sin(az), -np.cos(t)])
            free = _first_hit(mesh, tb[None], d[None])[0]
            Ls = np.arange(1.0, s.max_knee_length + 1e-9, 1.0)
            Ls = Ls[Ls + clear < free]
            if not len(Ls):
                continue
            knees = tb + Ls[:, None] * d
            knees = knees[knees[:, 2] > s.base_z + s.foot_height]
            if not len(knees):
                continue
            hz = _column_hit_z(mesh, knees, clear)
            ok = np.nonzero(hz < s.base_z)[0]
            for k in ok:
                if not _inside_bounds(knees[k], s):
                    continue
                L = float(np.linalg.norm(knees[k] - tb))
                if best is None or L < best[0]:
                    best = (L, knees[k].copy())
                break
    if best is None:
        return None
    knee = best[1]
    return Bar(a.copy(), tb.copy(), np.array([knee[0], knee[1], s.base_z]), False, knee)


def build_bars(mesh: trimesh.Trimesh, anchors: Anchors, s: BarSettings | None = None) -> SupportStructure:
    """Ankrajlardan destek kurar: dikey → model-üstü → eğik (akıllı) → atla."""
    s = s or BarSettings()
    st = SupportStructure(settings=s)
    if len(anchors) == 0:
        return st
    P = anchors.points
    dirs = _tip_dirs(anchors.normals, s)
    tip_bottom = P + dirs * s.tip_length
    clear = s.body_width / 2 + s.model_clearance
    # uç ekseni modelin içinden geçiyorsa düz aşağı dön
    blocked = _first_hit(mesh, P + dirs * 0.05, dirs) < s.tip_length
    tip_bottom[blocked] = P[blocked] - [0, 0, s.tip_length]
    hit_z = _column_hit_z(mesh, tip_bottom, clear)
    for i in range(len(P)):
        a, tb = P[i], tip_bottom[i].copy()
        if tb[2] < s.base_z + s.foot_height:  # tabana çok yakın: kısa, dik uç
            tb = np.array([a[0], a[1], max(s.base_z, a[2] - s.penetration)])
        if not np.isfinite(hit_z[i]) or hit_z[i] <= s.base_z:
            if _inside_bounds(tb, s):
                st.bars.append(Bar(a.copy(), tb, np.array([tb[0], tb[1], s.base_z]), False, normal=anchors.normals[i]))
                continue
        elif tb[2] - hit_z[i] >= s.tip_length * 0.5 and not s.slanted:
            st.bars.append(Bar(a.copy(), tb, np.array([tb[0], tb[1], hit_z[i]]), True, normal=anchors.normals[i]))
            continue
        if s.slanted:
            bar = _try_slanted(mesh, a, tb, s)
            if bar is not None:
                bar.normal = anchors.normals[i]
                st.bars.append(bar)
                continue
            if np.isfinite(hit_z[i]) and tb[2] - hit_z[i] >= s.tip_length * 0.5:
                st.bars.append(Bar(a.copy(), tb, np.array([tb[0], tb[1], hit_z[i]]), True, normal=anchors.normals[i]))
                continue
        st.skipped += 1
    return st
