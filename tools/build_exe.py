"""Windows paketi: .venv/Scripts/python tools/build_exe.py  →  dist/Hephaistos/Hephaistos.exe"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# uygulama ikonu (onaylı tasarım A): çok boyutlu .ico, hephaistos/app/brand.py'den üretilir
sys.path.insert(0, str(ROOT))
from PySide6.QtWidgets import QApplication  # noqa: E402

from hephaistos.app.brand import write_ico  # noqa: E402

_qt = QApplication.instance() or QApplication([])
(ROOT / "build").mkdir(exist_ok=True)
ICON = write_ico(ROOT / "build" / "hephaistos.ico")
args = [
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name", "Hephaistos",
    "--icon", str(ICON),
    "--add-data", f"{ROOT / 'hephaistos' / 'profiles'};hephaistos/profiles",
    "--add-data", f"{ROOT / 'docs' / 'KULLANIM.md'};docs",
    "--collect-all", "pyvista", "--collect-all", "pyvistaqt", "--collect-all", "vtkmodules",
    "--collect-all", "trimesh", "--collect-all", "manifold3d", "--collect-all", "pymeshfix",
    "--collect-submodules", "skimage", "--collect-submodules", "scipy",
    "--hidden-import", "numba", "--hidden-import", "rtree", "--hidden-import", "shapely",
    # kullanılmayan büyük paketler
    "--exclude-module", "tkinter", "--exclude-module", "IPython",  # matplotlib GEREKLİ: pyvista.plotting.colors
    "--exclude-module", "PySide6.QtQuick", "--exclude-module", "PySide6.QtQml", "--exclude-module", "PySide6.QtPdf",
    "--exclude-module", "PySide6.QtWebEngineCore", "--exclude-module", "PySide6.QtMultimedia",
    "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"), "--specpath", str(ROOT / "build"),
    str(ROOT / "tools" / "run_app.py"),
]
rc = subprocess.call(args, cwd=ROOT)
if rc:
    sys.exit(rc)

# Derleme sonrası budama: uygulamanın hiç yüklemediği dosyalar (selftest + 3B açılışla doğrulandı)
internal = ROOT / "dist" / "Hephaistos" / "_internal"
PRUNE = [
    "cv2/opencv_videoio_ffmpeg*.dll",          # video G/Ç
    "PySide6/opengl32sw.dll",                   # yazılımsal OpenGL yedeği
    "PySide6/translations",
    "PySide6/Qt6Pdf*.dll", "PySide6/Qt6Qml*.dll", "PySide6/Qt6Quick*.dll",
    "PySide6/Qt6VirtualKeyboard*.dll", "PySide6/plugins/qmltooling", "PySide6/plugins/virtualkeyboard",
]
import shutil
freed = 0
for pat in PRUNE:
    for f in internal.glob(pat):
        size = sum(x.stat().st_size for x in f.rglob("*")) if f.is_dir() else f.stat().st_size
        shutil.rmtree(f) if f.is_dir() else f.unlink()
        freed += size
total = sum(x.stat().st_size for x in (ROOT / "dist" / "Hephaistos").rglob("*") if x.is_file())
shutil.copy2(ROOT / "README.md", ROOT / "dist" / "Hephaistos" / "README.md")  # paketin yanında okunur belge
print(f"budama: {freed / 1e6:.0f} MB silindi, paket {total / 1e6:.0f} MB")
