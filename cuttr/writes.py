"""Write errors and small name rules shared by the CLI and the server."""
from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

from .paths import under


class WriteError(Exception):
    """A user-correctable write problem, shown as a message rather than a traceback."""


def safe_name(name: str) -> str:
    """Trim a sheet ID so it stays one filename stem (no validation of format)."""
    name = name.strip().strip("/\\")
    name = re.sub(r"[<>:\"|?*\x00-\x1f]", "", name)
    if not name:
        raise WriteError("the ID is empty")
    return name


def trash(root: Path, rel: str) -> str:
    """Move a cutsheet into `.trash/` so a delete can be undone by hand."""
    src = under(root, rel)
    if not src.is_file():
        raise WriteError(f"{rel} is not a cutsheet file")
    name = f"{datetime.now():%Y%m%d-%H%M%S}-{src.stem}{src.suffix}"
    dest = under(root, ".trash") / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dest))
    return dest.relative_to(root).as_posix()
