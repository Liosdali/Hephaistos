from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
REF_DIR = ROOT / "3D print"
GOO_DIR = REF_DIR / "Dilimlenmiş"


def goo_files():
    return sorted(GOO_DIR.glob("*.goo")) if GOO_DIR.exists() else []


@pytest.fixture(scope="session")
def small_goo():
    files = goo_files()
    if not files:
        pytest.skip("referans .goo dosyaları yok")
    return min(files, key=lambda p: p.stat().st_size)


@pytest.fixture(autouse=True)
def _isolated_user_data(tmp_path, monkeypatch):
    """Testler gerçek %LOCALAPPDATA%/Hephaistos (ayarlar, son projeler, kullanıcı profilleri) dosyalarına dokunmaz."""
    if "HEPHAISTOS_DATA" not in __import__("os").environ:
        monkeypatch.setenv("HEPHAISTOS_DATA", str(tmp_path / "_userdata"))


@pytest.fixture(autouse=True)
def _no_unsaved_question(monkeypatch):
    """Görünen pencere kapanırken çıkan "kaydedilsin mi?" kutusu testi kilitlemesin."""
    import sys
    mw = sys.modules.get("hephaistos.app.main_window")
    if mw is not None:
        monkeypatch.setattr(mw.MainWindow, "_ask_unsaved", lambda self: "discard", raising=False)
