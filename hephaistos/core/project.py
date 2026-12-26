"""Proje dosyası (.hep) ve otomatik kurtarma.

.hep = ZIP:
  project.json       sürüm, yazıcı/reçine kimliği, plaka sayısı, nesneler (ad, matris, plaka, görünürlük,
                     mesh/destek dosya adları)
  meshes/<id>.npz    vertices (float32) + faces (int32), sıkıştırılmış
  meshes/anc_<id>.npz  destek temas noktaları (points, normals, kinds; yerel koordinat) — isteğe bağlı
Mesh'ler paylaşılıyorsa (Çoğalt) tek kez yazılır. Kayıt atomiktir (geçici dosya + yer değiştirme).
"""
from __future__ import annotations

import io
import json
import os
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import trimesh

from . import profiles
from .scene import Scene, SceneObject

VERSION = 1


def _mesh_bytes(m: trimesh.Trimesh) -> bytes:
    buf = io.BytesIO()
    np.savez_compressed(buf, vertices=np.asarray(m.vertices, np.float32), faces=np.asarray(m.faces, np.int32))
    return buf.getvalue()


def _mesh_from(b: bytes) -> trimesh.Trimesh:
    d = np.load(io.BytesIO(b))
    return trimesh.Trimesh(d["vertices"].astype(np.float64), d["faces"].astype(np.int64), process=False)


def _anchors_bytes(a) -> bytes:
    buf = io.BytesIO()
    np.savez_compressed(buf, points=a.points, normals=a.normals, kinds=a.kinds)
    return buf.getvalue()


def _anchors_from(b: bytes):
    from .supports.points import Anchors
    d = np.load(io.BytesIO(b))
    return Anchors(d["points"], d["normals"], d["kinds"])


def save(scene: Scene, path: str | Path, resin_id: str = "normal", extra: dict | None = None) -> None:
    path = Path(path)
    ids: dict[int, str] = {}
    objs = []
    with tempfile.NamedTemporaryFile(delete=False, dir=path.parent, suffix=".tmp") as tmp:
        tmp_path = Path(tmp.name)
    try:
        with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as z:
            for o in scene.objects:
                key = id(o.mesh)
                if key not in ids:
                    ids[key] = f"meshes/{len(ids)}.npz"
                    z.writestr(ids[key], _mesh_bytes(o.mesh))
                sup = None
                if o.supports is not None:
                    sup = f"meshes/sup_{o.id}.npz"
                    z.writestr(sup, _mesh_bytes(o.supports))
                anc = None
                if o.anchors is not None:
                    anc = f"meshes/anc_{o.id}.npz"
                    z.writestr(anc, _anchors_bytes(o.anchors))
                objs.append({"name": o.name, "mesh": ids[key], "matrix": np.asarray(o.matrix).tolist(),
                             "plate": o.plate, "visible": o.visible, "supports": sup, "anchors": anc,
                             "locked": bool(o.locked),
                             "no_support": None if o.no_support is None else np.asarray(o.no_support).tolist()})
            doc = {"version": VERSION, "app": "Hephaistos", "printer": scene.printer.data.get("id", "saturn3ultra"),
                   "resin": resin_id, "plate_count": scene.plate_count, "objects": objs, "extra": extra or {}}
            z.writestr("project.json", json.dumps(doc, ensure_ascii=False, indent=1))
        verify(tmp_path)            # bozuk yazım (disk dolu vb.) eski projenin üzerine geçmesin
        os.replace(tmp_path, path)  # yarım yazılmış dosya asla hedefin üzerine geçmez
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def verify(path: str | Path) -> int:
    """Kaydedilmiş .hep'i doğrular (Lychee 7.6.6 "kayıt sonrası doğrulama"): ZIP CRC'leri, project.json ve
    başvurulan her mesh'in okunabilmesi. Döner: nesne sayısı; sorun varsa ValueError."""
    try:
        with zipfile.ZipFile(path) as z:
            bad = z.testzip()
            if bad:
                raise ValueError(f"bozuk kayıt: {bad}")
            doc = json.loads(z.read("project.json").decode("utf-8"))
            names = set(z.namelist())
            for od in doc["objects"]:
                for key in (od["mesh"], od.get("supports"), od.get("anchors")):
                    if key and key not in names:
                        raise ValueError(f"eksik parça: {key}")
            for key in {od["mesh"] for od in doc["objects"]}:
                _mesh_from(z.read(key))
            return len(doc["objects"])
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError, OSError) as e:
        raise ValueError(f"proje dosyası doğrulanamadı: {e}") from e


def load(path: str | Path) -> tuple[Scene, dict]:
    with zipfile.ZipFile(path) as z:
        doc = json.loads(z.read("project.json").decode("utf-8"))
        if doc.get("version", 0) > VERSION:
            raise ValueError(f"Proje daha yeni bir sürümle kaydedilmiş (v{doc['version']})")
        scene = Scene(profiles.printer(doc.get("printer", "saturn3ultra")))
        scene.plate_count = int(doc.get("plate_count", 1))
        cache: dict[str, trimesh.Trimesh] = {}
        for od in doc["objects"]:
            if od["mesh"] not in cache:
                cache[od["mesh"]] = _mesh_from(z.read(od["mesh"]))
            o = SceneObject(od["name"], cache[od["mesh"]], np.array(od["matrix"], float), plate=od["plate"],
                            visible=od.get("visible", True), locked=bool(od.get("locked", False)),
                            no_support=np.array(od["no_support"], float).reshape(-1, 4) if od.get("no_support") else None,
                            supports=_mesh_from(z.read(od["supports"])) if od.get("supports") else None,
                            anchors=_anchors_from(z.read(od["anchors"])) if od.get("anchors") else None)
            scene.objects.append(o)
    return scene, doc


def autosave_path() -> Path:
    base = Path(os.environ.get("HEPHAISTOS_DATA") or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Hephaistos")
    base.mkdir(parents=True, exist_ok=True)
    return base / "autosave.hep"


def has_recovery() -> bool:
    p = autosave_path()
    return p.exists() and p.stat().st_size > 0


def clear_recovery() -> None:
    p = autosave_path()
    if p.exists():
        p.unlink()
