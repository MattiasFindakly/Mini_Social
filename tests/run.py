"""Kör alla tester:        venv\\Scripts\\python tests\\run.py
Eller bara några:        venv\\Scripts\\python tests\\run.py live scroll
Behövs en gång först:    venv\\Scripts\\pip install -r tests\\requirements.txt

Fyra testfiler körs samtidigt. Varje fil startar en egen server (port 8765 och uppåt)
med en tillfällig databas och styr Edge. Din databas och din server på port 8000 rörs inte.
"""
import os
import queue
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AT_ONCE = int(os.environ.get("VIMMEL_TEST_AT_ONCE", "2"))  # fler går fortare men kräver mer minne
FIRST_PORT = int(os.environ.get("VIMMEL_TEST_PORT", "8765"))
SLOW = ["test_steg11", "test_steg10", "test_live", "test_chatt"]  # börjar först, så att de inte blir ensamma kvar på slutet

wanted = sys.argv[1:]
files = [f for f in sorted(Path(__file__).parent.glob("test_*.py")) if not wanted or any(w in f.stem for w in wanted)]
files.sort(key=lambda f: f.stem not in SLOW)
sys.stdout.reconfigure(encoding="utf-8")
ports = queue.Queue()
for number in range(AT_ONCE):
    ports.put(FIRST_PORT + number)


def run(f):
    port = ports.get()  # två servrar får aldrig samma port
    try:
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", "VIMMEL_TEST_PORT": str(port)}
        result = subprocess.run([sys.executable, str(f)], env=env, capture_output=True, encoding="utf-8", errors="replace")
    finally:
        ports.put(port)
    checks = sum(line.startswith("OK ") for line in result.stdout.splitlines())
    report = f"{'FEL' if result.returncode else 'OK '}  {f.stem} ({checks} kontroller)"
    if result.returncode:
        report += "\n" + (result.stdout + result.stderr)[-3000:]
    print(report, flush=True)
    return None if result.returncode == 0 else f.stem


with ThreadPoolExecutor(AT_ONCE) as pool:
    failed = [name for name in pool.map(run, files) if name]
print(f"Fel i: {', '.join(failed)}" if failed else "ALLT GICK BRA")
sys.exit(bool(failed))
