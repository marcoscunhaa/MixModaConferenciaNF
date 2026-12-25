from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from ui.theme import apply_theme
from ui.window import MainWindow


def main() -> None:
    app = QApplication(sys.argv)
    apply_theme(app)
    win = MainWindow()
    win.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
