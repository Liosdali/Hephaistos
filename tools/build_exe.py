"""Windows paketi: .venv/Scripts/python tools/build_exe.py  →  dist/Hephaistos/Hephaistos.exe"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
args = [
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name", "Hephaistos",
    "--add-data", f"{ROOT / 'hephaistos' / 'profiles'};hephaistos/profiles",
    "--collect-all", "pyvista", "--collect-all", "pyvistaqt", "--collect-all", "vtkmodules",
    "--collect-all", "trimesh", "--collect-all", "manifold3d", "--collect-all", "pymeshfix",
    "--collect-submodules", "skimage", "--collect-submodules", "scipy",
    "--hidden-import", "numba", "--hidden-import", "rtree", "--hidden-import", "shapely",
    "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"), "--specpath", str(ROOT / "build"),
    str(ROOT / "tools" / "run_app.py"),
]
sys.exit(subprocess.call(args, cwd=ROOT))
