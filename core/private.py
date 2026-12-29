"""Files the app never opens, wherever they are."""
import re

SKIP = (".git", "node_modules", ".venv", "__pycache__")
WORDS = {"key", "keys", "apikey", "apikeys", "credential", "credentials", "secret", "secrets", "cookie", "cookies", "auth", "password", "passwords"}

def hidden(rel):
    """rel starts with the skill's name: notebooklm\\data\\x."""
    parts = rel.lower().replace("/", "\\").split("\\"); name = parts[-1]
    if any(p in SKIP for p in parts[1:-1]) or parts[:2] == ["notebooklm", "data"]: return True
    if name.startswith(".env") or name.endswith((".env", ".pem", ".pfx", ".p12", ".key")) or re.fullmatch(r"(.*[^a-z0-9])?mcp([^a-z0-9].*)?\.json|.*desktop_config\.json|settings(\.local)?\.json|(.*[^a-z0-9])?token\.json|storage[-_]?state\.json", name) or name.startswith("id_rsa"): return True
    return not name.endswith((".md", ".py", ".js", ".ts", ".mjs", ".sh")) and bool(WORDS & set(re.split(r"[^a-z0-9]+", name))) or bool(re.search(r"(?:api[-_ ]?key|credential|secret)s?\.\w+$", name))
