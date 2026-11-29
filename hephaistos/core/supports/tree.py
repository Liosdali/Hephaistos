"""Ağaç destek (Tango 4.0 "Tree Support" betiği karşılığı).

Plakaya dikey inen çubukların uç-altı noktalarından başlar; yukarıdan aşağı açgözlü birleştirme:
  en yüksek düğüm a için XY'de en yakın düğüm b (≤ max_merge) aranır; birleşme düğümü j, ikisinin
  ağırlıklı ortasında ve dal eğimi ≤ branch_angle olacak kadar aşağıda kurulur. a→j, b→j dalları ve
  j'nin altındaki dikey yol modele çarpmıyorsa kabul edilir; yoksa a doğrudan tabana iner.
Gövde yarıçapı taşıdığı uç sayısının kareköküyle büyür (üst sınırlı).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import trimesh

from .geometry import (Bar, BarSettings, FrustumSpec, SupportStructure, _column_hit_z, _first_hit, assemble,
                       spheres)


@dataclass
class TreeSettings:
    branch_angle: float = 35.0   # dalın dikeyden en büyük açısı
    max_merge: float = 10.0      # birleştirilecek düğümler arası en büyük XY mesafesi
    min_height: float = 2.0      # birleşme düğümünün taban üstündeki en az yüksekliği
    radius_growth: float = 0.35  # r = r0 * w^growth (0.5 aşırı kalın sütunlar üretti)
    max_radius: float = 1.2
    sections: int = 12           # dal kesit çokgeni (çubuklarda 8; ağaçta daha yuvarlak)
    taper: float = 0.75          # dalın üst ucu, alt ucun bu oranı kadar incelir


@dataclass
class _Node:
    p: np.ndarray
    w: int = 1


@dataclass
class TreeStructure:
    tips: list[Bar] = field(default_factory=list)        # uçlar (gövdesiz)
    segments: list[tuple] = field(default_factory=list)  # (üst, alt, r_üst, r_alt)
    feet: list[tuple] = field(default_factory=list)      # (nokta, r)
    settings: BarSettings = field(default_factory=BarSettings)
    tree_settings: TreeSettings = field(default_factory=TreeSettings)

    def mesh(self) -> trimesh.Trimesh | None:
        s = self.settings
        ts = self.tree_settings
        tips = FrustumSpec()
        for b in self.tips:
            tip_dir = b.anchor - b.tip_bottom
            tip_dir = tip_dir / max(np.linalg.norm(tip_dir), 1e-9)
            tips.add(b.anchor + tip_dir * s.penetration, b.tip_bottom, s.tip_top_width / 2, s.tip_bottom_width / 2)
        for p, r in self.feet:
            tips.add(p + [0, 0, s.foot_height], p, r, max(s.foot_width / 2, r * 1.6))
        parts = [tips.build(s.sections)]
        if self.segments:
            seg = FrustumSpec()
            for top, bot, rt, rb in self.segments:
                seg.add(top, bot, max(rt * ts.taper, s.tip_bottom_width / 2), rb)
            parts.append(seg.build(ts.sections))
            # pürüzsüz eklem küreleri
            parts.append(spheres(np.array(seg.bot), np.array(seg.rb) * 1.02, subdivisions=2))
        return assemble(parts)

    @property
    def n_feet(self) -> int:
        return len(self.feet)


def _segment_clear(mesh: trimesh.Trimesh, a: np.ndarray, b: np.ndarray, clearance: float) -> bool:
    d = b - a
    L = float(np.linalg.norm(d))
    if L < 1e-6:
        return True
    d = d / L
    side = np.cross(d, [0, 0, 1.0])
    if np.linalg.norm(side) < 1e-6:
        side = np.array([1.0, 0, 0])
    side /= np.linalg.norm(side)
    up = np.cross(side, d)
    offs = [np.zeros(3), side * clearance, -side * clearance, up * clearance, -up * clearance]
    org = np.array([a + o for o in offs])
    hit = _first_hit(mesh, org, np.tile(d, (len(org), 1)), max_dist=L + 1e-6)
    return bool(np.all(hit > L))


def _radius(w: int, s: BarSettings, t: TreeSettings) -> float:
    return min(s.body_width / 2 * w ** t.radius_growth, t.max_radius)


def build_tree(mesh: trimesh.Trimesh, structure: SupportStructure,
               t: TreeSettings | None = None) -> tuple[TreeStructure, SupportStructure]:
    """Plakaya dikey inen çubukları ağaca dönüştürür. Döner: (ağaç, ağaca katılmayan çubuklar)."""
    t = t or TreeSettings()
    s = structure.settings
    tree = TreeStructure(settings=s, tree_settings=t)
    rest = SupportStructure(settings=s)
    active: list[_Node] = []
    for b in structure.bars:
        if b.on_model:
            rest.bars.append(b)
            continue
        tree.tips.append(b)
        if b.knee is not None:  # eğik bölüm sabit dal; ağaç düğümü diz noktasından başlar
            r0 = _radius(1, s, t or TreeSettings())
            tree.segments.append((b.tip_bottom.copy(), b.knee.copy(), r0, r0))
            active.append(_Node(b.knee.copy()))
        else:
            active.append(_Node(b.tip_bottom.copy()))
    clear = s.model_clearance + s.body_width / 2
    tan_a = np.tan(np.radians(t.branch_angle))
    floor = s.base_z + s.foot_height + t.min_height
    while active:
        active.sort(key=lambda n: -n.p[2])
        a = active.pop(0)
        merged = False
        if active and a.p[2] > floor:
            others = np.array([n.p for n in active])
            dxy = np.linalg.norm(others[:, :2] - a.p[:2], axis=1)
            for k in np.argsort(dxy):
                if dxy[k] > t.max_merge:
                    break
                b = active[k]
                wsum = a.w + b.w
                jxy = (a.p[:2] * a.w + b.p[:2] * b.w) / wsum
                da = np.linalg.norm(jxy - a.p[:2])
                db = np.linalg.norm(jxy - b.p[:2])
                jz = min(a.p[2] - da / tan_a, b.p[2] - db / tan_a)
                if jz < floor:
                    continue
                j = np.array([jxy[0], jxy[1], jz])
                if not (_segment_clear(mesh, a.p, j, clear) and _segment_clear(mesh, b.p, j, clear)):
                    continue
                if _column_hit_z(mesh, j[None], clear)[0] > s.base_z:
                    continue
                ra, rb, rj = _radius(a.w, s, t), _radius(b.w, s, t), _radius(wsum, s, t)
                tree.segments.append((a.p, j, ra, rj))
                tree.segments.append((b.p, j, rb, rj))
                active.pop(k)
                active.append(_Node(j, wsum))
                merged = True
                break
        if not merged:  # tabana in
            r = _radius(a.w, s, t)
            foot = np.array([a.p[0], a.p[1], s.base_z])
            tree.segments.append((a.p, foot + [0, 0, s.foot_height], r, r))
            tree.feet.append((foot, r))
    return tree, rest
