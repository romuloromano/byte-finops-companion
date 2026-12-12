import os
import sys
from pathlib import Path

# Garante que pet_state.json, pricing.json e logs fiquem sempre na pasta do executável/script
if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parent

os.chdir(APP_DIR)

# Evita crash silencioso no modo windowed/noconsole (onde stdout/stderr sao None)
if sys.stdout is None:
    sys.stdout = open(APP_DIR / "byte_app.log", "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = sys.stdout

import socket
import threading
import time
import uvicorn
from PySide6.QtWidgets import QApplication

from main import app
from clients.desktop_pet import DesktopPetWindow
from clients.eula_dialog import ensure_eula_accepted


def is_port_in_use(port: int = 8000) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_backend_thread():
    config = uvicorn.Config(
        app=app,
        host="127.0.0.1",
        port=8000,
        log_level="warning",
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    return server


def main():
    server = None
    if not is_port_in_use(8000):
        server = start_backend_thread()
        for _ in range(30):
            if is_port_in_use(8000):
                break
            time.sleep(0.1)

    qt_app = QApplication(sys.argv)
    if not ensure_eula_accepted():
        sys.exit(0)
    pet = DesktopPetWindow()
    pet.show()

    exit_code = qt_app.exec()
    if server:
        server.should_exit = True
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
