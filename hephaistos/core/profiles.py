"""Yazıcı ve reçine profilleri (JSON)."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from importlib import resources
from pathlib import Path


PRINTER_KEYS = ("id", "name", "printer_type", "resolution", "pixel_size_um", "build_volume_mm", "mirror", "grey_scale_level")
RESIN_KEYS = ("id", "name", "layer_thickness_mm", "bottom_layers", "exposure_s", "bottom_exposure_s", "normal", "bottom")


def user_dir(kind: str) -> Path:
    """Kullanıcı profil klasörü (kind: 'printers' | 'resins'); HEPHAISTOS_DATA ile değiştirilebilir."""
    base = Path(os.environ.get("HEPHAISTOS_DATA") or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Hephaistos")
    return base / "profiles" / kind


def _user(kind: str) -> dict[str, dict]:
    d = user_dir(kind)
    out = {}
    if d.is_dir():
        for f in sorted(d.glob("*.json")):
            try:
                data = json.loads(f.read_text("utf-8"))
                validate(data, kind)
            except (ValueError, OSError):
                continue  # bozuk kullanıcı dosyası yerleşikleri gizlemesin
            out[data["id"]] = dict(data, user=True)
    return out


def validate(data: dict, kind: str) -> None:
    """Profili denetler; eksik/yanlış türde ya da sınır dışı değerde ValueError."""
    if not isinstance(data, dict):
        raise ValueError("profil bir JSON nesnesi olmalı")
    try:
        _validate(data, kind)
    except TypeError:
        raise ValueError("sayı ya da liste beklenen bir alanda yanlış türde değer var") from None


def _validate(data: dict, kind: str) -> None:
    keys = PRINTER_KEYS if kind == "printers" else RESIN_KEYS
    missing = [k for k in keys if k not in data]
    if missing:
        raise ValueError(f"eksik alan(lar): {', '.join(missing)}")
    if not re.fullmatch(r"[A-Za-z0-9_\-]{1,40}", str(data["id"])):
        raise ValueError("id yalnız harf, rakam, _ ve - içermeli")
    if kind == "printers":
        if any(v <= 0 for v in [*data["resolution"], *data["pixel_size_um"], *data["build_volume_mm"]]):
            raise ValueError("çözünürlük, piksel ve hacim pozitif olmalı")
        if not re.fullmatch(r"[a-z0-9]{2,8}", str(data.get("format", "goo")).lower()):
            raise ValueError("format bir dosya uzantısı olmalı (ör. goo, ctb, pwsz)")
        lm = data.get("light_mask")
        if lm is not None:
            try:
                nx, ny, vals = int(lm["points_x"]), int(lm["points_y"]), [float(v) for v in lm["values"]]
            except (KeyError, TypeError, ValueError):
                raise ValueError("light_mask: points_x, points_y ve values gerekir") from None
            if nx < 2 or ny < 2 or len(vals) != nx * ny or min(vals) <= 0:
                raise ValueError("light_mask: en az 2×2 ızgara, points_x·points_y pozitif değer")
    else:
        if not (isinstance(data["normal"], dict) and isinstance(data["bottom"], dict)):
            raise ValueError("normal ve bottom hareket değerleri nesne olmalı")
        if not 0 <= data["bottom_layers"]:
            raise ValueError("alt katman sayısı negatif olamaz")
        if not (0 < data["exposure_s"] and 0 < data["bottom_exposure_s"] and 0 < data["layer_thickness_mm"] <= 0.3):
            raise ValueError("pozlama pozitif, katman kalınlığı 0–0.3 mm olmalı")


def save_user(data: dict, kind: str) -> Path:
    """Profili kullanıcı klasörüne kaydeder (aynı id yerleşik profili gölgeler)."""
    validate(data, kind)
    d = user_dir(kind)
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{data['id']}.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps({k: v for k, v in data.items() if k != "user"}, ensure_ascii=False, indent=2), "utf-8")
    tmp.replace(f)
    return f


def delete_user(pid: str, kind: str) -> bool:
    f = user_dir(kind) / f"{pid}.json"
    if f.exists():
        f.unlink()
        return True
    return False


def _builtin(sub: str) -> dict[str, dict]:
    root = resources.files("hephaistos.profiles")
    if sub:
        root = root.joinpath(sub)
    return {d["id"]: d for d in (json.loads(f.read_text("utf-8")) for f in root.iterdir() if f.name.endswith(".json"))}


def _load(rel: str) -> dict:
    return json.loads(resources.files("hephaistos.profiles").joinpath(rel).read_text("utf-8"))


@dataclass(frozen=True)
class Printer:
    data: dict

    @property
    def resolution(self) -> tuple[int, int]:
        return tuple(self.data["resolution"])

    @property
    def pixel_mm(self) -> tuple[float, float]:
        x, y = self.data["pixel_size_um"]
        return x / 1000.0, y / 1000.0

    @property
    def build_volume(self) -> tuple[float, float, float]:
        return tuple(self.data["build_volume_mm"])

    def __getitem__(self, k):
        return self.data[k]


@dataclass(frozen=True)
class Resin:
    data: dict

    def __getitem__(self, k):
        return self.data[k]

    def get(self, k, default=None):
        return self.data.get(k, default)


def printers() -> list[Printer]:
    """Yerleşik yazıcı profilleri (doğrulanmış olan önce)."""
    allp = {**_builtin(""), **_user("printers")}
    return sorted((Printer(d) for d in allp.values()), key=lambda p: (not p.data.get("verified", False), p.data["name"]))


def printer(pid: str = "saturn3ultra") -> Printer:
    user = _user("printers")
    if pid in user:
        return Printer(user[pid])
    try:
        return Printer(_load(f"{pid}.json"))
    except FileNotFoundError:
        ids = ", ".join(p["id"] for p in printers())
        raise ValueError(f"bilinmeyen yazıcı '{pid}' (mevcut: {ids})") from None


_printer_by_id = printer  # resin(printer=...) parametresi adı gölgelediği için


def resins() -> list[Resin]:
    allr = {**_builtin("resins"), **_user("resins")}
    return sorted((Resin(d) for d in allr.values()), key=lambda r: (not r.data.get("verified", False), r.data["name"]))


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def resin(rid: str = "normal", path: str | Path | None = None, printer: str | None = None) -> Resin:
    """Reçine profili. `printer` verilirse sırayla uygulanır: (1) reçinenin hareket değerleri başka bir yazıcı için
    ayarlanmışsa (`motion_printer`, varsayılan saturn3ultra) o yazıcının `motion_defaults` kaldırma/geri çekme
    değerleri, (2) reçinedeki per_printer[printer] geçersiz kılmaları (en son, her zaman kazanır)."""
    if path:
        data = json.loads(Path(path).read_text("utf-8"))
    else:
        try:
            data = _user("resins").get(rid) or _load(f"resins/{rid}.json")
        except FileNotFoundError:
            ids = ", ".join(r["id"] for r in resins())
            raise ValueError(f"bilinmeyen reçine '{rid}' (mevcut: {ids})") from None
    if printer and printer != data.get("motion_printer", "saturn3ultra"):
        try:
            motion = _printer_by_id(printer).data.get("motion_defaults")
        except ValueError:
            motion = None
        if motion:
            data = _merge(data, motion)
    if printer and printer in data.get("per_printer", {}):
        data = _merge(data, data["per_printer"][printer])
    return Resin(data)


def output_format(p: Printer) -> str:
    """Yazıcının okuduğu dosya uzantısı (nokta olmadan). 'goo' dışındakiler UVtools ile dönüştürülür."""
    return str(p.data.get("format", "goo")).lower()
