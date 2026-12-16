"""Warnings about a cutsheet.

A `?` is a normal state for a sheet that hasn't been weighed yet, so missing
weights are not lint errors. Once a sheet reaches the configured received stage,
missing weights are listed as informational notes only. Structural problems
(unknown species, duplicate cut numbers) are real warnings.
"""
from __future__ import annotations

from .model import Sheet
from .parse import Warning


def lint_sheet(s: Sheet, cfg) -> list[Warning]:
    out: list[Warning] = []

    def add(code, message, severity="warning"):
        out.append(Warning(s.path, 1, code, message, severity))

    if s.species not in cfg.species:
        add("unknown-species", f"no definition for species {s.species!r}", "error")

    seen: set[int] = set()
    for cut in s.cuts:
        if cut.number in seen:
            add("duplicate-cut", f"cut number {cut.number} is used more than once", "error")
        seen.add(cut.number)
        if not cut.name:
            add("unnamed-cut", f"cut {cut.number} has no name")

    if s.status == cfg.received_status:
        if s.live_weight is None:
            add("missing-live-weight", "live weight is unknown (shown as '?')", "info")
        if s.hanging_weight is None and s.carcass_weight is None:
            add("missing-carcass-weight", "hanging and carcass weights unknown; yields show '?'", "info")
        for cut in s.cuts:
            if cut.weight is None:
                add("missing-cut-weight",
                    f"{cut.name or 'cut ' + str(cut.number)}: weight unknown (shown as '?')", "info")
    return out
