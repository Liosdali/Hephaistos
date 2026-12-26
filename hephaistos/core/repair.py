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


NO_ISSUE = "sorun bulunamadı"


@dataclass
class RepairReport:
    before: Health
    after: Health | None = None
    steps: list[str] = field(default_factory=list)

    def log(self, msg: str) -> None:
        self.steps.append(msg)

    @property
    def changed(self) -> bool:
        return self.steps != [NO_ISSUE]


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


def fill_loops(mesh: trimesh.Trimesh, max_loop: int = 400) -> int:
    """Sınır kenar döngülerini merkezden yelpaze üçgenlemeyle kapatır (yön tutarlı). Kapatılan delik sayısı."""
    from .analysis import edge_keys
    d = mesh.edges  # yönlü, üçgen başına 3
    keys = edge_keys(np.sort(d, axis=1), len(mesh.vertices))
    _, inv, cnt = np.unique(keys, return_inverse=True, return_counts=True)
    bd = d[cnt[inv] == 1]
    if not len(bd):
        return 0
    out_edges: dict[int, list[int]] = {}
    for a, b in bd:  # delik kenarı ters yönde dolaşılır: b → a
        out_edges.setdefault(int(b), []).append(int(a))
    verts = [mesh.vertices]
    faces = [mesh.faces]
    n = len(mesh.vertices)
    filled = 0
    loops: list[list[int]] = []
    for start in list(out_edges):
        while out_edges.get(start):
            loop = [start]
            pos = {start: 0}
            cur = out_edges[start].pop()
            ok = True
            while cur != start:
                if cur in pos:  # sıkışma köşesi: aradaki alt döngüyü ayır, ayrı kapat
                    i = pos[cur]
                    sub = loop[i:]
                    if len(sub) >= 3:
                        loops.append(sub)
                    for v in loop[i + 1:]:
                        pos.pop(v, None)
                    loop = loop[:i + 1]
                else:
                    pos[cur] = len(loop)
                    loop.append(cur)
                if not out_edges.get(cur) or len(loop) > max_loop:
                    ok = False
                    break
                cur = out_edges[cur].pop()
            if ok and len(loop) >= 3:
                loops.append(loop)
    for loop in loops:
        c = mesh.vertices[loop].mean(axis=0)
        verts.append(c[None])
        ci = n
        n += 1
        L = len(loop)
        faces.append(np.array([[loop[i], loop[(i + 1) % L], ci] for i in range(L)]))
        filled += 1
    if filled:
        new = trimesh.Trimesh(np.vstack(verts), np.vstack(faces), process=False)
        mesh.vertices, mesh.faces = new.vertices, new.faces
    return filled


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
    # Bir kapalı gövde başka bir kapalı gövdenin tümüyle içindeyse (boşaltma iç kabuğu) ters çevrilmeli;
    # kısmen örtüşen gövdeler (çok parçalı figür) dolu kalır
    closed = [b for b in bodies if b.is_watertight]
    for b in closed:
        # shortcut: 64 örnek köşe + 6 uç nokta; daha ince bir taşma kaçarsa örnek sayısını artır
        v = b.vertices
        pts = v[np.r_[np.linspace(0, len(v) - 1, min(len(v), 64)).astype(int), v.argmin(axis=0), v.argmax(axis=0)]]
        inside = sum(1 for o in closed if o is not b and (o.bounds[0] <= b.bounds[0]).all()
                     and (b.bounds[1] <= o.bounds[1]).all() and o.contains(pts).all())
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
        f0 = len(m.faces)
        trimesh.repair.fill_holes(m)          # 3–4 kenarlı delikleri tam yeniden kurar
        n = fill_loops(m)                      # kalan büyük döngüler: merkezden yelpaze
        if n or len(m.faces) != f0:
            rep.log(f"{max(n, 1)} delik kapatıldı")

    # Yerel onarım: manifold olmayan kenarların çevresini (2 halka) kesip deliği kapat — MeshFix'ten çok hızlı
    from .analysis import nonmanifold_faces
    bad = nonmanifold_faces(m)
    if len(bad):
        ring = set(bad.tolist())
        adj = m.face_adjacency
        for _ in range(2):
            sel = np.isin(adj, list(ring)).any(axis=1)
            ring |= set(adj[sel].ravel().tolist())
        keep = np.ones(len(m.faces), bool)
        keep[list(ring)] = False
        local = m.copy()
        local.update_faces(keep)
        local.remove_unreferenced_vertices()
        fill_loops(local)
        if local.is_watertight and local.is_winding_consistent:
            rep.log(f"{len(bad)} manifold olmayan bölge yerel olarak onarıldı")
            m = local

    if meshfix and not (m.is_watertight and m.is_winding_consistent):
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

    wc0 = m.is_winding_consistent
    inv0 = m.is_watertight and m.volume < 0
    m = _shells_orientation(m)
    if (not wc0 and m.is_winding_consistent) or (inv0 and not (m.is_watertight and m.volume < 0)):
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
        rep.log(NO_ISSUE)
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
        vol = b.volume if b.is_watertight else float(np.prod(b.extents))   # açık gövdenin hacmi yok: kutusu
        if keep_inner and b.is_watertight and vol < 0:
            keep.append(b)
        elif len(b.faces) < min_faces or abs(vol) < min_volume:
            removed += 1
        else:
            keep.append(b)
    if not removed or not keep:          # hepsi küçükse (yanlış birim) model silinmez
        return mesh.copy(), 0
    return trimesh.util.concatenate(keep), removed
