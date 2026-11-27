"""Yazıcı ve reçine profilleri (JSON)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path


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
    root = resources.files("hephaistos.profiles")
    out = [Printer(json.loads(f.read_text("utf-8"))) for f in root.iterdir() if f.name.endswith(".json")]
    return sorted(out, key=lambda p: (not p.data.get("verified", False), p.data["name"]))


def printer(pid: str = "saturn3ultra") -> Printer:
    try:
        return Printer(_load(f"{pid}.json"))
    except FileNotFoundError:
        ids = ", ".join(p["id"] for p in printers())
        raise ValueError(f"bilinmeyen yazıcı '{pid}' (mevcut: {ids})") from None


def resins() -> list[Resin]:
    root = resources.files("hephaistos.profiles").joinpath("resins")
    out = [Resin(json.loads(f.read_text("utf-8"))) for f in root.iterdir() if f.name.endswith(".json")]
    return sorted(out, key=lambda r: (not r.data.get("verified", False), r.data["name"]))


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def resin(rid: str = "normal", path: str | Path | None = None, printer: str | None = None) -> Resin:
    """Reçine profili; `printer` verilirse profildeki per_printer[printer] geçersiz kılmaları uygulanır."""
    if path:
        data = json.loads(Path(path).read_text("utf-8"))
    else:
        try:
            data = _load(f"resins/{rid}.json")
        except FileNotFoundError:
            ids = ", ".join(r["id"] for r in resins())
            raise ValueError(f"bilinmeyen reçine '{rid}' (mevcut: {ids})") from None
    if printer and printer in data.get("per_printer", {}):
        data = _merge(data, data["per_printer"][printer])
    return Resin(data)
