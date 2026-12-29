"""Double-click start: one server for all windows, which stops when the last window closes.

app.pyw                 your real skills
app.pyw --practice      a practice copy to try things on. Add --new to start it fresh
"""
import json, msvcrt, os, subprocess, sys, time, traceback, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE)); sys.dont_write_bytecode = True
BROWSERS = [Path(os.environ.get(v, "C:/none")) / p for p in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe") for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]

def say(text):
    import ctypes; ctypes.windll.user32.MessageBoxW(0, text, "Skill Manager", 0x10)

def window(url, data):
    """Opens the browser he already has, without tabs, with its own small profile. The process ends when its last window closes."""
    if test := os.environ.get("SKILL_MANAGER_BROWSER"): return subprocess.Popen([*test.split("|"), url])
    exe = next((b for b in BROWSERS if b.is_file()), None)
    if not exe: raise SystemExit("The app needs Microsoft Edge or Google Chrome, and didn't find them.")
    return subprocess.Popen([str(exe), f"--app={url}", f"--user-data-dir={data / 'browser'}", "--no-first-run", "--no-default-browser-check", "--disable-background-mode", "--disable-sync", "--disable-extensions", "--window-size=1440,900"])

def running(data):
    """The address of the app that is already open, or None."""
    try:
        r = json.loads((data / "running.json").read_text()); q = urllib.request.Request(f"http://127.0.0.1:{r['port']}/api/tick", headers={"X-Token": r["token"]})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=3): return f"http://127.0.0.1:{r['port']}/#{r['token']}"
    except (OSError, ValueError, KeyError): return None

def main(settings):
    from core.config import Config
    from server import App, start
    cfg = Config(settings); cfg.data.mkdir(exist_ok=True); note = cfg.data / "running.json"
    lock = open(cfg.data / "app.lock", "a+b"); lock.seek(0)
    try: msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)  # Windows frees it when the process ends, also after a crash
    except OSError:
        for _ in range(60):
            if url := running(cfg.data): window(url, cfg.data); return
            time.sleep(.25)
        raise SystemExit("The app is already starting or closing. Wait a few seconds and open it again.")
    app = App(cfg); server = start(app); port = server.server_address[1]
    note.write_text(json.dumps({"port": port, "token": app.token}))
    try:
        window(f"http://127.0.0.1:{port}/#{app.token}", cfg.data).wait(); quiet = 0
        # The process we started can end while a window is open: the browser may hand it to one that already runs. It holds this file open as long as it lives.
        while quiet < 3: time.sleep(1); quiet = 0 if app.working() or (cfg.data / "browser/lockfile").exists() or time.monotonic() - app.asked < 3 else quiet + 1
    finally: note.unlink(missing_ok=True); server.shutdown()

def settings_file(args, here=HERE):
    from core.config import default_settings
    return args[args.index("--settings") + 1] if "--settings" in args else default_settings(here)

if __name__ == "__main__":
    args = sys.argv[1:]
    try:
        if "--practice" in args:
            from tests.practice import build
            main(build("--new" in args))
        else: main(settings_file(args, HERE))
    except SystemExit as e:
        if e.code: say(str(e.code))
    except Exception:
        (HERE / "data").mkdir(exist_ok=True); (HERE / "data/start-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        say(f"The app couldn't start. Nothing was changed.\n\nThe reason is in {HERE / 'data' / 'start-error.txt'}")
