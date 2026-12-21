"""Operations shared by the CLI and the web server."""
from __future__ import annotations

import json
from pathlib import Path

from . import config, frontmatter, inventory as inv_mod, pdf as pdf_mod
from . import sheets as sheets_mod
from .index import Index
from .model import InventoryItem, build, number
from .writes import WriteError, safe_name, trash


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
                     json.loads(row["fields"]), row["body"] or "",
                     self.cfg.statuses[0][0])

    def sheets(self):
        out = []
        for row in self.sheet_rows():
            out.append(build(row["id"], row["species"], row["path"],
                             json.loads(row["fields"]), row["body"] or "",
                             self.cfg.statuses[0][0]))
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

    def inventory(self) -> list[InventoryItem]:
        out = []
        for r in inv_mod.items(self.root, self.cfg):
            out.append(InventoryItem(
                id=str(r.get("id", "")), name=str(r.get("name", "")),
                size=number(r.get("size")),
                count=int(number(r.get("count")) or 1),
                unit=str(r.get("unit") or self.cfg.unit),
                source=str(r.get("source") or ""),
                cut=int(n) if (n := number(r.get("cut"))) is not None else None,
                date=str(r.get("date") or ""), notes=str(r.get("notes") or "")))
        return out

    def apply_inventory(self, updates=(), additions=()) -> list[str]:
        return inv_mod.apply(self.root, self.cfg, updates, additions)

    def add_inventory(self, form) -> str:
        return inv_mod.add(self.root, self.cfg, dict(form))

    def update_inventory(self, eid: str, form) -> None:
        inv_mod.update(self.root, self.cfg, eid, dict(form))

    def delete_inventory(self, eid: str) -> None:
        inv_mod.delete(self.root, self.cfg, eid)

    @property
    def statuses(self):
        return self.cfg.statuses

    def status_label(self, key: str) -> str:
        return self.cfg.status_label(key)

    def set_status(self, eid: str, status: str) -> None:
        if status not in dict(self.cfg.statuses):
            raise WriteError(f"unknown status {status!r}")
        s = self.sheet(eid)
        if s is None:
            raise WriteError(f"no cutsheet for {eid!r}")
        path = self.root / s.path
        data, body = frontmatter.read(path)
        data["status"] = status
        frontmatter.write(path, data, body)
        self.index.refresh(force=True)

    def next_id(self, species: str) -> str:
        """Next unused <species>-<NNN> ID, like grazr's series numbering."""
        prefix = species.lower() + "-"
        n = 0
        for row in self.sheet_rows():
            i = row["id"].lower()
            if i.startswith(prefix) and i[len(prefix):].isdigit():
                n = max(n, int(i[len(prefix):]))
        return f"{prefix}{n + 1:0{self.cfg.id_digits}d}"

    def bulk_delete(self, eids: list[str]) -> int:
        done = 0
        for eid in eids:
            s = self.sheet(eid)
            if s is not None:
                trash(self.root, s.path)
                done += 1
        if done:
            self.index.refresh(force=True)
        return done

    def rename(self, eid: str, new_id: str) -> str:
        new_id = safe_name(new_id)
        s = self.sheet(eid)
        if s is None:
            raise WriteError(f"no cutsheet for {eid!r}")
        if new_id == eid:
            return eid
        if self.sheet(new_id) is not None:
            raise WriteError(f"{new_id!r} is already a cutsheet")
        src = self.root / s.path
        dst = self.root / self.cfg.sheets_dir / (new_id + ".md")
        data, body = frontmatter.read(src)
        data["id"] = new_id
        frontmatter.write(dst, data, body)
        src.unlink()
        self.index.refresh(force=True)
        return new_id

    def delete(self, eid: str) -> str:
        s = self.sheet(eid)
        if s is None:
            raise WriteError(f"no cutsheet for {eid!r}")
        rel = trash(self.root, s.path)
        self.index.refresh(force=True)
        return rel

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

    def bulk_pdf(self, eids: list[str]) -> bytes:
        pairs = []
        for eid in eids:
            s = self.sheet(eid)
            if s is not None:
                pairs.append((s, self.definition(s.species)))
        if not pairs:
            raise WriteError("no cutsheets selected")
        return pdf_mod.build_many(pairs, self.cfg)

    def selected(self, eids: list[str]):
        out = []
        for eid in eids:
            s = self.sheet(eid)
            if s is not None:
                out.append(s)
        return out

    def summary(self) -> dict:
        q = lambda sql: self.db.execute(sql).fetchone()[0]  # noqa: E731
        return {"sheets": q("SELECT count(*) FROM sheets"),
                "cuts": q("SELECT count(*) FROM cuts"),
                "warnings": q("SELECT count(*) FROM warnings")}

    def summary_text(self) -> str:
        s = self.summary()
        return f"{s['sheets']} cutsheets, {s['cuts']} cuts, {s['warnings']} warnings"
