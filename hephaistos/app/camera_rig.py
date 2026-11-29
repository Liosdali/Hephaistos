"""Döner tabla kamera matematiği (GUI'den bağımsız; Viewport kullanır).

Z hep yukarı: yatay sürükleme plakayı kendi Z ekseninde çevirir (yön, `az`), dikey sürükleme eğer (`el`,
−89°…+89°: kutupta takla yok). Tasarım: docs/superpowers/specs/2026-11-28-dondurme-b-design.md.
Açılar radyan; uzaklıklar mm.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

EL_LIMIT = math.radians(89.0)
SNAP = math.radians(15.0)
ORBIT_RAD_PER_PX = 0.0085
PAN_PER_PX = 0.0016           # uzaklığın kesri
ZOOM_BASE = 1.0015            # adım başına çarpan (tekerlek çentiği ≈ 100 adım)
DIST_MIN, DIST_MAX = 25.0, 1400.0
UP = (0.0, 0.0, 1.0)

# Tango kısayol yönleri (1/7 ön, 2 alt, 4 sol, 5 izometrik, 6 sağ, 8 üst, 9 arka)
DIRS = {
    "front": (0, -1, 0.35), "back": (0, 1, 0.35), "left": (-1, 0, 0.35), "right": (1, 0, 0.35),
    "top": (0, -0.001, 1), "bottom": (0, 0.001, -1), "iso": (0.45, -1, 0.75),
}


def _clamp_el(el: float) -> float:
    return max(-EL_LIMIT, min(EL_LIMIT, el))


@dataclass
class Turntable:
    target: np.ndarray
    az: float
    el: float
    dist: float
    _free: tuple = field(default=None, repr=False)   # Shift yuvarlamasından önceki açılar

    def __post_init__(self):
        self.target = np.asarray(self.target, float).copy()
        self.el = _clamp_el(float(self.el))
        self.az = float(self.az)
        self.dist = float(self.dist)
        self._free = (self.az, self.el)

    # ------------------------------------------------------------ dönüşümler
    @classmethod
    def from_camera(cls, position, focal) -> "Turntable":
        p, f = np.asarray(position, float), np.asarray(focal, float)
        v = p - f
        d = float(np.linalg.norm(v)) or 1.0
        return cls(f, math.atan2(v[1], v[0]), math.asin(max(-1.0, min(1.0, v[2] / d))), d)

    @classmethod
    def preset(cls, name: str, center, dist: float) -> "Turntable":
        v = np.asarray(DIRS[name], float)
        v /= np.linalg.norm(v)
        return cls(center, math.atan2(v[1], v[0]), math.asin(v[2]), dist)

    def direction(self) -> np.ndarray:
        """Hedeften kameraya birim vektör."""
        ce = math.cos(self.el)
        return np.array([ce * math.cos(self.az), ce * math.sin(self.az), math.sin(self.el)])

    def camera(self) -> tuple[np.ndarray, np.ndarray, tuple]:
        return self.target + self.dist * self.direction(), self.target.copy(), UP

    def basis(self) -> tuple[np.ndarray, np.ndarray]:
        """Ekranda (sağ, yukarı) dünya vektörleri."""
        fwd = -self.direction()
        right = np.cross(fwd, UP)
        right /= np.linalg.norm(right)
        return right, np.cross(right, fwd)

    # ------------------------------------------------------------ etkileşim
    def orbit(self, dx_px: float, dy_px: float, snap: bool = False) -> None:
        faz, fel = self._free
        faz -= dx_px * ORBIT_RAD_PER_PX
        fel = _clamp_el(fel + dy_px * ORBIT_RAD_PER_PX)
        self._free = (faz, fel)
        if snap:
            self.az = round(faz / SNAP) * SNAP
            self.el = _clamp_el(round(fel / SNAP) * SNAP)
        else:
            self.az, self.el = faz, fel

    def pan(self, dx_px: float, dy_px: float) -> None:
        right, up = self.basis()
        s = self.dist * PAN_PER_PX
        self.target = self.target - right * dx_px * s + up * dy_px * s

    def zoom(self, steps: float) -> None:
        k = math.exp(max(-50.0, min(50.0, steps * math.log(ZOOM_BASE))))
        self.dist = max(DIST_MIN, min(DIST_MAX, self.dist * k))


def tween(a: Turntable, b: Turntable, t: float) -> Turntable:
    """a → b arası (t: 0…1); yön en kısa yoldan."""
    daz = math.atan2(math.sin(b.az - a.az), math.cos(b.az - a.az))
    return Turntable(a.target + (b.target - a.target) * t, a.az + daz * t, a.el + (b.el - a.el) * t,
                     a.dist + (b.dist - a.dist) * t)


def smoothstep(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 2 * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 2 / 2
