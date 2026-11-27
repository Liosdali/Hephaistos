"""VOXELDANCE Tango proje dosyası (.vxp) okuyucu — referans/test verisi için.

.vxp bir ZIP arşividir:
    Document.xml                 → yazıcı (TangoMachine), reçine (ActiveScript), plaka, nesne listesi
    MeshKernel(n).bms            → parça mesh'i
    SupportKernelEx(n).bms       → parçanın destek mesh'i + destek çubuğu kayıtları

.bms ortak başlık: 8 bayt sihirli (d0 c0 b0 a0 00 00 01 00) + "MESH-" dolgusu + '\\n' → 264 bayt.
MeshKernel   : u32 V, u32 F, u32 0, (u8?) … 276'dan itibaren V×3 float32, F×4 uint32 (a,b,c,bayrak),
               sonda 92 bayt: bbox (6 float) + 4×4 matris + 1 float.
SupportKernel: 264'te 8 bayt 0, u8 1, u32 V, V×3 float32, u32 F, F×3 uint32, ardından
               çubuk/ankraj kayıtları (henüz çözülmedi — bkz. PROGRESS 4.4).
Tüm sayılar little-endian. Koordinatlar plaka (dünya) koordinatlarındadır, mm.
"""
from __future__ import annotations

import re
import struct
import zipfile
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import numpy as np
import trimesh

BMS_MAGIC = bytes.fromhex("d0c0b0a000000100")
BMS_HEADER = 264


def _check(b: bytes) -> None:
    if b[:8] != BMS_MAGIC:
        raise ValueError("BMS sihirli baytları bulunamadı")


def read_mesh_bms(b: bytes) -> trimesh.Trimesh:
    _check(b)
    v_count, f_count = struct.unpack_from("<II", b, BMS_HEADER)
    off = BMS_HEADER + 12
    verts = np.frombuffer(b, "<f4", v_count * 3, off).reshape(-1, 3).astype(np.float64)
    off += v_count * 12
    faces = np.frombuffer(b, "<u4", f_count * 4, off).reshape(-1, 4)[:, :3].astype(np.int64)
    return trimesh.Trimesh(verts, faces, process=True)


def read_support_bms(b: bytes) -> trimesh.Trimesh | None:
    _check(b)
    off = BMS_HEADER + 9
    (v_count,) = struct.unpack_from("<I", b, off)
    off += 4
    if v_count == 0:
        return None
    verts = np.frombuffer(b, "<f4", v_count * 3, off).reshape(-1, 3).astype(np.float64)
    off += v_count * 12
    (f_count,) = struct.unpack_from("<I", b, off)
    off += 4
    faces = np.frombuffer(b, "<u4", f_count * 3, off).reshape(-1, 3).astype(np.int64)
    return trimesh.Trimesh(verts, faces, process=True)


def _attrs(tag: str) -> dict:
    return dict(re.findall(r'(\w+)\s*=\s*"([^"]*)"', tag))


def _num(d: dict) -> dict:
    out = {}
    for k, v in d.items():
        try:
            out[k] = float(v) if any(c in v for c in ".eE") else int(v)
        except ValueError:
            out[k] = v
    return out


@dataclass
class VxpPart:
    name: str
    mesh_file: str
    support_file: str | None
    _zip: zipfile.ZipFile = field(repr=False)

    @property
    def hollowed(self) -> bool:
        return "(hollowed)" in self.name

    @cached_property
    def mesh(self) -> trimesh.Trimesh:
        return read_mesh_bms(self._zip.read(self.mesh_file))

    @cached_property
    def supports(self) -> trimesh.Trimesh | None:
        return read_support_bms(self._zip.read(self.support_file)) if self.support_file else None


class VxpProject:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._zip = zipfile.ZipFile(self.path)
        xml = self._zip.read("Document.xml").decode("utf-8", "replace")
        xml = re.sub(r'data\s*=\s*"[^"]{200,}"', 'data=""', xml)  # büyük önizlemeyi at
        self.xml = xml
        m = re.search(r"<TangoMachine[^>]*>", xml)
        self.machine = _num(_attrs(m.group(0))) if m else {}
        m = re.search(r"<ActiveScript[^>]*>", xml)
        self.resin = _num(_attrs(m.group(0))) if m else {}
        m = re.search(r"<Platform\s[^>]*>", xml)
        self.platform = _num(_attrs(m.group(0))) if m else {}
        self.parts: list[VxpPart] = []
        for name, body in re.findall(r'<Object name="([^"]*)">(.*?)</Object>', xml, re.S):
            mf = re.search(r'<Mesh file="([^"]+)"', body)
            if not mf:
                continue
            sf = re.search(r'<Support file="([^"]+)"', body)
            self.parts.append(VxpPart(name, mf.group(1), sf.group(1) if sf else None, self._zip))

    # Tango çoklu plakaları sahnede ızgara halinde dizer: plaka 1 (0,0), plaka 2 Y yönünde,
    # plaka 3 X yönünde; aralık ≈ 50 mm (D.va projesi ↔ Meka-D.va_*.goo karşılaştırmasıyla bulundu).
    PLATE_GAP = 50.0

    def plate_size(self) -> tuple[float, float]:
        return float(self.platform.get("X", 218.88)), float(self.platform.get("Y", 122.88))

    def plate_cell(self, part: VxpPart) -> tuple[int, int]:
        """Parçanın bulunduğu plaka hücresi (ix, iy)."""
        px, py = self.plate_size()
        c = part.mesh.bounds.mean(axis=0)
        return int(c[0] // (px + self.PLATE_GAP)), int(c[1] // (py + self.PLATE_GAP))

    def plate_origin(self, cell: tuple[int, int]) -> np.ndarray:
        px, py = self.plate_size()
        return np.array([cell[0] * (px + self.PLATE_GAP), cell[1] * (py + self.PLATE_GAP), 0.0])

    def plates(self) -> dict[tuple[int, int], list[VxpPart]]:
        out: dict[tuple[int, int], list[VxpPart]] = {}
        for p in self.parts:
            out.setdefault(self.plate_cell(p), []).append(p)
        return dict(sorted(out.items()))

    def combined(self, supports: bool = True, parts: list[VxpPart] | None = None) -> trimesh.Trimesh:
        """Parçaları (ve desteklerini) tek mesh'te birleştirir."""
        parts = self.parts if parts is None else parts
        meshes = [p.mesh for p in parts]
        if supports:
            meshes += [p.supports for p in parts if p.supports is not None]
        return trimesh.util.concatenate(meshes)

    def plate_mesh(self, cell: tuple[int, int], supports: bool = True) -> trimesh.Trimesh:
        """Bir plakanın tüm içeriği, plaka orijinine taşınmış olarak."""
        m = self.combined(supports, self.plates()[cell])
        m.apply_translation(-self.plate_origin(cell))
        return m

    def scene_items(self) -> list[tuple[str, trimesh.Trimesh, trimesh.Trimesh | None, int]]:
        """İçe aktarma için: (ad, model, destek|None, plaka sırası); her ikisi de plaka orijinine taşınmış."""
        out = []
        for idx, (cell, parts) in enumerate(self.plates().items()):
            o = self.plate_origin(cell)
            for p in parts:
                m = p.mesh.copy()
                m.apply_translation(-o)
                s = None
                if p.supports is not None:
                    s = p.supports.copy()
                    s.apply_translation(-o)
                out.append((p.name, m, s, idx))
        return out

    def close(self) -> None:
        self._zip.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
