"""Data root = the directory you run cuttr in (or --root)."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path


def data_root(arg: str | None = None) -> Path:
    """The data root: an explicit --root, or the current directory."""
    return Path(arg).expanduser().resolve() if arg else Path.cwd().resolve()


def under(root: Path, rel: str) -> Path:
    """Resolve `rel` inside `root`, refusing anything that escapes it."""
    p = (root / rel).resolve()
    if root.resolve() not in p.parents and p != root.resolve():
        raise ValueError(f"{rel!r} is outside the data root")
    return p


def atomic_write(path: Path, text: str) -> None:
    """Write via a temp file in the same directory, then rename into place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".cuttr-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def ensure_index(root: Path, name: str = ".cuttr") -> Path:
    """The disposable index lives in .cuttr/ with its own .gitignore."""
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    gi = d / ".gitignore"
    if not gi.exists():
        gi.write_text("*\n", encoding="utf-8")
    return d
