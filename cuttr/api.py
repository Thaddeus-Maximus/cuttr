"""Operations shared by the CLI and the web server."""
from __future__ import annotations

import json
from pathlib import Path

from . import config, pdf as pdf_mod
from . import sheets as sheets_mod
from .index import Index
from .model import build
from .writes import WriteError, safe_name


class Cuttr:
    def __init__(self, root: Path):
        self.root = root
        self.cfg = config.load(root)
        self.index = Index(root, self.cfg)

    @property
    def db(self):
        return self.index.db

    @property
    def config(self):
        return self.cfg

    def refresh(self) -> bool:
        return self.index.refresh()

    def definition(self, species: str) -> dict:
        d = self.cfg.species.get(species)
        if d is None:
            raise WriteError(f"no cut definition for {species!r}")
        return d

    def species(self) -> dict:
        return self.cfg.species

    def warnings(self, include_info: bool = True):
        return self.index.warnings(include_info)

    def sheet_rows(self):
        return self.index.sheets()

    def sheet(self, eid: str):
        row = self.index.sheet(eid)
        if row is None:
            return None
        return build(row["id"], row["species"], row["path"],
                     json.loads(row["fields"]), row["body"] or "")

    def sheets(self):
        out = []
        for row in self.sheet_rows():
            out.append(build(row["id"], row["species"], row["path"],
                             json.loads(row["fields"]), row["body"] or ""))
        return out

    def create(self, form) -> str:
        eid = safe_name(form.get("id", ""))
        species = form.get("species") or self.cfg.raw["default_species"]
        if species not in self.cfg.species:
            raise WriteError(f"no cut definition for {species!r}")
        flags = {k: bool(form.get("copy_" + k)) for k in
                 ("carcass", "weights", "subs", "treatment", "bone", "packaging", "packages", "notes")}
        template = self.sheet(form["template"].strip()) if form.get("template") else None
        if form.get("template") and template is None:
            raise WriteError(f"template {form['template']!r} not found")
        sheets_mod.create(self.root, self.cfg, eid, species, flags, template)
        self.index.refresh(force=True)
        return eid

    def save(self, eid: str, form) -> None:
        s = self.sheet(eid)
        if s is None:
            raise WriteError(f"no cutsheet for {eid!r}")
        sheets_mod.save(self.root, self.cfg, s, form)
        self.index.refresh(force=True)

    def markdown(self, eid: str) -> str:
        s = self.sheet(eid)
        if s is None:
            raise WriteError(f"no cutsheet for {eid!r}")
        return (self.root / s.path).read_text(encoding="utf-8-sig")

    def pdf(self, eid: str) -> bytes:
        s = self.sheet(eid)
        if s is None:
            raise WriteError(f"no cutsheet for {eid!r}")
        return pdf_mod.build(s, self.cfg, self.definition(s.species))

    def summary(self) -> dict:
        q = lambda sql: self.db.execute(sql).fetchone()[0]  # noqa: E731
        return {"sheets": q("SELECT count(*) FROM sheets"),
                "cuts": q("SELECT count(*) FROM cuts"),
                "warnings": q("SELECT count(*) FROM warnings")}

    def summary_text(self) -> str:
        s = self.summary()
        return f"{s['sheets']} cutsheets, {s['cuts']} cuts, {s['warnings']} warnings"
