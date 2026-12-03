"""Shared warning type. cuttr has no note parser: the .md file is the record."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Warning:
    path: str
    line: int
    code: str
    message: str
    severity: str = "warning"   # warning | info | error
    fix: dict | None = None

    def as_dict(self) -> dict:
        return {"path": self.path, "line": self.line, "code": self.code,
                "message": self.message, "severity": self.severity}
