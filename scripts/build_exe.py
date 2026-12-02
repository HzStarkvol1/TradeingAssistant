"""
Tek .exe Derleme Betiği (PyInstaller --onefile)
-----------------------------------------------
Uygulamayı tek bir çalıştırılabilir dosya (YatirimTerminali.exe) olarak
proje kök dizinine (göz önünde olacak şekilde) derler.
Kaynak dosyalar 'src/' klasöründe ayrı tutulur.
"""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile


def build() -> None:
    root = Path(__file__).resolve().parent.parent
    entry_point = root / "src" / "main.py"
    css_file = root / "src" / "ui" / "styles.tcss"
    temp_base = Path(tempfile.gettempdir()) / "yatirim_terminali_pyi"
    work_dir = temp_base / "work"
    spec_dir = temp_base / "spec"

    work_dir.mkdir(parents=True, exist_ok=True)
    spec_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--console",
        "--name",
        "YatirimTerminali",
        "--distpath",
        str(root),
        "--workpath",
        str(work_dir),
        "--specpath",
        str(spec_dir),
        "--paths",
        str(root),
        "--add-data",
        f"{css_file};src/ui",
        "--collect-submodules",
        "textual",
        "--collect-data",
        "textual",
        "--collect-submodules",
        "yfinance",
        "--collect-data",
        "yfinance",
        str(entry_point),
    ]

    print("Tek .exe derleniyor:", " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=str(root))
    print(f"\nBaşarılı! Çalıştırılabilir dosya: {root / 'YatirimTerminali.exe'}")


if __name__ == "__main__":
    build()
