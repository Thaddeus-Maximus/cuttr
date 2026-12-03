"""YAML frontmatter, round-tripped with ruamel.yaml (comments and order kept)."""
from __future__ import annotations

import io
from pathlib import Path

from ruamel.yaml import YAML

from .paths import atomic_write

_yaml = YAML()
_yaml.preserve_quotes = True


def split(text: str) -> tuple[object, str]:
    """→ (frontmatter, body). No frontmatter gives an empty map."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n")
    if text.startswith("---\n"):
        head, sep, rest = text[4:].partition("\n---")
        if sep:
            data = _yaml.load(head) or {}
            return data, rest.lstrip("\n")
    return _yaml.load("") or {}, text


def read(path: Path) -> tuple[object, str]:
    return split(path.read_text(encoding="utf-8-sig"))


def write(path: Path, data: object, body: str) -> None:
    buf = io.StringIO()
    _yaml.dump(data, buf)
    atomic_write(path, "---\n" + buf.getvalue() + "---\n" + body)
