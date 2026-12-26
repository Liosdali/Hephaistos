"""3D görünüm: plaka, yapı hacmi, modeller ve destekler (PyVista/VTK)."""
from __future__ import annotations

import numpy as np
import pyvista as pv
import trimesh
from PySide6.QtCore import QElapsedTimer, Qt, QTimer
from PySide6.QtCore import QRect, QSize
from PySide6.QtWidgets import QRubberBand, QToolButton
from pyvistaqt import QtInteractor
from vtkmodules.vtkInteractionStyle import vtkInteractorStyleUser

from . import theme
from .theme import SUPPORT_SELECTED
from .camera_rig import Turntable, smoothstep, tween
from .view_cube import ViewCube

ANIM_MS = 350          # görünüm geçişi (küp, ⌂, 1–9 tuşları, çift tık)
PLATE_GAP = 30.0       # yan yana plakalar arası (mm); docs/superpowers/specs/2026-11-28-coklu-plaka-y2-design.md
PICK_MARGIN = 10.0     # tıklanan nokta etkin plakanın bu kadar dışındaysa başka plakaya aittir
CLICK_PX = 4.0         # bundan az sürükleme tıklama sayılır


def ray_plane(o, d, po, n):
    """Işın (o + t·d, t > 0) ile düzlemin (po, n) kesişimi; paralel ya da arkadaysa None."""
    den = float(np.dot(n, d))
    if abs(den) < 1e-9:
        return None
    t = float(np.dot(n, np.asarray(po, float) - o)) / den
    return o + d * t if t > 0 else None


def to_pv(mesh: trimesh.Trimesh) -> pv.PolyData:
    faces = np.hstack([np.full((len(mesh.faces), 1), 3), mesh.faces]).astype(np.int64).ravel()
    return pv.PolyData(np.asarray(mesh.vertices, dtype=np.float64), faces)


class Viewport(QtInteractor):
    """Tango düzenindeki merkez 3D görünüm."""

    def __init__(self, parent, build_volume: tuple[float, float, float]):
        super().__init__(parent)
        self.vol = np.asarray(build_volume, dtype=float)
        self._actors: dict[int, list] = {}
        self._pick_meshes: dict[int, list] = {}   # çift tık / zemin tıklaması için: [(mesh, öteleme)]
        self._obj_plate: dict[int, int] = {}
        self._sigs: dict[int, object] = {}
        self._paint: dict[int, object] = {}          # desteksiz bölge boyası (nesne kimliği → aktör)
        self._selected: set = set()
        self._see_through = None       # Kes önizlemesi: bu nesne yarı saydam, içindeki bağlantılar görünsün
        self.plate_count = 1
        self.active_plate = 0
        self.on_plate_clicked = None              # callback(plaka): başka plakanın zeminine tıklandı
        self.set_background(theme.BG)
        self.enable_anti_aliasing("ssaa") if hasattr(self, "enable_anti_aliasing") else None
        # döner tabla (docs/superpowers/specs/2026-11-28-dondurme-b-design.md): VTK kamerayı kendisi
        # döndürmez; fare olayları aşağıda Turntable'a verilir. Seçim/tıklama gözlemcileri etkilenmez.
        self._user_style = vtkInteractorStyleUser()
        self._ensure_style()
        self._drag: dict | None = None
        self._anim: tuple | None = None
        self._anim_clock = QElapsedTimer()
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._anim_step)
        # görünüm küpü + ⌂: diğer kaplamalar gibi kapsayıcıda (yerleşimi MainWindow._place_overlays yapar)
        host = parent if parent is not None else self
        self.cube = ViewCube(host)
        self.cube.setFixedSize(92, 92)
        self.cube.face_clicked.connect(self.view)
        self.home_btn = QToolButton(host, objectName="tool")
        self.home_btn.setText("⌂")
        self.home_btn.setToolTip("Görünümü sıfırla (izometrik · 5)")
        self.home_btn.setFixedSize(32, 26)
        self.home_btn.clicked.connect(lambda: self.view("iso"))
        self.ortho_btn = QToolButton(host, objectName="tool")
        self.ortho_btn.setText("◫")
        self.ortho_btn.setCheckable(True)
        self.ortho_btn.setToolTip("Dik izdüşüm: perspektifsiz, ölçüler bozulmaz (V)")
        self.ortho_btn.setFixedSize(32, 26)
        self.ortho_btn.toggled.connect(self.set_ortho)
        self._draw_plates()
        self.view("iso", animate=False)

    def place_overlays(self, host_width: int) -> None:
        """Küp sağ üstte, ⌂ altında (kesit kaydırıcısıyla çakışmayacak şekilde solda)."""
        self.cube.move(host_width - 102, 10)
        self.home_btn.move(host_width - 72, 106)
        self.ortho_btn.move(host_width - 106, 106)
        self.cube.raise_()
        self.home_btn.raise_()
        self.ortho_btn.raise_()

    def set_ortho(self, on: bool) -> None:
        """Dik izdüşüm (Lychee 'orthographic'): paralel izdüşüm, ölçek döner tabla uzaklığından (yakınlaştırma aynı)."""
        if self.ortho_btn.isChecked() != on:
            self.ortho_btn.setChecked(on)          # toggled → buraya yeniden girer
            return
        self.camera.SetParallelProjection(bool(on))
        self._apply(self.rig())

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        if self.cube.parent() is self:   # kapsayıcısız kullanım (testler)
            self.place_overlays(self.width())

    # -- döner tabla kamera
    def _ensure_style(self) -> None:
        it = self.iren.interactor
        if it.GetInteractorStyle() is not self._user_style:
            it.SetInteractorStyle(self._user_style)

    def rig(self) -> Turntable:
        """Gerçek kameradan okunan döner tabla durumu (dış kod kamerayı değiştirse de tutarlı)."""
        return Turntable.from_camera(self.camera.position, self.camera.focal_point)

    def _apply(self, rig: Turntable) -> None:
        pos, focal, up = rig.camera()
        # PyVista'nın özelliği: "kamera ayarlandı" bayrağını da koyar (yoksa ilk çizimde varsayılana döner)
        self.camera_position = [tuple(pos), tuple(focal), up]
        if self.camera.GetParallelProjection():
            import math
            self.camera.SetParallelScale(rig.dist * math.tan(math.radians(self.camera.GetViewAngle() / 2)))
        self.renderer.ResetCameraClippingRange()
        self.cube.set_orientation(rig.az, rig.el)
        self.render()

    def animating(self) -> bool:
        return self._anim is not None

    def _animate_to(self, to: Turntable) -> None:
        self._anim = (self.rig(), to)
        self._anim_clock.start()
        self._anim_timer.start()

    def _stop_anim(self) -> None:
        self._anim = None
        self._anim_timer.stop()

    def _anim_step(self) -> None:
        if self._anim is None:
            self._anim_timer.stop()
            return
        a, b = self._anim
        t = min(1.0, self._anim_clock.elapsed() / ANIM_MS)
        self._apply(tween(a, b, smoothstep(t)))
        if t >= 1.0:
            self._stop_anim()

    def screen_ray(self, xy) -> tuple[np.ndarray, np.ndarray]:
        """Ekran noktasından (mantıksal piksel) dünyaya ışın: (başlangıç, birim yön). Perspektif kamera."""
        cam = self.renderer.GetActiveCamera()
        pos, focal = np.array(cam.GetPosition()), np.array(cam.GetFocalPoint())
        fwd = (focal - pos) / np.linalg.norm(focal - pos)
        up = np.array(cam.GetViewUp())
        right = np.cross(fwd, up)
        right /= np.linalg.norm(right)
        up = np.cross(right, fwd)
        w, h = max(1, self.width()), max(1, self.height())
        t = np.tan(np.radians(cam.GetViewAngle()) / 2)
        nx, ny = 2 * xy[0] / w - 1, 1 - 2 * xy[1] / h
        d = fwd + right * nx * t * (w / h) + up * ny * t
        return pos, d / np.linalg.norm(d)

    def project_points(self, pts) -> np.ndarray:
        """Dünya noktaları → ekran (mantıksal piksel, sol üst köken); screen_ray'in tersi. Dik izdüşümde de."""
        cam = self.renderer.GetActiveCamera()
        pos, focal = np.array(cam.GetPosition()), np.array(cam.GetFocalPoint())
        fwd = (focal - pos) / np.linalg.norm(focal - pos)
        up = np.array(cam.GetViewUp())
        right = np.cross(fwd, up)
        right /= np.linalg.norm(right)
        up = np.cross(right, fwd)
        w, h = max(1, self.width()), max(1, self.height())
        v = np.asarray(pts, float).reshape(-1, 3) - pos
        if cam.GetParallelProjection():
            s = cam.GetParallelScale()
            nx, ny = (v @ right) / (s * w / h), (v @ up) / s
        else:
            t = np.tan(np.radians(cam.GetViewAngle()) / 2)
            z = np.maximum(v @ fwd, 1e-9)
            nx, ny = (v @ right) / (z * t * (w / h)), (v @ up) / (z * t)
        return np.column_stack([(nx + 1) / 2 * w, (1 - ny) / 2 * h])

    def show_support_selection(self, lines, plate: int = 0) -> None:
        """Seçili destekler (plaka koordinatında çoklu çizgiler) sarı kalın çizgi + uçta küre olarak."""
        self.clear_support_selection(render=False)
        off = np.array([self.plate_offset(plate), 0.0, 0.0])
        lines = [np.asarray(ln, float) + off for ln in lines if len(ln) >= 2]
        if lines:
            poly = pv.merge([pv.MultipleLines(ln) for ln in lines]) if len(lines) > 1 else pv.MultipleLines(lines[0])
            self.add_mesh(poly, color=SUPPORT_SELECTED, line_width=6, render_lines_as_tubes=True, pickable=False,
                          name="sup_sel", reset_camera=False)
            self.add_points(np.array([ln[0] for ln in lines]), color=SUPPORT_SELECTED, point_size=11,
                            render_points_as_spheres=True, pickable=False, name="sup_sel_tips", reset_camera=False)
        self.render()

    def clear_support_selection(self, render: bool = True) -> None:
        for name in ("sup_sel", "sup_sel_tips"):
            self.remove_actor(name, render=False)
        if render:
            self.render()

    def pick(self, xy) -> tuple[np.ndarray | None, int | None]:
        """Ekran noktasının altındaki en yakın model/destek yüzey noktası (plaka hariç) ve nesnesinin kimliği."""
        from ..core.supports.raycast import caster
        o, d = self.screen_ray(xy)
        best, hit, oid = np.inf, None, None
        for key, meshes in self._pick_meshes.items():
            for m, off in meshes:
                t = caster(m).first_hit((o - (off, 0, 0))[None], d[None])[0]
                if t < best:
                    best, hit, oid = t, o + d * t, key
        return hit, oid

    def pick_surface(self, xy) -> np.ndarray | None:
        return self.pick(xy)[0]

    def pixel_size_at(self, point) -> float:
        """Noktanın derinliğinde bir ekran pikselinin dünya boyu (mm): tıklama toleransı ekrana göre olsun."""
        cam = self.renderer.GetActiveCamera()
        h = max(1, self.height())
        if cam.GetParallelProjection():
            return 2 * cam.GetParallelScale() / h
        d = float(np.linalg.norm(np.asarray(point, float) - np.array(cam.GetPosition())))
        return 2 * d * np.tan(np.radians(cam.GetViewAngle()) / 2) / h

    def set_pivot_at(self, xy) -> bool:
        """Ekran noktasının altındaki model yüzeyi dönüş merkezi olur (yumuşak geçiş). Boşlukta False."""
        p = self.pick_surface(xy)
        if p is None:
            return False
        cur = self.rig()
        to = Turntable(p, cur.az, cur.el, max(40.0, min(float(np.linalg.norm(np.array(self.camera.position) - p)),
                                                         cur.dist * 0.6)))
        self._animate_to(to)
        return True

    # fırça (destek boyama): brush_cb(nokta_plaka|None, sil: bool, bitti: bool) — Ctrl+sürükle, Ctrl+Shift = sil
    brush_cb = None
    _brush = None
    # tık işleme (pyvista seçme gözlemcileri yerine): nokta seçimi açıksa _point_cb, değilse nesne seçimi
    _point_cb = None
    last_pick_oid = None
    # destek seçimi (tasarım A): Shift+sürükle kutu → box_cb((x0, y0, x1, y1), ekle: bool); tuşlar → key_cb
    box_cb = None
    key_cb = None
    _box = None

    def _brush_at(self, pos) -> None:
        p, self.last_pick_oid = self.pick((pos.x(), pos.y()))
        local = self.to_plate(p) if p is not None else None
        if local is not None:
            self.brush_cb(local, self._brush["erase"], False)

    def mousePressEvent(self, ev) -> None:
        self._stop_anim()
        self._ensure_style()
        if self.brush_cb is not None and ev.button() == Qt.LeftButton and ev.modifiers() & Qt.ControlModifier:
            self._brush = {"erase": bool(ev.modifiers() & Qt.ShiftModifier)}
            self._brush_at(ev.position())
            return                      # yörünge/nokta seçimi yok
        if self.box_cb is not None and ev.button() == Qt.LeftButton and ev.modifiers() & Qt.ShiftModifier:
            start = ev.position().toPoint()
            band = QRubberBand(QRubberBand.Rectangle, self)
            band.setGeometry(QRect(start, QSize()))
            band.show()
            self._box = {"start": start, "band": band, "add": bool(ev.modifiers() & Qt.ControlModifier)}
            return                      # kutu seçimi: yörünge yok
        if ev.button() in (Qt.LeftButton, Qt.RightButton, Qt.MiddleButton):
            self._drag = {"btn": ev.button(), "pos": ev.position(), "start": ev.position(), "rig": self.rig()}
        super().mousePressEvent(ev)   # seçim/nokta seçme gözlemcileri

    def mouseMoveEvent(self, ev) -> None:
        if self._brush is not None:
            self._brush_at(ev.position())
            return
        if self._box is not None:
            self._box["band"].setGeometry(QRect(self._box["start"], ev.position().toPoint()).normalized())
            return
        d = self._drag
        if d is not None:
            p = ev.position()
            dx, dy = p.x() - d["pos"].x(), p.y() - d["pos"].y()
            d["pos"] = p
            if d["btn"] == Qt.LeftButton:
                d["rig"].orbit(dx, dy, snap=bool(ev.modifiers() & Qt.ShiftModifier))
            else:
                d["rig"].pan(dx, dy)
            self._apply(d["rig"])
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev) -> None:
        if self._brush is not None:
            erase, self._brush = self._brush["erase"], None
            self.brush_cb(None, erase, True)
            return
        if self._box is not None:
            box, self._box = self._box, None
            r = QRect(box["start"], ev.position().toPoint()).normalized()
            box["band"].hide()
            box["band"].deleteLater()
            if r.width() + r.height() >= CLICK_PX and self.box_cb is not None:
                self.box_cb((r.left(), r.top(), r.right(), r.bottom()), box["add"])
            return
        d, self._drag = self._drag, None
        super().mouseReleaseEvent(ev)
        if d is not None and d["btn"] == Qt.LeftButton:
            p, s = ev.position(), d["start"]
            if abs(p.x() - s.x()) + abs(p.y() - s.y()) < CLICK_PX:
                self._click((p.x(), p.y()))

    def _click(self, xy) -> None:
        """Sürüklemesiz sol tık: nokta seçimi (elle düzenleme, ölçüm) ya da nesne seçimi ya da plaka zemini."""
        point, oid = self.pick(xy)
        self.last_pick_oid = oid
        if self._point_cb is not None and self._pick_plane is not None:
            po, n, plate = self._pick_plane            # Kes: tık model yüzeyine değil kesme düzlemine düşer
            o, d = self.screen_ray(xy)
            point = ray_plane(o, d, np.asarray(po, float) + (self.plate_offset(plate), 0.0, 0.0), n)
        if self._point_cb is not None:
            self._point_cb(point)
            return
        if oid is not None and self._select_cb is not None:
            self._select_cb(oid)
            return
        self._floor_click(xy)

    def keyPressEvent(self, ev) -> None:
        """Destek seçiminde Delete / Ctrl+A (görünüm odaktayken); diğer tuşlar VTK'ya."""
        if self.key_cb is not None and self.key_cb(ev.key(), ev.modifiers()):
            ev.accept()
            return
        super().keyPressEvent(ev)

    def _floor_click(self, xy) -> None:
        """Sürüklemesiz tık bir nesneye değil de başka bir plakanın zeminine geldiyse o plakayı bildir."""
        if self.on_plate_clicked is None or self.pick_surface(xy) is not None:
            return
        o, d = self.screen_ray(xy)
        if abs(d[2]) < 1e-9 or -o[2] / d[2] <= 0:
            return
        i = self.plate_at(o + d * (-o[2] / d[2]))
        if i is not None and i != self.active_plate:
            self.on_plate_clicked(i)

    def mouseDoubleClickEvent(self, ev) -> None:
        # önce Qt/VTK işlesin: varsayılan uygulama mousePressEvent'i çağırır, o da geçişi durdurur
        super().mouseDoubleClickEvent(ev)
        if ev.button() == Qt.LeftButton:
            self.set_pivot_at((ev.position().x(), ev.position().y()))

    def wheelEvent(self, ev) -> None:
        self._stop_anim()
        r = self.rig()
        r.zoom(-ev.angleDelta().y() / 120.0 * 100.0)
        self._apply(r)
        ev.accept()

    # -- sahne iskeleti: plakalar +X yönünde yan yana (Y2), etkin plaka odakta
    def plate_offset(self, i: int) -> float:
        return float(i) * (float(self.vol[0]) + PLATE_GAP)

    def plate_at(self, p) -> int | None:
        """Dünya noktasının (z yok sayılır) üstünde durduğu plaka."""
        x, y = float(p[0]), float(p[1])
        for i in range(self.plate_count):
            off = self.plate_offset(i)
            if off <= x <= off + self.vol[0] and 0 <= y <= self.vol[1]:
                return i
        return None

    def _plate_names(self, count: int) -> list[str]:
        return [f"{k}{i}" for i in range(count) for k in ("plate", "grid", "volume")] + \
            ["labels", "label_active", "border"]

    def _draw_plates(self) -> None:
        x, y, z = self.vol
        step = 10.0
        lines = [((gx, 0, 0), (gx, y, 0)) for gx in np.arange(0, x + 1e-6, step)] + \
                [((0, gy, 0), (x, gy, 0)) for gy in np.arange(0, y + 1e-6, step)]
        grid = pv.line_segments_from_points(np.array([q for seg in lines for q in seg]))
        box = pv.Box(bounds=(0, x, 0, y, 0, z)).extract_all_edges()
        for i in range(self.plate_count):
            off = self.plate_offset(i)
            plate = pv.Plane(center=(off + x / 2, y / 2, -0.01), direction=(0, 0, 1), i_size=x, j_size=y)
            self.add_mesh(plate, color=theme.PLATE, ambient=0.6, diffuse=0.4, pickable=False, name=f"plate{i}")
            self.add_mesh(grid.translate((off, 0, 0), inplace=False), color=theme.GRID, line_width=1,
                          pickable=False, name=f"grid{i}")
            self.add_mesh(box.translate((off, 0, 0), inplace=False), color=theme.VOLUME, line_width=1,
                          pickable=False, name=f"volume{i}")
        self._style_plates()

    def _style_plates(self) -> None:
        x, y, _ = self.vol
        for i in range(self.plate_count):
            on = i == self.active_plate
            self.actors[f"plate{i}"].prop.color = theme.PLATE if on else theme.PLATE_DIM
            self.actors[f"grid{i}"].prop.color = theme.GRID if on else theme.GRID_DIM
            self.actors[f"volume{i}"].prop.color = theme.VOLUME if on else theme.VOLUME_DIM
        for name in ("labels", "label_active", "border"):
            self.remove_actor(name)
        others = [i for i in range(self.plate_count) if i != self.active_plate]
        if others:
            self.add_point_labels([(self.plate_offset(i) + x / 2, -8, 0) for i in others],
                                  [f"Plaka {i + 1}" for i in others], font_size=12, text_color="#6a6a6a",
                                  shape=None, show_points=False, always_visible=True, name="labels")
        off = self.plate_offset(self.active_plate)
        self.add_point_labels([(off + x / 2, -8, 0)], [f"Plaka {self.active_plate + 1}"], font_size=12,
                              text_color=theme.ACCENT, shape=None, show_points=False, always_visible=True,
                              name="label_active")
        if self.plate_count > 1:   # tek plakada kenar çizgisi gereksiz (bugünkü görünüm)
            rect = np.array([(off, 0, 0.05), (off + x, 0, 0.05), (off + x, y, 0.05), (off, y, 0.05), (off, 0, 0.05)])
            self.add_lines(rect, color=theme.ACCENT, width=2, connected=True, name="border")

    def set_plates(self, count: int, active: int | None = None) -> None:
        """Plaka sayısı (ve isteğe bağlı etkin plaka) değişti: plakaları yeniden çiz."""
        for name in self._plate_names(self.plate_count):
            self.remove_actor(name)
        self.plate_count = max(1, int(count))
        if active is not None:
            self.active_plate = int(active)
        self.active_plate = min(self.active_plate, self.plate_count - 1)
        self._draw_plates()
        self._restyle_objects()
        self.render()

    def set_active_plate(self, i: int, animate: bool = True) -> None:
        """Etkin plakayı değiştir: renkler + kamera (yön/eğim korunarak) o plakaya kayar."""
        self.active_plate = max(0, min(int(i), self.plate_count - 1))
        self._style_plates()
        self._restyle_objects()
        cur = self.rig()
        x, y, z = self.vol
        to = Turntable(np.array([self.plate_offset(self.active_plate) + x / 2, y / 2, z * 0.08]), cur.az, cur.el,
                       max(x, y) * 1.25)
        self._go(to, animate)

    def frame_all(self, animate: bool = True) -> None:
        """Tüm plakaları çerçevele (kısayol 0)."""
        x, y, z = self.vol
        span = self.plate_offset(self.plate_count - 1) + x
        cur = self.rig()
        self._go(Turntable(np.array([span / 2, y / 2, z * 0.08]), cur.az, cur.el, max(span * 1.2, max(x, y) * 1.25)),
                 animate)

    def focus_point(self, p, plate: int = 0, animate: bool = True) -> None:
        """Kamerayı plaka koordinatındaki noktaya yaklaştır (ada gezgini) ve vurgu işaretçisi koy."""
        w = np.asarray(p, float) + (self.plate_offset(plate), 0.0, 0.0)
        cur = self.rig()
        self.clear_marker(render=False)
        # kamera adaya alttan bakar: opak plaka modeli kapatıyordu → işaret durdukça plaka yarı saydam
        self._plates_saved = {}
        for name in self._plate_names(self.plate_count):
            a = self.renderer.actors.get(name)
            if a is not None and hasattr(a, "prop"):
                self._plates_saved[name] = a.prop.opacity
                a.prop.opacity = min(a.prop.opacity, 0.2)
        self.add_mesh(pv.Sphere(radius=0.6, center=w), color=theme.ACCENT, pickable=False, name="focus_marker",
                      reset_camera=False)
        # küre desteklerin/modelin arkasında kalabiliyordu: etiket her zaman önde çizilir
        self.add_point_labels(np.array([w]), ["ada"], always_visible=True, point_color=theme.ACCENT, point_size=10,
                              render_points_as_spheres=True, text_color="white", shape_color=theme.ACCENT,
                              shape_opacity=0.85, font_size=11, name="focus_label", pickable=False,
                              reset_camera=False)
        # ada aşağı bakan yüzün ilk katmanıdır: alttan bakılınca görünür (üstten modelin arkasında kalıyordu)
        self._go(Turntable(w, cur.az, min(cur.el, -np.radians(25.0)), min(cur.dist, 60.0)), animate)

    _plates_saved: dict = {}

    def clear_marker(self, render: bool = True) -> None:
        # pyvista nokta etiketi iki aktör üretir: "<ad>-labels" ve "<ad>-points"
        for name in ("focus_marker", "focus_label-labels", "focus_label-points"):
            self.remove_actor(name, render=False)
        for name, op in self._plates_saved.items():          # plaka saydamlığı geri
            a = self.renderer.actors.get(name)
            if a is not None and hasattr(a, "prop"):
                a.prop.opacity = op
        self._plates_saved = {}
        if render:
            self.render()

    def show_anchor_points(self, points, plate: int = 0) -> None:
        """Elle düzenlemede temas noktaları (plaka koordinatında)."""
        self.remove_actor("anchor_pts", render=False)
        pts = np.asarray(points, float).reshape(-1, 3)
        if len(pts):
            self.add_points(pts + (self.plate_offset(plate), 0.0, 0.0), color=theme.ACCENT, point_size=7,
                            render_points_as_spheres=True, name="anchor_pts", pickable=False, reset_camera=False)
        self.render()

    def show_region_stroke(self, patch, plate: int = 0) -> None:
        """Süren desteksiz bölge darbesinin boyası (None: kaldır); bırakınca nesnenin kendi boyası çizilir."""
        self.remove_actor("region_stroke", render=False)
        if patch is not None:
            a = self.add_mesh(to_pv(patch), color=theme.NO_SUPPORT, pickable=False, name="region_stroke",
                              reset_camera=False)
            a.position = (self.plate_offset(plate), 0, 0)
        self.render()

    def clear_anchor_points(self) -> None:
        self.remove_actor("anchor_pts")

    def show_plane(self, center, normal, size: float, plate: int = 0) -> None:
        """Kes aracı önizlemesi: yarı saydam vurgu renkli kare düzlem (plaka koordinatında merkez)."""
        c = np.asarray(center, float) + (self.plate_offset(plate), 0.0, 0.0)
        self.remove_actor("cut_plane", render=False)
        self.add_mesh(pv.Plane(center=c, direction=np.asarray(normal, float), i_size=size, j_size=size),
                      color=theme.ACCENT, opacity=0.35, pickable=False, name="cut_plane", reset_camera=False)
        self.render()

    def show_connectors(self, meshes, plate: int = 0, oid: int | None = None) -> None:
        """Kes aracı önizlemesi: açılacak pim/çıkıntı/ray şekilleri (dünya → plaka görünümü)."""
        self.remove_actor("cut_conn", render=False)
        see = oid if meshes else None
        if self._see_through != see:
            self._see_through = see
            self._restyle_objects()
        if meshes:
            m = trimesh.util.concatenate(meshes)
            m.apply_translation((self.plate_offset(plate), 0.0, 0.0))
            self.add_mesh(to_pv(m), color=theme.ACCENT, opacity=0.9, pickable=False, name="cut_conn",
                          reset_camera=False)
        self.render()

    def show_path(self, pts, closed: bool, plate: int = 0, oid: int | None = None) -> None:
        """Kes aracı çizgi/kapalı şekil önizlemesi: tıklanan noktalar ve aralarındaki çizgi (plaka koordinatı).
        Çizgi model içinden geçer: nokta varken kesilecek model yarı saydam olur."""
        self.remove_actor("cut_path", render=False)
        self.remove_actor("cut_path_pts", render=False)
        self.remove_actor("cut_conn", render=False)    # çizgi kipinde bağlantı önizlemesi yok
        see = oid if len(pts) else None
        if self._see_through != see:
            self._see_through = see
            self._restyle_objects()
        if len(pts):
            p = np.asarray(pts, float) + (self.plate_offset(plate), 0.0, 0.0)
            self.add_points(p, color=theme.ACCENT, point_size=10, render_points_as_spheres=True,
                            name="cut_path_pts", pickable=False)
            if len(p) >= 2:
                q = np.vstack([p, p[:1]]) if closed and len(p) >= 3 else p
                self.add_mesh(pv.lines_from_points(q), color=theme.ACCENT, line_width=3, name="cut_path",
                              pickable=False, reset_camera=False)
        self.render()

    def clear_plane(self) -> None:
        self.remove_actor("cut_plane", render=False)
        self.remove_actor("cut_path", render=False)
        self.remove_actor("cut_path_pts", render=False)
        if self._see_through is not None:
            self._see_through = None
            self._restyle_objects()
        self.remove_actor("cut_conn")

    def _go(self, to: Turntable, animate: bool) -> None:
        if animate:
            self._animate_to(to)
        else:
            self._stop_anim()
            self._apply(to)

    def to_plate(self, point) -> np.ndarray | None:
        """Görünümde tıklanan dünya noktası → etkin plakanın koordinatı; başka plakadaysa None."""
        p = np.asarray(point, float).copy()
        p[0] -= self.plate_offset(self.active_plate)
        x, y, _ = self.vol
        if -PICK_MARGIN <= p[0] <= x + PICK_MARGIN and -PICK_MARGIN <= p[1] <= y + PICK_MARGIN:
            return p
        return None

    def set_volume(self, build_volume) -> None:
        """Yazıcı değişince plakaları, ızgarayı ve hacim kutularını yeniden çizer (ötelemeler de değişir)."""
        for name in self._plate_names(self.plate_count):
            self.remove_actor(name)
        self.vol = np.asarray(build_volume, dtype=float)
        self._draw_plates()
        for oid, acts in self._actors.items():
            off = self.plate_offset(self._obj_plate.get(oid, 0))
            for a in acts:
                a.position = (off, 0, 0)
            self._pick_meshes[oid] = [(m, off) for m, _ in self._pick_meshes.get(oid, [])]
        self.render()

    _select_cb = None

    def enable_selection(self, callback) -> None:
        """Varsayılan etkileşim: sol tık nesneyi seçer → callback(nesne_id). Araç seçimleri bunu geçici kapatır."""
        # pyvista'nın seçme gözlemcileri kendi etkileşim stilini (_parent) arıyor; döner tabla için stil
        # değiştirildiğinden tıklamalar sessizce düşüyordu (Aşama 1 yeniden test #7). Tık artık burada,
        # kendi ışın kesişimimizle işlenir (mouseReleaseEvent → _click).
        self._select_cb = callback
        self._point_cb = None
        self.disable_picking()

    def set_selected(self, ids) -> None:
        """Seçili nesneleri yeniden kurmadan renklendirir."""
        self._selected = set(ids)
        self._restyle_objects()
        self.render()

    def _style_object(self, oid: int) -> None:
        """Etkin plakada: normal/seçili renk; diğer plakalarda soluk ve yarı saydam (çıkıntı boyalıda yalnız saydamlık)."""
        acts = self._actors.get(oid)
        if not acts:
            return
        on = self._obj_plate.get(oid, 0) == self.active_plate
        op = 1.0 if on else theme.DIM_OPACITY
        if oid == self._see_through:
            op = min(op, 0.35)
        a = acts[0]
        if not (a.mapper is not None and a.mapper.scalar_visibility):
            a.prop.color = (theme.MODEL_SELECTED if oid in self._selected else theme.MODEL) if on else theme.MODEL_DIM
        # seçili nesne renk farkıyla zor seçiliyordu: ışık payı da artar (çıkıntı boyalıda da çalışır)
        a.prop.ambient = 0.35 if (on and oid in self._selected) else 0.0
        a.prop.opacity = op
        for s in acts[1:]:
            if s is not self._paint.get(oid):
                s.prop.color = theme.SUPPORT if on else theme.SUPPORT_DIM
            s.prop.opacity = op

    def _restyle_objects(self) -> None:
        for oid in self._actors:
            self._style_object(oid)

    def _wrap_pick(self, callback):
        """Görünümde seçilen nokta → etkin plaka koordinatı; başka plakaya yapılan tık yok sayılır."""
        def cb(point):
            if point is None:
                callback(None)
                return
            local = self.to_plate(point)
            if local is not None:
                callback(local)
        return cb

    _pick_plane = None

    def start_picking(self, callback, plane=None) -> None:
        """Sol tıkla yüzey noktası seçimi (destek elle düzenleme, ölçüm); nokta etkin plakanın koordinatında.
        `plane=(nokta, normal, plaka)` verilirse tık o düzleme düşer (Kes: elle pim yeri, çizgi kesim)."""
        self.disable_picking()
        self._pick_plane = plane
        self._point_cb = self._wrap_pick(callback)

    def stop_picking(self) -> None:
        self._point_cb = None
        self._pick_plane = None
        self.disable_picking()
        if self._select_cb is not None:
            self.enable_selection(self._select_cb)

    def show_measure(self, points) -> None:
        """Ölçüm noktaları (küre) ve aralarındaki çizgi."""
        for name in ("m_pts", "m_line"):
            self.remove_actor(name)
        pts = np.asarray(points, float).reshape(-1, 3) + (self.plate_offset(self.active_plate), 0, 0)
        if len(pts):
            self.add_points(pts, color=theme.ACCENT, point_size=12, render_points_as_spheres=True,
                            name="m_pts", pickable=False)
        if len(pts) == 2:
            self.add_mesh(pv.Line(pts[0], pts[1]), color=theme.ACCENT, line_width=3, name="m_line",
                          pickable=False)
        self.render()

    # -- nesneler
    def object_sig(self, oid: int):
        """set_object'e verilen imza (görünüm eşitlemesi yalnız değişen nesneleri yeniden yükler)."""
        return self._sigs.get(oid)

    def set_object(self, oid: int, mesh: trimesh.Trimesh, supports: trimesh.Trimesh | None = None,
                   selected: bool = False, overhang=None, plate: int = 0, sig=None, painted=None) -> None:
        """`mesh`/`supports` plaka koordinatında; görünümde `plate` ötelemesiyle çizilir.
        `overhang`: üçgen başına bool (destek isteyen yüzler) → vurgu renginde boyanır.
        `painted`: desteksiz işaretli yüzey parçası (regions.patch)."""
        self.remove_object(oid)
        if selected:
            self._selected.add(oid)
        else:
            self._selected.discard(oid)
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
        if painted is not None:
            self._paint[oid] = self.add_mesh(to_pv(painted), color=theme.NO_SUPPORT, pickable=False,
                                             name=f"nosup{oid}")
            actors.append(self._paint[oid])
        off = self.plate_offset(plate)
        for a in actors:
            a.position = (off, 0, 0)
            self._clip_actor(a)
        self._actors[oid] = actors
        self._obj_plate[oid] = int(plate)
        self._sigs[oid] = sig
        self._pick_meshes[oid] = [(m, off) for m in (mesh, supports) if m is not None and len(m.faces)]
        self._style_object(oid)
        self.render()

    # ------------------------------------------------------------ 3B kesit (sağdaki kaydırıcı)
    section_z: float | None = None

    def _clip_actor(self, actor) -> None:
        """Kesit açıksa aktörü z = section_z'nin üstünden kırpar (VTK eşleyici kırpma düzlemi; mesh değişmez)."""
        mapper = actor.GetMapper()
        mapper.RemoveAllClippingPlanes()
        if self.section_z is not None:
            from vtkmodules.vtkCommonDataModel import vtkPlane
            plane = vtkPlane()
            plane.SetOrigin(0.0, 0.0, float(self.section_z))
            plane.SetNormal(0.0, 0.0, -1.0)          # normalin gösterdiği taraf (altı) kalır
            mapper.AddClippingPlane(plane)

    def set_section(self, z: float | None) -> None:
        """3B kesit: z'nin üstündeki model ve destek kısımlarını gizle (içini görmek için); None = kapalı.
        Kesit yüksekliğinde her plakada vurgu renkli çerçeve çizilir."""
        self.section_z = None if z is None else float(z)
        for acts in self._actors.values():
            for a in acts:
                self._clip_actor(a)
        self.remove_actor("section_frame", render=False)
        if self.section_z is not None:
            w, h = float(self.vol[0]), float(self.vol[1])
            loops = []
            for i in range(self.plate_count):
                o = self.plate_offset(i)
                loops.append(np.array([[o, 0, 0], [o + w, 0, 0], [o + w, h, 0], [o, h, 0], [o, 0, 0]]))
            pts = np.vstack([lp for lp in loops])
            pts[:, 2] = self.section_z
            lines = np.hstack([[5, *range(5 * k, 5 * k + 5)] for k in range(len(loops))])
            self.add_mesh(pv.PolyData(pts, lines=lines), color=theme.ACCENT, line_width=2, pickable=False,
                          name="section_frame", reset_camera=False)
        self.render()

    def remove_object(self, oid: int) -> None:
        self._pick_meshes.pop(oid, None)
        self._obj_plate.pop(oid, None)
        self._sigs.pop(oid, None)
        self._paint.pop(oid, None)
        for a in self._actors.pop(oid, []):
            self.remove_actor(a)

    def clear_objects(self) -> None:
        for oid in list(self._actors):
            self.remove_object(oid)

    # -- kamera (Tango kısayolları: 1/7 ön, 2 alt, 4 sol, 5 izometrik, 6 sağ, 8 üst, 9 arka)
    def view(self, name: str, animate: bool = True) -> None:
        x, y, z = self.vol
        c = np.array([self.plate_offset(self.active_plate) + x / 2, y / 2, z * 0.08])
        self._go(Turntable.preset(name, c, max(x, y) * 1.25), animate)
