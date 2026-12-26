"""UVtools komut satırı köprüsü — .goo'yu diğer yazıcı biçimlerine (ctb, pwmx, …) dönüştürmek için.

UVtools ayrı kurulur (https://github.com/sn4k3/UVtools). `UVtoolsCmd convert <girdi> <hedef-uzantı> <çıktı>`.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path


class UVtoolsNotFound(RuntimeError):
    pass


CANDIDATES = [
    Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "UVtools" / "UVtoolsCmd.exe",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "UVtools" / "UVtoolsCmd.exe",
]


def find() -> Path | None:
    env = os.environ.get("UVTOOLS_CMD")
    if env and Path(env).exists():
        return Path(env)
    w = shutil.which("UVtoolsCmd")
    if w:
        return Path(w)
    for c in CANDIDATES:
        if c.exists():
            return c
    return None


def _require() -> Path:
    exe = find()
    if exe is None:
        raise UVtoolsNotFound("UVtools bulunamadı. Kurun (winget install UVtools) ya da UVTOOLS_CMD ortam "
                              "değişkeniyle UVtoolsCmd.exe yolunu belirtin.")
    return exe


def via_goo(path: Path, write):
    """`write(goo_yolu)` ile geçici klasöre .goo yazar, `path` biçimine dönüştürür. Döner: write'ın sonucu."""
    _require()                                       # uzun dilimlemeden önce
    with tempfile.TemporaryDirectory(prefix="hephaistos_") as d:
        goo = Path(d) / f"{path.stem}.goo"
        out = write(goo)
        convert(goo, path)
    return out


def build_command(exe: Path, src: Path, dst: Path) -> list[str]:
    return [str(exe), "convert", str(src), dst.suffix.lstrip(".").lower(), str(dst)]


def convert(src: str | Path, dst: str | Path, timeout: int = 1800) -> Path:
    exe = _require()
    src, dst = Path(src), Path(dst)
    r = subprocess.run(build_command(exe, src, dst), capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0 or not dst.exists():
        raise RuntimeError(f"UVtools dönüştürme başarısız ({r.returncode}): {r.stderr.strip() or r.stdout.strip()}")
    return dst
