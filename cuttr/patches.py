"""Append-only patch records that adjust the baseline inventory."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ruamel.yaml.comments import CommentedMap

from . import frontmatter


@dataclass(frozen=True)
class Patch:
    id: str
    date: str
    item_id: str
    type: str            # add | subtract | overwrite
    qty: int
    note: str
    before: int
    after: int
    name: str = ""
    path: str = ""


def patch_dir(root: Path, cfg) -> Path:
    return root / cfg.patches_dir


def patches(root: Path, cfg) -> list[Patch]:
    d = patch_dir(root, cfg)
    if not d.is_dir():
        return []
    out = []
    for p in sorted(d.glob("*.md")):
        f, _ = frontmatter.read(p)
        out.append(Patch(
            id=str(f.get("id") or p.stem), date=str(f.get("date") or ""),
            item_id=str(f.get("item") or ""), type=str(f.get("type") or ""),
            qty=int(f.get("qty") or 0), note=str(f.get("notes") or ""),
            before=int(f.get("before") or 0), after=int(f.get("after") or 0),
            name=str(f.get("name") or ""), path=p.relative_to(root).as_posix()))
    return out


def apply(items, patch_list: list[Patch]) -> dict[str, int]:
    """Baseline counts from inventory.yaml with every patch applied in order."""
    counts = {i.id: i.count for i in items}
    for p in patch_list:
        before = counts.get(p.item_id, 0)
        if p.type == "add":
            counts[p.item_id] = before + p.qty
        elif p.type == "subtract":
            counts[p.item_id] = max(0, before - p.qty)
        elif p.type == "overwrite":
            counts[p.item_id] = max(0, p.qty)
    return counts


def create(root: Path, cfg, item_id: str, name: str, kind: str, qty: int,
           date: str, note: str, before: int, after: int) -> Patch:
    d = patch_dir(root, cfg)
    d.mkdir(parents=True, exist_ok=True)
    pid = "p-" + uuid.uuid4().hex[:12]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    p = d / f"{stamp}-{pid}.md"
    data = CommentedMap([
        ("id", pid), ("date", date), ("item", item_id), ("name", name),
        ("type", kind), ("qty", qty), ("before", before), ("after", after),
        ("notes", note)])
    frontmatter.write(p, data, f"# {pid}\n\n{kind} {qty} {name}\n")
    return Patch(pid, date, item_id, kind, qty, note, before, after, name,
                 p.relative_to(root).as_posix())
