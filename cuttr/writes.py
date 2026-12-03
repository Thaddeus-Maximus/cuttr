"""Write errors and small name rules shared by the CLI and the server."""
from __future__ import annotations

import re


class WriteError(Exception):
    """A user-correctable write problem, shown as a message rather than a traceback."""


def safe_name(name: str) -> str:
    """Trim a sheet ID so it stays one filename stem (no validation of format)."""
    name = name.strip().strip("/\\")
    name = re.sub(r"[<>:\"|?*\x00-\x1f]", "", name)
    if not name:
        raise WriteError("the ID is empty")
    return name
