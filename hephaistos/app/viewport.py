"""3D görünüm: plaka, yapı hacmi, modeller ve destekler (PyVista/VTK)."""
from __future__ import annotations

import numpy as np
import pyvista as pv
import trimesh
from pyvistaqt import QtInteractor

from . import theme


def to_pv(mesh: trimesh.Trimesh) -> pv.PolyData:
    faces = np.hstack([np.full((len(mesh.faces), 1), 3), mesh.faces]).astype(np.int64).ravel()
    return pv.PolyData(np.asarray(mesh.vertices, dtype=np.float64), faces)


class Viewport(QtInteractor):
    """Tango düzenindeki merkez 3D görünüm."""

    def __init__(self, parent, build_volume: tuple[float, float, float]):
        super().__init__(parent)
        self.vol = np.asarray(build_volume, dtype=float)
        self._actors: dict[int, list] = {}
        self.set_background(theme.BG)
        self.enable_anti_aliasing("ssaa") if hasattr(self, "enable_anti_aliasing") else None
        self._draw_plate()
        self.add_camera_orientation_widget() if hasattr(self, "add_camera_orientation_widget") else None
        self.view("iso")

    # -- sahne iskeleti
    def _draw_plate(self) -> None:
        x, y, z = self.vol
        plate = pv.Plane(center=(x / 2, y / 2, -0.01), direction=(0, 0, 1), i_size=x, j_size=y)
        self.add_mesh(plate, color=theme.PLATE, ambient=0.6, diffuse=0.4, pickable=False, name="plate")
        step = 10.0
        lines = []
        for gx in np.arange(0, x + 1e-6, step):
            lines.append(((gx, 0, 0), (gx, y, 0)))
        for gy in np.arange(0, y + 1e-6, step):
            lines.append(((0, gy, 0), (x, gy, 0)))
        pts = np.array([p for seg in lines for p in seg])
        grid = pv.line_segments_from_points(pts)
        self.add_mesh(grid, color=theme.GRID, line_width=1, pickable=False, name="grid")
        box = pv.Box(bounds=(0, x, 0, y, 0, z)).extract_all_edges()
        self.add_mesh(box, color=theme.VOLUME, line_width=1, pickable=False, name="volume")
        self.add_point_labels([(x / 2, -6, 0)], ["ÖN"], font_size=12, text_color="#9a9a9a",
                              shape=None, show_points=False, always_visible=True, name="front")

    def set_volume(self, build_volume) -> None:
        """Yazıcı değişince plakayı, ızgarayı ve hacim kutusunu yeniden çizer."""
        self.vol = np.asarray(build_volume, dtype=float)
        for name in ("plate", "grid", "volume", "front"):
            self.remove_actor(name)
        self._draw_plate()
        self.render()

    _select_cb = None

    def enable_selection(self, callback) -> None:
        """Varsayılan etkileşim: sol tık nesneyi seçer → callback(nesne_id). Araç seçimleri bunu geçici kapatır."""
        self._select_cb = callback
        self.disable_picking()

        def picked(actor):
            name = actor.GetObjectName() if hasattr(actor, "GetObjectName") else ""
            oid = next((k for k, acts in self._actors.items() if any(a is actor for a in acts)), None)
            callback(oid)

        self.enable_mesh_picking(callback=picked, use_actor=True, show=False, show_message=False,
                                 left_clicking=True)

    def set_selected(self, ids) -> None:
        """Seçili nesneleri yeniden kurmadan renklendirir (çıkıntı boyalı aktörlere dokunmaz)."""
        for oid, acts in self._actors.items():
            a = acts[0]
            if a.mapper is not None and a.mapper.scalar_visibility:
                continue
            a.prop.color = theme.MODEL_SELECTED if oid in ids else theme.MODEL
        self.render()

    def start_picking(self, callback) -> None:
        """Sol tıkla yüzey noktası seçimi (destek elle düzenleme)."""
        self.disable_picking()
        self.enable_surface_point_picking(callback=callback, show_point=False, show_message=False,
                                          left_clicking=True)

    def stop_picking(self) -> None:
        self.disable_picking()
        if self._select_cb is not None:
            self.enable_selection(self._select_cb)

    def show_measure(self, points) -> None:
        """Ölçüm noktaları (küre) ve aralarındaki çizgi."""
        for name in ("m_pts", "m_line"):
            self.remove_actor(name)
        if points:
            self.add_points(np.asarray(points), color=theme.ACCENT, point_size=12, render_points_as_spheres=True,
                            name="m_pts", pickable=False)
        if len(points) == 2:
            self.add_mesh(pv.Line(points[0], points[1]), color=theme.ACCENT, line_width=3, name="m_line",
                          pickable=False)
        self.render()

    # -- nesneler
    def set_object(self, oid: int, mesh: trimesh.Trimesh, supports: trimesh.Trimesh | None = None,
                   selected: bool = False, overhang=None) -> None:
        """`overhang`: üçgen başına bool (destek isteyen yüzler) → vurgu renginde boyanır."""
        self.remove_object(oid)
        base = theme.MODEL_SELECTED if selected else theme.MODEL
        if overhang is not None and np.any(overhang):
            pm = to_pv(mesh)
            pm.cell_data["oh"] = np.asarray(overhang, np.uint8)
            from matplotlib.colors import ListedColormap
            actors = [self.add_mesh(pm, scalars="oh", cmap=ListedColormap([base, theme.ACCENT]), clim=(0, 1),
                                    show_scalar_bar=False, smooth_shading=False, specular=0.25,
                                    name=f"obj{oid}")]
        else:
            actors = [self.add_mesh(to_pv(mesh), color=base, smooth_shading=True, specular=0.25,
                                    specular_power=20, name=f"obj{oid}")]
        if supports is not None and len(supports.faces):
            actors.append(self.add_mesh(to_pv(supports), color=theme.SUPPORT, smooth_shading=True,
                                        name=f"sup{oid}"))
        self._actors[oid] = actors
        self.render()

    def remove_object(self, oid: int) -> None:
        for a in self._actors.pop(oid, []):
            self.remove_actor(a)

    def clear_objects(self) -> None:
        for oid in list(self._actors):
            self.remove_object(oid)

    # -- kamera (Tango kısayolları: 1/7 ön, 2 alt, 4 sol, 5 izometrik, 6 sağ, 8 üst, 9 arka)
    def view(self, name: str) -> None:
        x, y, z = self.vol
        c = np.array([x / 2, y / 2, z * 0.08])
        d = max(x, y) * 1.25
        dirs = {
            "front": (0, -1, 0.35), "back": (0, 1, 0.35), "left": (-1, 0, 0.35), "right": (1, 0, 0.35),
            "top": (0, -0.001, 1), "bottom": (0, 0.001, -1), "iso": (0.45, -1, 0.75),
        }
        v = np.asarray(dirs[name], dtype=float)
        v /= np.linalg.norm(v)
        self.camera_position = [tuple(c + v * d), tuple(c), (0, 0, 1)]
        self.render()
