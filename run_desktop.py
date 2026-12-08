"""Desktop entry point: starts Flask and opens browser. Stores data in per-user folder."""
import os, sys, threading, webbrowser
from pathlib import Path

def user_data_dir():
    if sys.platform == 'win32':
        base = Path(os.environ.get('APPDATA', Path.home() / 'AppData' / 'Roaming'))
    elif sys.platform == 'darwin':
        base = Path.home() / 'Library' / 'Application Support'
    else:
        base = Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local' / 'share'))
    p = base / 'Sabr'
    p.mkdir(parents=True, exist_ok=True)
    return p

# set DB path before importing app
os.environ.setdefault('DSS_DB', str(user_data_dir() / 'dss.sqlite'))

from app import app, BASE
import app as appmod

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    threading.Timer(1.0, lambda: webbrowser.open(f'http://127.0.0.1:{port}')).start()
    app.run(host='127.0.0.1', port=port, debug=False)
