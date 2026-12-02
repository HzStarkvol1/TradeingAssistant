"""
Yatırım Terminali - Giriş Noktası (Entry Point)
-----------------------------------------------
Hem doğrudan Python ile hem de PyInstaller tek .exe dosyası olarak
çalıştırılabilir ana başlangıç modülü.
"""

from __future__ import annotations

import os
import sys

# Windows CMD / PowerShell için UTF-8 çıktıyı garanti altına al
if sys.platform == "win32":
    os.environ.setdefault("PYTHONUTF8", "1")
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from src.ui.app import YatirimTerminaliApp


def main() -> None:
    """Uygulamayı başlatır."""
    app = YatirimTerminaliApp()
    app.run()


if __name__ == "__main__":
    main()
