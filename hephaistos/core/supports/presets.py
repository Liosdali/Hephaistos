"""Destek betikleri (ön ayarlar): Tango'nun "Run Support Script" listesi gibi, panelin yedi değerini tek seçimde
doldurur. Yerleşikler + kullanıcının kaydettikleri (%LOCALAPPDATA%\\Hephaistos\\profiles\\supports).

Yerleşik değerler, kullanıcının başarılı Tango baskılarına kalibre edilmiş varsayılandan (DEVLOG 4.4:
2.0 mm aralık, 0.48 mm uç, 1.25 mm gövde, 5 mm Z kaldırma) türetilmiş başlangıç noktalarıdır. Hafif betik
ucu inceltir ve izi küçültür, temas sayısını artırarak tutunmayı korur. Ağır betik büyük kesitli parçalar
için ucu ve gövdeyi kalınlaştırır.
"""
from __future__ import annotations

import json
import re
from dataclasses import replace

from .. import profiles
from .base import FEET_CONNECT, BaseSettings, SupportSettings
from .geometry import BarSettings
from .points import AnchorSettings

KEYS = ("style", "spacing", "critical_angle", "tip_top_width", "body_width", "z_lift", "base_kind", "base_thickness")
# isteğe bağlı anahtarlar ve varsayılanları (eski betiklerde yok; kaydederken tip korunur)
OPTIONAL = {"braces": False, "lattice": False, "creases": True, "critical_spacing_factor": 1.0,
            "feet_connect": "none"}
STYLES = ("bar", "tree")
BASE_KINDS = ("projected", "convex", "none")

_D = {"style": "bar", "spacing": AnchorSettings.spacing, "critical_angle": AnchorSettings.critical_angle,
      "tip_top_width": BarSettings.tip_top_width, "body_width": BarSettings.body_width,
      "z_lift": SupportSettings.z_lift, "base_kind": BaseSettings.kind, "base_thickness": BaseSettings.thickness}

BUILTIN: list[dict] = [
    dict(_D, id="tango", name="Figür · Tango kalibre (varsayılan)"),
    dict(_D, id="mini_light", name="Minyatür · hafif iz", spacing=1.6, tip_top_width=0.35, body_width=1.0, z_lift=3.0),
    dict(_D, id="heavy", name="Büyük parça · ağır", spacing=2.4, tip_top_width=0.6, body_width=1.6, critical_angle=40.0,
         base_thickness=0.8, braces=True),
    dict(_D, id="tree", name="Ağaç · organik", style="tree"),
    dict(_D, id="tree_mini", name="Ağaç · minyatür", style="tree", spacing=1.6, tip_top_width=0.35, body_width=1.0,
         z_lift=3.0),
]


def validate(d: dict) -> None:
    missing = [k for k in ("id", "name", *KEYS) if k not in d]
    if missing:
        raise ValueError(f"eksik alan(lar): {', '.join(missing)}")
    if not re.fullmatch(r"[A-Za-z0-9_\-]{1,40}", str(d["id"])):
        raise ValueError("id yalnız harf, rakam, _ ve - içermeli")
    if d["style"] not in STYLES or d["base_kind"] not in BASE_KINDS:
        raise ValueError("biçim bar|tree, taban projected|convex|none olmalı")
    if not (0.8 <= d["spacing"] <= 10 and 10 <= d["critical_angle"] <= 80 and 0.2 <= d["tip_top_width"] <= 2
            and 0.5 <= d["body_width"] <= 4 and 0 <= d["z_lift"] <= 30 and 0.2 <= d["base_thickness"] <= 3):
        raise ValueError("değer panel sınırlarının dışında")
    if not 0.3 <= float(d.get("critical_spacing_factor", 1.0)) <= 1.0:
        raise ValueError("tavan sıklığı 0.3–1 olmalı")
    if d.get("feet_connect", "none") not in FEET_CONNECT:
        raise ValueError("ayak bağlantısı none|minimal|grid olmalı")


def presets() -> list[dict]:
    """Yerleşikler (sırayla) + kullanıcı betikleri (ada göre); aynı id'li kullanıcı betiği yerleşiği gölgeler."""
    user = {}
    d = profiles.user_dir("supports")
    if d.is_dir():
        for f in sorted(d.glob("*.json")):
            try:
                data = json.loads(f.read_text("utf-8"))
                validate(data)
            except (ValueError, TypeError, OSError):
                continue
            user[data["id"]] = dict(data, user=True)
    out = [user.pop(b["id"], b) for b in BUILTIN]
    return out + sorted(user.values(), key=lambda x: x["name"])


def get(pid: str) -> dict:
    for p in presets():
        if p["id"] == pid:
            return p
    raise ValueError(f"bilinmeyen destek betiği '{pid}'")


def save_user(d: dict):
    d = {**{k: d[k] for k in ("id", "name", *KEYS)}, **{k: type(v)(d.get(k, v)) for k, v in OPTIONAL.items()}}
    validate(d)
    folder = profiles.user_dir("supports")
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / f"{d['id']}.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), "utf-8")
    tmp.replace(f)
    return f


def delete_user(pid: str) -> bool:
    f = profiles.user_dir("supports") / f"{pid}.json"
    if f.exists():
        f.unlink()
        return True
    return False


def to_settings(d: dict, base: SupportSettings | None = None) -> SupportSettings:
    """Betiği SupportSettings'e uygular (betikte olmayan alanlar `base`'den, yoksa varsayılandan)."""
    s = base or SupportSettings()
    return replace(s, style=d["style"], z_lift=d["z_lift"],
                   anchors=replace(s.anchors, spacing=d["spacing"], critical_angle=d["critical_angle"],
                                   creases=bool(d.get("creases", s.anchors.creases)),
                                   critical_spacing_factor=float(d.get("critical_spacing_factor",
                                                                       s.anchors.critical_spacing_factor))),
                   bars=replace(s.bars, tip_top_width=d["tip_top_width"], body_width=d["body_width"],
                                braces=bool(d.get("braces", False)), lattice=bool(d.get("lattice", False))),
                   base=replace(s.base, kind=d["base_kind"], thickness=d["base_thickness"],
                                feet_connect=d.get("feet_connect", s.base.feet_connect)))
