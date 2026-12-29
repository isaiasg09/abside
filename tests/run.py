"""Runs every test file at the same time, each in its own process and sandboxes. `python tests/run.py name` runs only those."""
import importlib, subprocess, sys, time, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

here = Path(__file__).resolve().parent
files = [f"test_{n}" for n in sys.argv[1:]] or sorted(f.stem for f in here.glob("test_*.py"))
sys.path.insert(0, str(here.parent)); mods = [importlib.import_module(f"tests.{f}") for f in files]
names = [f"{m.__name__[6:]}.{n}" for m in mods for n, c in vars(m).items() if isinstance(c, type) and issubclass(c, unittest.TestCase) and c.__module__ == m.__name__ and unittest.defaultTestLoader.getTestCaseNames(c)]
def one(n):
    t = time.time(); r = subprocess.run([sys.executable, "-m", "unittest", f"tests.{n}"], cwd=here.parent, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return n, r.returncode, r.stderr, time.time() - t
with ThreadPoolExecutor(10) as ex: done = list(ex.map(one, names))
for n, code, err, t in done:
    if code: print(f"===== {n}\n{err[-6000:]}")
for n, code, err, t in done: print(f"{'ok  ' if not code else 'FAIL'} {n:30} {t:5.1f}s  {next((l for l in err.splitlines() if l.startswith('Ran ')), '')}")
sys.exit(any(c for _, c, _, _ in done))
