"""Sheet files: one Markdown file per animal, frontmatter is the truth.

The table in the body is a rendering of the frontmatter, between markers. It is
regenerated on save so the file reads well in Obsidian; hand-editing the table
there does not change the data (edit the Properties instead, or use the web UI).
"""
from __future__ import annotations

import re
from pathlib import Path

from ruamel.yaml.comments import CommentedMap

from . import frontmatter
from .model import Sheet, number


BEGIN = "<!-- cuttr:table -->"
END = "<!-- /cuttr:table -->"

COPY_FIELDS = {
    "carcass": ("live_weight", "hanging_weight", "carcass_weight"),
    "weights": ("weight",),
    "subs": ("subs",),
    "treatment": ("treatment",),
    "bone": ("bone",),
    "packaging": ("packaging",),
    "packages": ("packages",),
}


def _cell(v) -> str:
    s = "" if v is None else str(v)
    return s.replace("|", "\\|").replace("\n", " ")


def fmt_num(v) -> str:
    return "" if v is None else f"{v:g}"


def num_or_text(raw: str):
    """Plain numbers in frontmatter; keep anything else (e.g. '250 lb') as typed."""
    s = str(raw).strip()
    if re.fullmatch(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)", s):
        v = float(s)
        return int(v) if v.is_integer() else v
    return s


def notes_of(body: str) -> str:
    """The body minus the generated table."""
    if BEGIN in body and END in body:
        before, _, tail = body.partition(BEGIN)
        _, _, after = tail.partition(END)
        return (before + "\n" + after).strip("\n")
    return body.strip("\n")


def table_markdown(s: Sheet, cfg) -> str:
    u = cfg.unit
    has = any(v is not None for v in (s.live_weight, s.hanging_weight, s.carcass_weight))
    head = "| # | Cut | Treatment / method | Packaging / label |"
    rule = "|---:|---|---|---|"
    if has:
        head += f" Packages | Weight ({u}) | Yield % |"
        rule += "---:|---:|---:|"
    rows = [head, rule]
    for c in s.cuts:
        pct = s.yield_pct(c, cfg)
        rows.append("| " + " | ".join([
            str(c.number), _cell(c.name), _cell(c.treatment), _cell(c.packaging),
        ] + ([str(c.packages) if c.packages is not None else "?",
              fmt_num(c.weight) if c.weight is not None else "?",
              f"{pct:.1f}" if pct is not None else "?"] if has else []) ) + " |")
    return "\n".join(rows)


def body_with_table(body: str, s: Sheet, cfg) -> str:
    notes = notes_of(body)
    label = s.species.capitalize()
    top = f"# {s.id} — {label} cutsheet\n\n{BEGIN}\n{table_markdown(s, cfg)}\n{END}"
    if notes:
        top += "\n\n## Notes\n\n" + notes
    return top + "\n"


def blank_fields(eid: str, species: str, definition: dict) -> CommentedMap:
    data = CommentedMap()
    data["id"] = eid
    data["species"] = species
    data["status"] = ""   # filled by create() with the first configured stage
    data["live_weight"] = ""
    data["hanging_weight"] = ""
    data["carcass_weight"] = ""
    data["cuts"] = []
    for c in definition.get("cuts") or []:
        data["cuts"].append(CommentedMap([
            ("number", c.get("number")),
            ("name", c.get("name", "")),
            ("subs", ""),
            ("weight", ""),
            ("treatment", ""),
            ("bone", ""),
            ("packaging", ""),
            ("packages", ""),
        ]))
    return data


def create(root: Path, cfg, eid: str, species: str, flags: dict,
           template: Sheet | None = None) -> Path:
    definition = cfg.species.get(species) or {}
    data = blank_fields(eid, species, definition)
    data["status"] = cfg.statuses[0][0]
    notes = ""
    if template is not None:
        tdata = template.fields
        for key in COPY_FIELDS["carcass"] if flags.get("carcass") else ():
            data[key] = num_or_text(tdata.get(key, ""))
        tcuts = {c.number: c for c in template.cuts}
        tcuts_by_name = {c.name.casefold(): c for c in template.cuts}
        for cut in data["cuts"]:
            src = tcuts.get(cut["number"]) or tcuts_by_name.get(str(cut["name"]).casefold())
            if src is None:
                continue
            src_fields = {
                "weight": src.weight, "subs": src.subs, "treatment": src.treatment,
                "bone": src.bone, "packaging": src.packaging, "packages": src.packages,
            }
            for key, group in (("weight", "weights"), ("subs", "subs"),
                               ("treatment", "treatment"), ("bone", "bone"),
                               ("packaging", "packaging"), ("packages", "packages")):
                if flags.get(group):
                    v = src_fields[key]
                    cut[key] = "" if v is None else (num_or_text(v) if key in ("weight", "packages") else v)
        if flags.get("notes"):
            notes = notes_of(template.body)

    path = root / cfg.sheets_dir / (eid + ".md")
    if path.exists():
        from .writes import WriteError
        raise WriteError(f"a cutsheet for {eid!r} already exists")
    # Build a temporary Sheet just to render the initial table.
    from .model import build
    preview = build(eid, species, str(path.relative_to(root)), data, notes,
                    cfg.statuses[0][0])
    frontmatter.write(path, data, body_with_table(notes, preview, cfg))
    return path


def save(root: Path, cfg, sheet: Sheet, form) -> None:
    """Update the file's frontmatter from an inline-edit form; keep its comments."""
    path = root / sheet.path
    data, body = frontmatter.read(path)
    for key in ("live_weight", "hanging_weight", "carcass_weight"):
        if key in form:
            data[key] = num_or_text(form[key])
    for i, cut in enumerate(data.get("cuts") or [], 1):
        for key in ("name", "subs", "weight", "treatment", "bone", "packaging", "packages"):
            field = f"c_{i}_{key}"
            if field in form:
                raw = form[field].strip()
                cut[key] = num_or_text(raw) if key in ("weight", "packages") else raw

    from .model import build
    updated = build(sheet.id, sheet.species, sheet.path, data, body,
                    cfg.statuses[0][0])
    frontmatter.write(path, data, body_with_table(body, updated, cfg))
