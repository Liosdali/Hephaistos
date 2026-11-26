"""Uygulamayı başlatır: python -m hephaistos.app [model dosyaları...]"""
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from .main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Hephaistos")
    w = MainWindow()
    w.show()
    if len(sys.argv) > 1:
        w.load_paths([Path(p) for p in sys.argv[1:]])
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
