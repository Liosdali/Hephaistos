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
    from PySide6.QtWidgets import QMessageBox
    from ..core import project as P
    if P.has_recovery():
        r = QMessageBox.question(w, "Kurtarma", "Önceki oturum düzgün kapanmamış. Otomatik kaydedilen proje geri yüklensin mi?")
        if r == QMessageBox.Yes:
            w.open_project(P.autosave_path(), recovered=True)
        else:
            P.clear_recovery()
    if len(sys.argv) > 1:
        w.load_paths([Path(p) for p in sys.argv[1:]])
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
