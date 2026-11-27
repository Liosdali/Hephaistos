"""Yazıcı ekranı için 3B önizleme resmi (yazılımsal, pencere/GPU gerektirmez — iş parçacığında çalışır).

Yöntem: yüzeyden düzgün nokta örnekle → izometrik ortografik izdüşüm → nokta serpme (derinliğe göre sıralı
yazım: her pikselde kameraya en yakın nokta kalır) → Lambert + ortam ışığıyla gölgelendirme → küçük boşlukları
komşu piksellerle kapatma. Model lavanta (onaylı tasarım rengi), destekler mercan rengi; koyu arka plan.
"""
from __future__ import annotations

import numpy as np
import trimesh

MODEL_RGB = np.array([154, 158, 240], float)    # theme.MODEL
SUPPORT_RGB = np.array([239, 143, 126], float)  # theme.SUPPORT
BG_RGB = np.array([30, 30, 30], np.uint8)


def _view_basis(azim_deg: float = -45.0, elev_deg: float = 32.0):
    a, e = np.radians(azim_deg), np.radians(elev_deg)
    d = np.array([np.cos(e) * np.sin(a), -np.cos(e) * np.cos(a), np.sin(e)])  # yüzeyden kameraya
    right = np.cross([0, 0, 1.0], d)
    right /= np.linalg.norm(right)
    up = np.cross(d, right)
    return right, up, d


def render_preview(model: trimesh.Trimesh, supports: trimesh.Trimesh | None = None,
                   size: tuple[int, int] = (290, 290), samples: int = 600_000, seed: int = 0) -> np.ndarray:
    """(h, w, 3) uint8 izometrik önizleme."""
    w, h = size
    img = np.empty((h, w, 3), np.uint8)
    img[:] = BG_RGB
    parts = [(model, MODEL_RGB)]
    if supports is not None and len(supports.faces):
        parts.append((supports, SUPPORT_RGB))
    total_area = sum(float(m.area) for m, _ in parts) or 1.0
    pts, nrm, col = [], [], []
    for k, (m, c) in enumerate(parts):
        n = max(2000, int(samples * float(m.area) / total_area))
        p, fi = trimesh.sample.sample_surface(m, n, seed=seed + k)
        pts.append(p)
        nrm.append(m.face_normals[fi])
        col.append(np.broadcast_to(c, (len(p), 3)))
    P, N, C = np.vstack(pts), np.vstack(nrm), np.vstack(col)
    right, up, d = _view_basis()
    u, v, depth = P @ right, P @ up, P @ d
    span = max(np.ptp(u), np.ptp(v), 1e-6) * 1.12
    cu, cv = (u.min() + u.max()) / 2, (v.min() + v.max()) / 2
    s = min(w, h) / span
    x = np.clip(((u - cu) * s + w / 2).astype(int), 0, w - 1)
    y = np.clip((h / 2 - (v - cv) * s).astype(int), 0, h - 1)
    front = (N @ d) > -0.05  # arka yüz noktaları gölgelemeyi bozmasın
    x, y, depth, N, C = x[front], y[front], depth[front], N[front], C[front]
    order = np.argsort(depth)  # uzaktan yakına: son yazılan (kameraya en yakın) kalır
    light = np.array([0.35, -0.55, 0.75])
    light /= np.linalg.norm(light)
    No = N[order]
    shade = 0.35 + 0.65 * np.clip(No @ light, 0, 1) + 0.15 * np.clip(No @ d, 0, 1)
    rgb = np.clip(C[order] * shade[:, None], 0, 255).astype(np.uint8)
    xs, ys = x[order], y[order]
    # 3×3 serpme: her nokta komşu piksellere de yazılır; derinlik sırası korunduğu için önde olan kazanır,
    # seyrek örnekte arkadaki yüzeyin boşluklardan sızması engellenir
    flat = img.reshape(-1, 3)
    dsorted = depth[order]
    all_idx, all_rgb, all_d = [], [], []
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            xx, yy = np.clip(xs + dx, 0, w - 1), np.clip(ys + dy, 0, h - 1)
            all_idx.append(yy * w + xx)
            all_rgb.append(rgb)
            # merkez piksel komşulardan hafif öncelikli (kenarlar keskin kalsın)
            all_d.append(dsorted + (0.0 if dx == dy == 0 else -1e-3 * span))
    # tüm geçişler tek dizide derinlik sırasıyla yazılır: daha uzak bir nokta öndekini asla ezmez
    I, R, D = np.concatenate(all_idx), np.concatenate(all_rgb), np.concatenate(all_d)
    o2 = np.argsort(D, kind="stable")
    flat[I[o2]] = R[o2]
    return img
