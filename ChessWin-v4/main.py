"""Launch ChessWin desktop analysis."""
import sys
from PySide6.QtWidgets import QApplication
from chess_assistant.gui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == '__main__':
    raise SystemExit(main())
