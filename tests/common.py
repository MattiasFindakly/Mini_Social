"""Startar Vimmel med tillfällig databas och bildmapp."""
import atexit
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
WORK = Path(tempfile.gettempdir()) / "vimmel-test"  # tillfälliga databaser och skärmbilder
SHOTS = WORK / "shots"
SHOTS.mkdir(parents=True, exist_ok=True)
PORT = os.environ.get("VIMMEL_TEST_PORT", "8765")
URL = f"http://127.0.0.1:{PORT}"
sys.stdout.reconfigure(encoding="utf-8")
made = []  # tillfälliga mappar som städas bort efteråt


def clean_up():
    for folder in made:
        for _ in range(30):  # servern kan hålla kvar sin loggfil en kort stund
            shutil.rmtree(folder, ignore_errors=True)
            if not folder.exists():
                break
            time.sleep(0.1)


atexit.register(clean_up)


def temp_folder():
    made.append(Path(tempfile.mkdtemp(dir=WORK)))
    return made[-1]


def old_version(commit):
    """main.py från ett tidigare steg, hämtad ur git, för att testa att gamla databaser går att uppgradera."""
    folder = temp_folder()
    (folder / "static").mkdir()
    code = subprocess.run(["git", "show", f"{commit}:main.py"], cwd=PROJECT, capture_output=True, check=True)
    (folder / "old_main.py").write_bytes(code.stdout)
    return folder


def status(path, data=None, headers=None):
    req = urllib.request.Request(URL + path, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def check(ok, what):
    print(("OK   " if ok else "FEL  ") + what)
    if not ok:
        raise AssertionError(what)


@contextmanager
def vimmel(seed=None, bots=False, live="0", drama="0"):
    tmp = temp_folder()
    db_file, uploads = tmp / "test.db", tmp / "uploads"
    if seed:
        seed(db_file, uploads)
    log = open(tmp / "server.log", "w", encoding="utf-8")
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--port", PORT],
        cwd=PROJECT, stdout=log, stderr=log,
        env={**os.environ, "VIMMEL_DB": str(db_file), "VIMMEL_UPLOADS": str(uploads),
             "VIMMEL_BOTS": "1" if bots else "0", "VIMMEL_LIVE": live, "VIMMEL_DRAMA": drama},
    )
    try:
        for _ in range(100):
            try:
                if status("/") == 200:
                    break
            except OSError:
                time.sleep(0.1)
        check(server.poll() is None, "servern kör")
        yield db_file, uploads
    except Exception:
        log.flush()
        print((tmp / "server.log").read_text(encoding="utf-8", errors="replace")[-3000:])
        raise
    finally:
        server.terminate()
        server.wait(timeout=10)
        log.close()
