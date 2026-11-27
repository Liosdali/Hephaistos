"""Model düzenleme: Boolean (Tango "Boolean"), dış yüzeyi sarma (shrink wrap) ve etiket (Tango "Label")."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import trimesh
from scipy import ndimage

from .holes import _from_manifold, _to_manifold

OPS = ("union", "intersect", "difference")


def _manifold_or_repair(m: trimesh.Trimesh):
    import manifold3d as mf
    man = _to_manifold(m)
    if man.status() != mf.Error.NoError or man.is_empty():
        from .repair import repair
        fixed, _ = repair(m)
        man = _to_manifold(fixed)
        if man.status() != mf.Error.NoError:
            raise ValueError(f"Model kapalı/manifold değil, Boolean yapılamadı ({man.status()})")
    return man


def boolean(a: trimesh.Trimesh, b: trimesh.Trimesh, op: str = "union") -> trimesh.Trimesh:
    if op not in OPS:
        raise ValueError(f"bilinmeyen işlem: {op}")
    ma, mb = _manifold_or_repair(a), _manifold_or_repair(b)
    r = {"union": ma + mb, "intersect": ma ^ mb, "difference": ma - mb}[op]
    return _from_manifold(r)


def shrink_wrap(mesh: trimesh.Trimesh, voxel: float = 0.25, close_mm: float = 0.5,
                smooth_iterations: int = 5) -> trimesh.Trimesh:
    """Dış yüzeyi sarar: iç geometri/boşluklar ve `close_mm`'den dar aralıklar kapanır, tek dış kabuk kalır."""
    from skimage import measure

    from .hollow import occupancy

    pad = int(np.ceil(close_mm / voxel)) + 3
    grid, origin = occupancy(mesh, voxel, pad=pad)
    if close_mm > 0:
        grid = ndimage.binary_closing(grid, iterations=max(1, int(round(close_mm / voxel))))
    grid = ndimage.binary_fill_holes(grid)
    field = ndimage.gaussian_filter(np.pad(grid.astype(np.float32), 1), 0.6)
    verts, faces, _, _ = measure.marching_cubes(field, level=0.5, spacing=(voxel, voxel, voxel))
    verts = verts[:, ::-1] - voxel + origin + voxel / 2
    out = trimesh.Trimesh(verts, faces, process=True)
    if smooth_iterations:
        trimesh.smoothing.filter_taubin(out, iterations=smooth_iterations)
    if out.volume < 0:
        out.invert()
    return out


def _font_path() -> str | None:
    for p in (Path("C:/Windows/Fonts/arialbd.ttf"), Path("C:/Windows/Fonts/arial.ttf"),
              Path("C:/Windows/Fonts/segoeui.ttf")):
        if p.exists():
            return str(p)
    return None


def text_polygons(text: str, height: float, px_per_mm: float = 40.0):
    """Metni (mm) shapely çokgenlerine çevirir; büyük harf yüksekliği ≈ `height`, ortalanmış."""
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    from shapely import affinity
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    size = int(height * px_per_mm * 1.35)
    fp = _font_path()
    font = ImageFont.truetype(fp, size) if fp else ImageFont.load_default()
    l, t, r, b = font.getbbox(text)
    img = Image.new("L", (r - l + 20, b - t + 20), 0)
    ImageDraw.Draw(img).text((10 - l, 10 - t), text, fill=255, font=font)
    arr = (np.asarray(img) > 127).astype(np.uint8)
    contours, hier = cv2.findContours(arr, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hier is None:
        return None
    hier = hier[0]
    polys = []
    for i, c in enumerate(contours):
        if hier[i][3] != -1 or len(c) < 3:
            continue
        holes = [contours[j][:, 0, :].astype(float) for j in range(len(contours))
                 if hier[j][3] == i and len(contours[j]) >= 3]
        p = Polygon(c[:, 0, :].astype(float), holes).buffer(0)
        if not p.is_empty:
            polys.append(p)
    if not polys:
        return None
    shape = unary_union(polys)
    rows = arr.any(axis=1).nonzero()[0]
    scale = height / max(1, rows.max() - rows.min() + 1)
    shape = affinity.scale(shape, xfact=scale, yfact=-scale, origin=(0, 0))  # görüntü y aşağı → yukarı
    minx, miny, maxx, maxy = shape.bounds
    return affinity.translate(shape, -(minx + maxx) / 2, -(miny + maxy) / 2)


def label(mesh: trimesh.Trimesh, text: str, point, normal, height: float = 4.0, depth: float = 0.6,
          emboss: bool = True, up=(0, 0, 1)) -> trimesh.Trimesh:
    """Yüzeydeki `point`'e `normal` yönünde kabartma (emboss) ya da oyma yazı ekler."""
    shape = text_polygons(text, height)
    if shape is None:
        return mesh.copy()
    polys = list(shape.geoms) if hasattr(shape, "geoms") else [shape]
    sink = depth * 0.5 if emboss else 0.0
    parts = []
    for poly in polys:
        m = trimesh.creation.extrude_polygon(poly, depth + sink + (0.0 if emboss else 0.3))
        m.apply_translation((0, 0, -sink if emboss else -depth))
        parts.append(m)
    txt = trimesh.util.concatenate(parts)
    n = np.asarray(normal, float)
    n = n / np.linalg.norm(n)
    u = np.asarray(up, float)
    u = u - n * (u @ n)
    if np.linalg.norm(u) < 1e-6:
        u = np.array([0, 1.0, 0]) - n * n[1]
    u = u / np.linalg.norm(u)
    T = np.eye(4)
    T[:3, 0], T[:3, 1], T[:3, 2], T[:3, 3] = np.cross(u, n), u, n, np.asarray(point, float)
    txt.apply_transform(T)
    return boolean(mesh, txt, "union" if emboss else "difference")
