"""Model dosyası okuma/yazma: STL (ASCII/ikili), OBJ, 3MF."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import trimesh

SUPPORTED = {".stl", ".obj", ".3mf", ".ply"}


@dataclass
class LoadResult:
    name: str
    mesh: trimesh.Trimesh
    warnings: list[str] = field(default_factory=list)


def unit_warnings(mesh: trimesh.Trimesh) -> list[str]:
    """Birim/ölçek hatalarını sezgisel olarak yakalar (mm varsayılır)."""
    ext = float(np.max(mesh.extents)) if len(mesh.vertices) else 0.0
    out = []
    if ext == 0:
        out.append("Model boş ya da düz (boyut 0).")
    elif ext < 2.0:
        out.append(f"Model çok küçük ({ext:.3f} birim). Metre/cm/inç ile kaydedilmiş olabilir; ölçek önerisi: ×{25.4 if ext < 0.5 else 10:g}.")
    elif ext > 1000.0:
        out.append(f"Model çok büyük ({ext:.0f} mm). Mikron veya yanlış birimle kaydedilmiş olabilir.")
    return out


def load(path: str | Path) -> list[LoadResult]:
    """Dosyayı yükler; 3MF gibi çok nesneli dosyalarda her nesne ayrı döner."""
    path = Path(path)
    if path.suffix.lower() not in SUPPORTED:
        raise ValueError(f"Desteklenmeyen biçim: {path.suffix}")
    loaded = trimesh.load(path, force=None, process=True)
    results: list[LoadResult] = []
    if isinstance(loaded, trimesh.Scene):
        meshes = loaded.dump(concatenate=False)
        for i, m in enumerate(meshes):
            if isinstance(m, trimesh.Trimesh) and len(m.faces):
                nm = m.metadata.get("name") or f"{path.stem}_{i + 1}"
                results.append(LoadResult(nm, m, unit_warnings(m)))
    else:
        results.append(LoadResult(path.stem, loaded, unit_warnings(loaded)))
    if not results:
        raise ValueError("Dosyada üçgen içeren nesne bulunamadı.")
    return results


def save(mesh: trimesh.Trimesh | list[trimesh.Trimesh], path: str | Path) -> None:
    path = Path(path)
    if isinstance(mesh, list):
        if path.suffix.lower() == ".3mf":
            scene = trimesh.Scene()
            for i, m in enumerate(mesh):
                scene.add_geometry(m, node_name=f"obj{i + 1}")
            scene.export(path)
            return
        mesh = trimesh.util.concatenate(mesh)
    mesh.export(path)
