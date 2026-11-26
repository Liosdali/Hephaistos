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
