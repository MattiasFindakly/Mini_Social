"""Kör alla tester:        venv\\Scripts\\python tests\\run.py
Eller bara några:        venv\\Scripts\\python tests\\run.py live scroll
Behövs en gång först:    venv\\Scripts\\pip install -r tests\\requirements.txt

Testerna startar egna servrar på port 8765 med tillfälliga databaser och styr Edge.
Din databas och din server på port 8000 rörs inte.
"""
import os
import subprocess
import sys
from pathlib import Path

wanted = sys.argv[1:]
files = [f for f in sorted(Path(__file__).parent.glob("test_*.py")) if not wanted or any(w in f.stem for w in wanted)]
env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
sys.stdout.reconfigure(encoding="utf-8")
failed = []
for f in files:
    result = subprocess.run([sys.executable, str(f)], env=env, capture_output=True, encoding="utf-8", errors="replace")
    checks = sum(line.startswith("OK ") for line in result.stdout.splitlines())
    print(f"{'FEL' if result.returncode else 'OK '}  {f.stem} ({checks} kontroller)", flush=True)
    if result.returncode:
        failed.append(f.stem)
        print((result.stdout + result.stderr)[-3000:])
print(f"Fel i: {', '.join(failed)}" if failed else "ALLT GICK BRA")
sys.exit(bool(failed))
