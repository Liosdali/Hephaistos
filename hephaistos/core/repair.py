"""Otomatik onarım hattı (Tango 'Automatic Fix' karşılığı).

Adımlar sırayla uygulanır; her adım rapora (ne değişti) yazılır. Orijinal mesh değiştirilmez.
  1. Yakın köşeleri birleştir (STL "üçgen çorbası")
  2. Dejenere ve tekrarlı üçgenleri, kullanılmayan köşeleri sil
  3. Yüz yönlerini tutarlı yap, normalleri dışa çevir (gövde bazında)
  4. Küçük delikleri kapat
  5. Hâlâ açık/manifold olmayan gövdeleri MeshFix ile onar (gövde bazında — boşaltılmış
     modellerin iç kabuğu korunur)
  6. (isteğe bağlı) kendi kendini kesen/üst üste binen gövdeleri birleştir (manifold3d union)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import trimesh

from .analysis import Health, check


@dataclass
class RepairReport:
    before: Health
    after: Health | None = None
    steps: list[str] = field(default_factory=list)

    def log(self, msg: str) -> None:
        self.steps.append(msg)


def _clean(m: trimesh.Trimesh, rep: RepairReport, merge_tol: float) -> trimesh.Trimesh:
    v0 = len(m.vertices)
    m.merge_vertices(digits_vertex=max(0, int(-np.log10(merge_tol))))
    if len(m.vertices) != v0:
        rep.log(f"{v0 - len(m.vertices)} çakışık köşe birleştirildi")
    f0 = len(m.faces)
    m.update_faces(m.nondegenerate_faces(height=1e-9))
    if len(m.faces) != f0:
        rep.log(f"{f0 - len(m.faces)} dejenere üçgen silindi")
    f0 = len(m.faces)
    m.update_faces(m.unique_faces())
    if len(m.faces) != f0:
        rep.log(f"{f0 - len(m.faces)} tekrarlı üçgen silindi")
    m.remove_unreferenced_vertices()
    return m


def _orient(body: trimesh.Trimesh) -> trimesh.Trimesh:
    trimesh.repair.fix_winding(body)
    if body.is_watertight and body.volume < 0:
        body.invert()
    return body


def _meshfix(body: trimesh.Trimesh) -> trimesh.Trimesh:
    import pymeshfix
    v, f = pymeshfix.clean_from_arrays(np.asarray(body.vertices), np.asarray(body.faces))
    return trimesh.Trimesh(v, f, process=True)


def _shells_orientation(m: trimesh.Trimesh) -> trimesh.Trimesh:
    """Gövdeleri ayrı yönlendirir; içte kalan kabukları (boşaltma) içe baktırır."""
    bodies = m.split(only_watertight=False)
    if len(bodies) <= 1:
        return _orient(m)
    bodies = [_orient(b) for b in bodies]
    # Bir kapalı gövde başka bir kapalı gövdenin içindeyse (boşaltma iç kabuğu) ters çevrilmeli
    closed = [b for b in bodies if b.is_watertight]
    for b in closed:
        pt = b.vertices[0]
        inside = sum(1 for o in closed if o is not b and o.bounding_box.contains([pt])[0] and o.contains([pt])[0])
        if inside % 2 == 1 and b.volume > 0:
            b.invert()
    return trimesh.util.concatenate(bodies)


def repair(mesh: trimesh.Trimesh, merge_tol: float = 1e-5, max_hole_fill: bool = True,
           meshfix: bool = True, make_solid: bool = False) -> tuple[trimesh.Trimesh, RepairReport]:
    rep = RepairReport(before=check(mesh))
    m = mesh.copy()
    m = _clean(m, rep, merge_tol)

    before_wt = m.is_watertight
    if max_hole_fill and not before_wt:
        h0 = check(m).holes
        trimesh.repair.fill_holes(m)
        h1 = check(m).holes
        if h1 < h0:
            rep.log(f"{h0 - h1} delik kapatıldı")

    if meshfix:
        bodies = m.split(only_watertight=False)
        fixed, n_fixed = [], 0
        for b in bodies:
            if b.is_watertight and b.is_winding_consistent:
                fixed.append(b)
                continue
            try:
                fb = _meshfix(b)
                if len(fb.faces) >= 0.5 * len(b.faces):
                    fixed.append(fb)
                    n_fixed += 1
                else:  # MeshFix gövdeyi aşırı küçülttüyse dokunma
                    fixed.append(b)
            except Exception:
                fixed.append(b)
        if n_fixed:
            rep.log(f"{n_fixed} gövde MeshFix ile onarıldı")
            m = trimesh.util.concatenate(fixed)

    inv_before = check(m)
    m = _shells_orientation(m)
    h = check(m)
    if (not inv_before.winding_consistent and h.winding_consistent) or (inv_before.inverted and not h.inverted):
        rep.log("yüz yönleri düzeltildi, normaller dışa çevrildi")

    if make_solid:
        try:
            import manifold3d as mf
            parts = [mf.Manifold(mf.Mesh(np.asarray(b.vertices, np.float32), np.asarray(b.faces, np.uint32)))
                     for b in m.split(only_watertight=True)]
            if len(parts) > 1:
                u = mf.Manifold.batch_boolean(parts, mf.OpType.Add)
                out = u.to_mesh()
                m = trimesh.Trimesh(out.vert_properties[:, :3], out.tri_verts, process=True)
                rep.log(f"{len(parts)} gövde tek katıya birleştirildi")
        except Exception as ex:  # birleştirme isteğe bağlı; başarısızlık onarımı bozmasın
            rep.log(f"birleştirme atlandı: {ex}")

    rep.after = check(m)
    if not rep.steps:
        rep.log("sorun bulunamadı")
    return m, rep


def decimate(mesh: trimesh.Trimesh, target_faces: int | None = None, ratio: float | None = None) -> trimesh.Trimesh:
    """Mesh azaltma (Tango 'mesh reduction'): VTK quadric decimation, sınırlar korunur.

    target_faces veya ratio (kalacak oran 0..1) verilir.
    """
    import pyvista as pv

    n = len(mesh.faces)
    if target_faces is None:
        if ratio is None:
            raise ValueError("target_faces veya ratio gerekli")
        target_faces = int(n * ratio)
    if target_faces >= n:
        return mesh.copy()
    faces = np.hstack([np.full((n, 1), 3), mesh.faces]).ravel()
    pd = pv.PolyData(np.asarray(mesh.vertices, float), faces)
    red = pd.decimate(1.0 - target_faces / n)
    out = trimesh.Trimesh(red.points, red.faces.reshape(-1, 4)[:, 1:], process=True)
    return out


def filter_small_shells(mesh: trimesh.Trimesh, min_volume: float = 0.5, min_faces: int = 4,
                        keep_inner: bool = True) -> tuple[trimesh.Trimesh, int]:
    """Küçük/serbest kabukları (kırıntı, tarama gürültüsü) siler. Döner: (mesh, silinen sayısı).

    keep_inner=True: ters yönlü (iç/boşaltma) kabuklar hacmi küçük olsa da korunur.
    """
    bodies = mesh.split(only_watertight=False, repair=False)  # repair=True iç kabuk yönünü bozar
    keep, removed = [], 0
    for b in bodies:
        vol = b.volume if b.is_watertight else 0.0
        if keep_inner and b.is_watertight and vol < 0:
            keep.append(b)
        elif len(b.faces) < min_faces or abs(vol) < min_volume:
            removed += 1
        else:
            keep.append(b)
    if not removed:
        return mesh.copy(), 0
    return trimesh.util.concatenate(keep), removed
