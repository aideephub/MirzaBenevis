# MirzaBenevis (میرزا بنویس) — Offline-first Persian Transcriber for Windows
# Copyright (C) 2026 MirzaBenevis Contributors (eitaa.com/AIDEEP)
# Forked from pyTranscriber — Copyright (C) 2019-2025 Raryel C. Souza
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

from __future__ import annotations

import faulthandler
import multiprocessing
import sys


def main() -> int:
    multiprocessing.freeze_support()

    # Early dispatch for isolated ASR worker subprocess BEFORE importing PyQt5
    if "--asr-worker" in sys.argv:
        idx = sys.argv.index("--asr-worker")
        worker_args = sys.argv[idx + 1 :]
        from mirzabenevis.engines.asr_worker import main as asr_worker_main

        return asr_worker_main(worker_args)

    from mirzabenevis.core.hardware import register_windows_cuda_dll_dirs
    from mirzabenevis.core.logging_setup import get_logger, setup_logging
    from mirzabenevis.core.paths import get_logs_dir

    log_path = setup_logging()
    logger = get_logger("main")
    try:
        crash_fh = (get_logs_dir() / "crash.log").open("a", encoding="utf-8")
        faulthandler.enable(file=crash_fh, all_threads=True)
    except Exception:
        pass
    register_windows_cuda_dll_dirs()

    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MirzaBenevis.App")
        except Exception:
            pass

    try:
        from PyQt5.QtCore import Qt
        from PyQt5.QtGui import QIcon
        from PyQt5.QtWidgets import QApplication, QMessageBox

        from mirzabenevis.core.paths import get_app_icon_path

        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

        app = QApplication(sys.argv)
        app.setApplicationName("MirzaBenevis")

        icon_path = get_app_icon_path(prefer_ico=(sys.platform == "win32"))
        if icon_path is not None:
            app.setWindowIcon(QIcon(str(icon_path)))

        from mirzabenevis.ui.main_window import MainWindow

        window = MainWindow(app)
        window.show()
        return app.exec_()
    except Exception:
        logger.exception("Unhandled fatal error in MirzaBenevis")
        try:
            from PyQt5.QtWidgets import QApplication, QMessageBox

            if QApplication.instance() is None:
                QApplication(sys.argv)
            QMessageBox.critical(
                None,
                "MirzaBenevis",
                f"MirzaBenevis encountered an unexpected error.\nDetails were saved to:\n{log_path}",
            )
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
