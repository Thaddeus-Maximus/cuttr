"""Warnings about a cutsheet. Unknown numbers are shown as `?` and listed here."""
from __future__ import annotations

from .model import Sheet
from .parse import Warning


def lint_sheet(s: Sheet, species: dict) -> list[Warning]:
    out: list[Warning] = []

    def add(code, message, severity="info"):
        out.append(Warning(s.path, 1, code, message, severity))

    if s.species not in species:
        add("unknown-species", f"no definition for species {s.species!r}", "error")
    if s.live_weight is None:
        add("missing-live-weight", "live weight unknown (shown as '?')")
    if s.hanging_weight is None and s.carcass_weight is None:
        add("missing-carcass-weight", "hanging and carcass weights unknown; yields shown as '?'")
    for cut in s.cuts:
        if cut.weight is None:
            add("missing-cut-weight", f"{cut.name or 'cut ' + str(cut.number)}: weight unknown (shown as '?')")
        if not cut.name:
            add("unnamed-cut", f"cut {cut.number} has no name")

    seen: set[int] = set()
    for cut in s.cuts:
        if cut.number in seen:
            add("duplicate-cut", f"cut number {cut.number} is used more than once", "error")
        seen.add(cut.number)
    return out
