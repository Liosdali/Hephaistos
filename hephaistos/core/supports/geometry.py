"""Çubuk (bar) destek geometrisi.

Her ankraj için (yukarıdan aşağı):
  uç (tip)  : ankrajdan modele `penetration` kadar girer, `tip_top_width` → `tip_bottom_width` koni
  gövde     : dikey silindir (`body_width`) tabana ya da alttaki model yüzeyine iner
  ayak      : tabana oturan geniş koni (`foot_width`)
Alttaki ışın modele çarparsa destek modelin üstünde biter (model-üstü destek), ucu ters koniyle
modele gömülür. Varsayılanlar Tango "Smart support → Top part connection" ekranındaki değerler.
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
    body_width: float = 1.25       # Tango D.va gövde kesiti medyanı 1.26 mm
    foot_width: float = 2.0
    foot_height: float = 0.6
    base_z: float = 0.0            # gövdenin indiği yükseklik (taban plakası üstü; 4.3'te ayarlanır)
    sections: int = 8
    model_clearance: float = 0.3   # gövdenin model yüzeyine en az uzaklığı (çarpışma testi)


@dataclass
class Bar:
    anchor: np.ndarray
    tip_bottom: np.ndarray
    end: np.ndarray        # gövdenin alt ucu (taban ya da model yüzeyi)
    on_model: bool         # True: alttaki modele oturur

    @property
    def length(self) -> float:
        return float(self.tip_bottom[2] - self.end[2])


@dataclass
class SupportStructure:
    bars: list[Bar] = field(default_factory=list)
    skipped: int = 0       # yer olmadığı için kurulamayan ankrajlar
    settings: BarSettings = field(default_factory=BarSettings)

    def mesh(self) -> trimesh.Trimesh | None:
        parts = [_bar_mesh(b, self.settings) for b in self.bars]
        parts = [p for bar in parts for p in bar]
        return trimesh.util.concatenate(parts) if parts else None


def _frustum(p_top: np.ndarray, p_bot: np.ndarray, r_top: float, r_bot: float, sections: int) -> trimesh.Trimesh:
    """İki nokta arasında kesik koni (kapalı)."""
    axis = p_top - p_bot
    h = float(np.linalg.norm(axis))
    if h < 1e-6:
        h = 1e-3
        axis = np.array([0, 0, h])
    ang = np.linspace(0, 2 * np.pi, sections, endpoint=False)
    ring = np.c_[np.cos(ang), np.sin(ang), np.zeros(sections)]
    v = np.vstack([ring * r_bot, ring * r_top + [0, 0, h], [[0, 0, 0], [0, 0, h]]])
    f = []
    for i in range(sections):
        j = (i + 1) % sections
        f += [[i, j, sections + j], [i, sections + j, sections + i]]
        f += [[2 * sections, j, i], [2 * sections + 1, sections + i, sections + j]]
    m = trimesh.Trimesh(v, np.array(f), process=False)
    z = np.array([0, 0, 1.0])
    d = axis / np.linalg.norm(axis)
    if not np.allclose(d, z):
        m.apply_transform(trimesh.geometry.align_vectors(z, d))
    m.apply_translation(p_bot)
    return m


def _bar_mesh(b: Bar, s: BarSettings) -> list[trimesh.Trimesh]:
    out = []
    top_in = b.anchor + np.array([0, 0, s.penetration])
    out.append(_frustum(top_in, b.tip_bottom, s.tip_top_width / 2, s.tip_bottom_width / 2, s.sections))
    if b.tip_bottom[2] - b.end[2] > 1e-3:
        out.append(_frustum(b.tip_bottom, b.end, s.body_width / 2, s.body_width / 2, s.sections))
    if b.on_model:
        # ters uç: modele gömülen ince koni
        out.append(_frustum(b.end, b.end - [0, 0, s.penetration + 0.5], s.body_width / 2, s.tip_top_width / 2, s.sections))
    else:
        out.append(_frustum(b.end + [0, 0, s.foot_height], b.end, s.body_width / 2, s.foot_width / 2, s.sections))
    return out


def build_bars(mesh: trimesh.Trimesh, anchors: Anchors, s: BarSettings | None = None) -> SupportStructure:
    """Ankrajlardan çubuk destekleri kurar; aşağıdaki model yüzeyini ışınla bulur."""
    s = s or BarSettings()
    st = SupportStructure(settings=s)
    if len(anchors) == 0:
        return st
    P = anchors.points
    tip_bottom = P - np.array([0, 0, s.tip_length])
    # gövde yolu: uç altından aşağı ışın (yarıçap kadar 4 yöne ofsetli + merkez) modele çarpıyor mu?
    offsets = np.array([[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) * (s.body_width / 2 + s.model_clearance)
    hit_z = np.full(len(P), -np.inf)
    for off in offsets:
        o = tip_bottom + np.c_[off[None].repeat(len(P), 0), np.zeros(len(P))]
        locs, ray_idx, _ = mesh.ray.intersects_location(o, np.tile([0, 0, -1.0], (len(P), 1)), multiple_hits=False)
        if len(ray_idx):
            np.maximum.at(hit_z, ray_idx, locs[:, 2])
    for i in range(len(P)):
        a = P[i]
        tb = tip_bottom[i].copy()
        if tb[2] < s.base_z + s.foot_height:  # ankraj tabana çok yakın: kısa uç
            tb[2] = max(s.base_z, a[2] - s.penetration)
        if np.isfinite(hit_z[i]) and hit_z[i] > s.base_z:
            end = np.array([a[0], a[1], hit_z[i] + 0.0])
            if tb[2] - end[2] < s.tip_length * 0.5:  # model altı çok yakın → kurulamaz
                st.skipped += 1
                continue
            st.bars.append(Bar(a.copy(), tb, end, True))
        else:
            st.bars.append(Bar(a.copy(), tb, np.array([a[0], a[1], s.base_z]), False))
    return st
