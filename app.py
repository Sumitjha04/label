"""Application entry point for OfficeLabel Pro."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from src.constants import APP_NAME, APP_PUBLISHER, APP_VERSION
from src.storage.database import DatabaseManager
from src.ui.main_window import MainWindow
from src.ui.theme import CORPORATE_STYLESHEET


def resource_path(relative_path: str) -> Path:
    """Resolve asset paths for both source execution and PyInstaller frozen bundles."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative_path


def main() -> int:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "OfficeLabelSystems.OfficeLabelPro.1.0"
            )
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(APP_PUBLISHER)
    app.setStyle("Fusion")
    app.setStyleSheet(CORPORATE_STYLESHEET)

    icon_png = resource_path("assets/icons/app_icon.png")
    icon_ico = resource_path("assets/icons/app_icon.ico")
    app_icon = QIcon()
    if icon_ico.exists():
        app_icon = QIcon(str(icon_ico))
    elif icon_png.exists():
        app_icon = QIcon(str(icon_png))
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    db = DatabaseManager()
    window = MainWindow(db=db, app_icon=app_icon)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
