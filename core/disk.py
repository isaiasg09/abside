"""Small, careful steps on the disk. There is no recursive delete here, on purpose."""
import _winapi, hashlib, os, tempfile, threading, time
from pathlib import Path

sync = os.fsync  # waits until the drive has the data, so a power cut can't lose it. Most tests switch it off for speed

def is_link(p): return os.path.islink(p) or os.path.isjunction(p)
def there(p): return os.path.lexists(p)
def long(p):
    p = os.path.abspath(p)
    return p if p.startswith("\\\\?\\") else "\\\\?\\" + p
def same(a, b): return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
def digest(data): return None if data is None else hashlib.sha256(data).hexdigest()

def target(p):
    """Where a junction points, without the prefix Windows adds. None when it isn't a link."""
    return os.readlink(p).removeprefix("\\\\?\\") if is_link(p) else None

def points_to(link, folder):
    t = target(link)
    return t is not None and same(t, folder)

def make_junction(link, folder): _winapi.CreateJunction(str(folder), str(link))
def remove_junction(link, folder):
    if not points_to(link, folder): raise OSError(f"This is not the expected link: {link}")
    os.rmdir(link)

def patient(act, still=lambda: None, tries=8, pause=.25):
    """A search, a virus check or our own board can hold a file for a moment, and Windows says no until then. still() stops when waiting made the act wrong."""
    for left in range(tries - 1, -1, -1):
        try: return act()
        except PermissionError:
            if not left: raise
            time.sleep(pause); still()

class Changed(OSError):
    """Another program was there first, and the app did nothing to it."""

def read(p):
    def act():
        with open(long(p), "rb") as f: return f.read()
    try: return patient(act, tries=4, pause=.05)
    except FileNotFoundError: return None

ANY = object()
writing = threading.RLock()  # two writes of one file would share its temporary file

def write(p, data, was=ANY):
    """All or nothing: a stop in the middle leaves the old file. was: the text that is replaced, or None when there must be no file yet, so newer work written meanwhile is never lost. The name of the temporary file is fixed, so recovery can find it."""
    tmp = str(p) + ".skill-manager.tmp"
    def still():
        if was is not ANY and read(p) != was: raise Changed("it was changed by another program")
    def swap(): still(); os.replace(long(tmp), long(p))
    with writing:
        try:
            with open(long(tmp), "wb") as f:
                f.write(data); f.flush(); sync(f.fileno())
            patient(swap)
        except OSError:
            try: os.remove(long(tmp))
            except OSError: pass
            raise

def files(folder, skip=()):
    """[(relative path, entry)] of a folder. Stops at any link inside, so nothing outside the folder is read."""
    out, todo = [], [(long(folder), "")]
    while todo:
        d, rel = todo.pop()
        with os.scandir(d) as entries:
            for e in entries:
                r = rel + e.name
                if e.is_symlink() or e.is_junction(): raise LinkInside(r)
                if e.is_dir():
                    if e.name not in skip: todo.append((e.path, r + "\\"))
                else: out.append((r, e))
    return out

class LinkInside(Exception):
    """A skill with a link inside could lead to private files."""

def signature(folder):
    """Changes when a file inside is added, removed or edited."""
    h = hashlib.sha256()
    for r, e in sorted(files(folder), key=lambda x: x[0]):
        s = e.stat(); h.update(f"{r}|{s.st_size}|{s.st_mtime_ns}\n".encode("utf-8", "surrogatepass"))
    return h.hexdigest()

def size(folder): return sum(e.stat().st_size for _, e in files(folder))
