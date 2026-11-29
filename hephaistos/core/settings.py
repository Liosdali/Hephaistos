"""Uygulama ayarları (%LOCALAPPDATA%\\Hephaistos\\settings.json; HEPHAISTOS_DATA ile değiştirilebilir).

Varsayılan yazıcı/reçine, otomatik kayıt aralığı ve son projeler listesi. Bozuk/eksik dosya varsayılanlara
düşer; yazım atomiktir.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

MAX_RECENT = 8


@dataclass
class Settings:
    default_printer: str = "saturn3ultra"
    default_resin: str = "normal"
    autosave_minutes: int = 2          # 0 = kapalı
    recent_projects: list[str] = field(default_factory=list)
    prepare: dict = field(default_factory=dict)   # Tek tık hazırla son ayarları (core/prepare.PrepareSettings)

    def add_recent(self, path: str | Path) -> None:
        p = str(Path(path).resolve())
        self.recent_projects = [p] + [r for r in self.recent_projects if r != p]
        del self.recent_projects[MAX_RECENT:]


def path() -> Path:
    base = Path(os.environ.get("HEPHAISTOS_DATA") or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Hephaistos")
    return base / "settings.json"


def load() -> Settings:
    try:
        d = json.loads(path().read_text("utf-8"))
        s = Settings()
        for k in asdict(s):
            if k in d:
                setattr(s, k, d[k])
        s.autosave_minutes = max(0, int(s.autosave_minutes))
        s.recent_projects = [str(r) for r in s.recent_projects][:MAX_RECENT]
        if not isinstance(s.prepare, dict):
            s.prepare = {}
        if not isinstance(s.prepare, dict):
            s.prepare = {}
        return s
    except (OSError, ValueError, TypeError):
        return Settings()


def save(s: Settings) -> None:
    f = path()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(s), ensure_ascii=False, indent=2), "utf-8")
    tmp.replace(f)
