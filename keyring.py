from pathlib import Path
def _f(s, u): return Path.home() / f".{s}-{u}"
def get_password(s, u): return _f(s, u).read_text() if _f(s, u).exists() else None
def set_password(s, u, v): _f(s, u).write_text(v)
