"""Baskı günlüğü (%LOCALAPPDATA%\\Hephaistos\\print_journal.json): yazıcı dosyası her dışa aktarıldığında bir satır;
sonucu ("ok" / "fail") ve notu kullanıcı girer. Yalnız bu bilgisayarda durur."""
from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime
from pathlib import Path

from . import settings
from .formats.goo import GooFile, text

_lock = threading.Lock()          # dışa aktarma arka planda yazar, pencere aynı anda sonuç kaydedebilir


def path() -> Path:
    return settings.path().with_name("print_journal.json")


def _read() -> list[dict]:
    f = path()
    try:
        d = json.loads(f.read_text("utf-8"))
        if isinstance(d, list) and all(isinstance(e, dict) and "id" in e for e in d):
            return d
    except FileNotFoundError:
        return []
    except ValueError:
        pass
    f.replace(f.with_name(f"print_journal.bozuk-{datetime.now():%Y%m%d-%H%M%S}.json"))   # üzerine yazma, kenara al
    return []


def _write(entries: list[dict]) -> None:
    f = path()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(entries, ensure_ascii=False, indent=1), "utf-8")
    tmp.replace(f)


def load() -> list[dict]:
    """Kayıtlar, eskiden yeniye."""
    with _lock:
        return _read()


def record(file: str | Path, project: str, printer, resin, g: GooFile) -> bool:
    """Dışa aktarılan dosyayı ekler. Aynı dosyanın sonucu girilmemiş kaydı varsa o güncellenir (notu kalır).
    Günlük yazılamazsa False: dışa aktarma bu yüzden başarısız sayılmaz."""
    p = g.params
    e = {"date": f"{datetime.now():%Y-%m-%d %H:%M}", "project": project, "file": str(Path(file).resolve()),
         "printer": printer["name"], "resin": resin["name"], "exposure_s": round(p["exposure_time"], 3),
         "bottom_exposure_s": round(p["bottom_exposure_time"], 3), "bottom_layers": p["bottom_layers"],
         "layers": p["total_layers"], "layer_mm": round(p["layer_thickness"], 4), "seconds": p["printing_time"],
         "ml": round(p["total_volume"] / 1000, 2), "cost": round(p["total_price"], 2), "unit": text(p["price_unit"])}
    try:
        with _lock:
            entries = _read()
            old = next((x for x in entries if x.get("file") == e["file"] and not x.get("result")), None)
            if old is not None:
                entries.remove(old)
            entries.append({"id": old["id"] if old else uuid.uuid4().hex, "result": "",
                            "note": old.get("note", "") if old else "", **e})
            _write(entries)
        return True
    except OSError:
        return False


def update(entry_id: str, **changes) -> None:
    """Tek kaydın sonucunu/notunu değiştirir."""
    with _lock:
        entries = _read()
        for e in entries:
            if e["id"] == entry_id:
                e.update(changes)
        _write(entries)
