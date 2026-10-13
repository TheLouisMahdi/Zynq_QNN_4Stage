from __future__ import annotations

import traceback


def _run() -> int:
    try:
        from run_gui import main

        return main()
    except Exception as exc:
        from PySide6.QtWidgets import QApplication, QMessageBox

        app = QApplication.instance() or QApplication([])
        message = QMessageBox()
        message.setIcon(QMessageBox.Icon.Critical)
        message.setWindowTitle("Zynq QNN startup error")
        message.setText("The Zynq QNN GUI could not start.")
        message.setInformativeText(str(exc))
        message.setDetailedText(traceback.format_exc())
        message.exec()
        return 1


if __name__ == "__main__":
    raise SystemExit(_run())
