"""Build Probewise/Sabr as a one-folder desktop app with PyInstaller.

Build on each target OS separately (Windows build on Windows, Mac build on macOS).
PyInstaller is not cross-platform.

Windows:
  python -m pip install pyinstaller
  python build_app.py

macOS:
  python3 -m pip install pyinstaller
  python3 build_app.py

Output: dist/Sabr/
Run: dist/Sabr/Sabr (or Sabr.exe on Windows)
"""
import os, sys, subprocess
from pathlib import Path

ROOT = Path(__file__).parent
sep = ';' if os.name == 'nt' else ':'
add = [
    (ROOT / 'static', 'static'),
    (ROOT / 'data', 'data'),
]
args = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--name', 'Sabr',
        '--add-data', f'{add[0][0]}{sep}{add[0][1]}',
        '--add-data', f'{add[1][0]}{sep}{add[1][1]}',
        '--hidden-import', 'sklearn.utils._typedefs',  # harmless if absent
        str(ROOT / 'run_desktop.py')]
subprocess.check_call(args)
print('Built dist/Sabr')
