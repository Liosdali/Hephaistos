"""Otomatik yönlendirme (Tango "Orientation").

Adaylar: Fibonacci küresi üzerinde N "aşağı" yönü + en büyük düz yüzey gruplarının normalleri.
Her aday için (azaltılmış mesh üzerinde, model 5 mm kaldırılmış varsayılarak):
  overhang   : kritik açıdan yatık aşağı bakan alan (mm²)
  support    : destek hacmi tahmini = Σ izdüşüm alanı × (yüzeyin z'si + kaldırma) (mm³)
  peel       : en büyük katman kesit alanı (mm²) — ayrılma (FEP) kuvveti göstergesi
  height     : Z yüksekliği (mm) → katman sayısı / baskı süresi
Puan = ağırlıklı, adaylar arasında en küçüğe göre normalize edilmiş toplam (küçük = iyi).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import trimesh
from trimesh import transformations as tf

from .slicing.slicer import rasterize, slice_mesh


@dataclass
class OrientSettings:
    n_directions: int = 120
    n_facets: int = 12
    critical_angle: float = 45.0
    z_lift: float = 5.0
    max_faces: int = 20000
    peel_slices: int = 24
    peel_cell_mm: float = 0.5
    weights: dict = field(default_factory=lambda: {"overhang": 1.0, "support": 1.0, "peel": 1.5, "height": 0.5,
                                                   "islands": 1.0})


@dataclass
class Candidate:
    rotation: np.ndarray          # 4×4, modeli bu yöne çeviren dönüş (merkez etrafında)
    down: np.ndarray              # modelin yerel koordinatında plakaya bakacak yön
    metrics: dict
    score: float = 0.0
    parts: dict = field(default_factory=dict)  # puan bileşenleri (normalize)

    def describe(self) -> str:
        m = self.metrics
        return (f"puan {self.score:.2f} · overhang {m['overhang']:.0f} mm² · destek ~{m['support'] / 1000:.1f} cm³ · "
                f"en büyük kesit {m['peel']:.0f} mm² · yükseklik {m['height']:.1f} mm"
                + (f" · {m['islands']:.0f} ada" if "islands" in m else ""))


def fibonacci_sphere(n: int) -> np.ndarray:
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)
    theta = np.pi * (1 + 5 ** 0.5) * i
    return np.c_[np.cos(theta) * np.sin(phi), np.sin(theta) * np.sin(phi), np.cos(phi)]


def rotation_down(d) -> np.ndarray:
    """Yerel `d` yönünü −Z'ye çeviren 4×4 dönüş."""
    return trimesh.geometry.align_vectors(np.asarray(d, float), [0, 0, -1.0])


def _reduced(mesh: trimesh.Trimesh, max_faces: int) -> trimesh.Trimesh:
    if len(mesh.faces) <= max_faces:
        return mesh
    try:
        from .repair import decimate
        return decimate(mesh, target_faces=max_faces)
    except Exception:
        return mesh


def evaluate(mesh: trimesh.Trimesh, rot: np.ndarray, s: OrientSettings) -> dict:
    v = trimesh.transform_points(mesh.vertices, rot)
    v[:, 2] -= v[:, 2].min()
    tri = v[mesh.faces]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area2 = np.linalg.norm(n, axis=1)
    nz = np.divide(n[:, 2], area2, out=np.zeros_like(area2), where=area2 > 0)
    area = area2 / 2
    over = -nz > np.cos(np.radians(s.critical_angle))
    zc = tri[:, :, 2].mean(axis=1)
    overhang = float(area[over].sum())
    support = float((area[over] * -nz[over] * (zc[over] + s.z_lift)).sum())
    height = float(v[:, 2].max())
    m2 = trimesh.Trimesh(v - [v[:, 0].min() - 1, v[:, 1].min() - 1, 0], mesh.faces, process=False)
    lh = max(height / s.peel_slices, 0.05)
    sr = slice_mesh(m2, lh)
    w = int((np.ptp(v[:, 0]) + 2) / s.peel_cell_mm) + 2
    h = int((np.ptp(v[:, 1]) + 2) / s.peel_cell_mm) + 2
    buf = np.zeros((h, w), np.uint8)
    peel = 0.0
    for i in range(sr.n_layers):
        bm = rasterize(sr.layer_segments(i), (w, h), (s.peel_cell_mm, s.peel_cell_mm), out=buf)
        peel = max(peel, float(np.count_nonzero(bm)) * s.peel_cell_mm ** 2)
    return {"overhang": overhang, "support": support, "peel": peel, "height": height,
            "islands": float(count_islands(v[:, 2], mesh.edges_unique))}


def count_islands(z: np.ndarray, edges: np.ndarray, eps: float = 1e-6) -> int:
    """Aşağı doğru yerel minimum sayısı = dilimlemede kendiliğinden başlayan ada (her biri destek ister).

    Aynı yükseklikte kenarla bağlı köşeler bir grup (düz yüzey); grupta hiçbir köşenin daha alçak komşusu yoksa
    grup bir adadır. Alçak komşulu gruba bağlı düz alt yüzey (dişler arası tavan) çıkıntıdır, ada değil.
    Formware AutoOrientateOptimization.MinimizeIslandCount karşılığı.
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    a, b = edges[:, 0], edges[:, 1]
    lower = np.zeros(len(z), bool)
    lower[a[z[a] > z[b] + eps]] = True
    lower[b[z[b] > z[a] + eps]] = True
    tie = np.abs(z[a] - z[b]) <= eps
    g = coo_matrix((np.ones(tie.sum()), (a[tie], b[tie])), shape=(len(z), len(z)))
    _, label = connected_components(g, directed=False)
    used = np.zeros(len(z), bool)
    used[edges.ravel()] = True                    # kenarsız (kullanılmayan) köşe sayılmaz
    groups = np.unique(label[used])
    has_lower = np.zeros(label.max() + 1, bool)
    has_lower[label[lower]] = True
    return int((~has_lower[groups]).sum())


def candidates(mesh: trimesh.Trimesh, s: OrientSettings | None = None, top: int = 3,
               protect_faces=None, protect_weight: float = 5.0, should_stop=None) -> list[Candidate]:
    """En iyi `top` yönlendirmeyi döner (en iyi başta). Mesh yerel koordinatlarında değerlendirilir.

    protect_faces: görünür/korunacak yüzler (bool maske ya da indeks). Bir aday yönde bu yüzlerin
    destek isteyecek kadar aşağı bakan alanı "protected" metriği olarak eklenir ve ağır cezalandırılır.
    """
    s = s or OrientSettings()
    prot_n = prot_a = None
    if protect_faces is not None:
        pf = np.asarray(protect_faces)
        idx = np.nonzero(pf)[0] if pf.dtype == bool else pf.astype(int)
        if len(idx):
            prot_n = mesh.face_normals[idx]
            prot_a = mesh.area_faces[idx]
    m = _reduced(mesh, s.max_faces)
    dirs = list(fibonacci_sphere(s.n_directions))
    if len(m.facets):
        order = np.argsort(m.facets_area)[::-1][: s.n_facets]
        dirs += [m.facets_normal[i] for i in order]
    center = m.bounds.mean(axis=0)
    cands = []
    for d in dirs:
        if should_stop is not None:      # Tek tık hazırla: Durdur büyük modelde saniyelerce beklemesin
            should_stop()
        r = rotation_down(d)
        rot = tf.translation_matrix(center) @ r @ tf.translation_matrix(-center)
        met = evaluate(m, rot, s)
        if prot_n is not None:
            nz = prot_n @ rot[:3, :3].T[:, 2]
            met["protected"] = float(prot_a[-nz > np.cos(np.radians(s.critical_angle))].sum())
        cands.append(Candidate(rot, np.asarray(d, float), met))
    weights = dict(s.weights)
    if prot_n is not None:
        weights["protected"] = protect_weight
    keys = list(weights)
    mins = {k: min(c.metrics[k] for c in cands) for k in keys}
    span = {k: max(max(c.metrics[k] for c in cands) - mins[k], 1e-6) for k in keys}
    for c in cands:
        c.parts = {k: (c.metrics[k] - mins[k]) / span[k] for k in keys}
        c.score = float(sum(weights[k] * c.parts[k] for k in keys))
    cands.sort(key=lambda c: c.score)
    out: list[Candidate] = []
    for c in cands:  # birbirine çok benzeyen yönleri ele (≥ 15°)
        if all(np.degrees(np.arccos(np.clip(np.dot(c.down, o.down), -1, 1))) >= 15 for o in out):
            out.append(c)
        if len(out) == top:
            break
    return out
