"""Inventory items, stored as a human-readable inventory.yaml in the data root."""
from __future__ import annotations

import re
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.comments import CommentedSeq

_yaml = YAML()
_yaml.preserve_quotes = True

FIELDS = ("name", "size", "count", "unit", "source", "cut", "date", "notes")


def path(root: Path, cfg) -> Path:
    return root / cfg.inventory_file


def read(root: Path, cfg) -> CommentedMap:
    p = path(root, cfg)
    if not p.exists():
        data = CommentedMap()
        data["items"] = CommentedSeq()
        return data
    loaded = _yaml.load(p.read_text(encoding="utf-8-sig"))
    if not isinstance(loaded, CommentedMap):
        loaded = CommentedMap()
    if not isinstance(loaded.get("items"), CommentedSeq):
        loaded["items"] = CommentedSeq()
    return loaded


def normalize(data: CommentedMap) -> None:
    """Merge rows with the same name/size/unit by adding their quantities."""
    seen, out = {}, []
    for row in data["items"]:
        key = (str(row.get("name", "")).strip().casefold(),
               number(row.get("size")), str(row.get("unit") or ""))
        if key in seen:
            target = seen[key]
            target["count"] = (int(number(target.get("count")) or 0)
                               + int(number(row.get("count")) or 0))
            for k in ("source", "cut", "date", "notes"):
                if not target.get(k) and row.get(k):
                    target[k] = row[k]
        else:
            seen[key] = row
            out.append(row)
    data["items"] = CommentedSeq(out)


def write(root: Path, cfg, data: CommentedMap) -> None:
    from io import StringIO
    from .paths import atomic_write
    normalize(data)
    buf = StringIO()
    _yaml.dump(data, buf)
    atomic_write(path(root, cfg), buf.getvalue())


def items(root: Path, cfg) -> list[dict]:
    return [dict(r) for r in read(root, cfg)["items"]]


def slug(name: str, size: float | None) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "item"
    suffix = re.sub(r"[^0-9.]+", "-", f"{size:g}" if size is not None else "").strip("-.")
    return f"{base}-{suffix}" if suffix else base


def add(root: Path, cfg, values: dict) -> str:
    data = read(root, cfg)
    wanted = slug(str(values.get("name", "")), number(values.get("size")))
    eid, n = wanted, 2
    while any(r.get("id") == eid for r in data["items"]):
        eid, n = f"{wanted}-{n}", n + 1
    row = CommentedMap([("id", eid)] + [(k, values.get(k, "" if k != "count" else 1))
                                        for k in FIELDS])
    row["size"] = number(values.get("size"))
    row["count"] = int(number(values.get("count")) or 1)
    row["unit"] = row["unit"] or cfg.unit
    cut = number(values.get("cut"))
    row["cut"] = int(cut) if cut is not None else None
    data["items"].append(row)
    write(root, cfg, data)
    return eid


def update(root: Path, cfg, eid: str, values: dict) -> None:
    data = read(root, cfg)
    row = next((r for r in data["items"] if r.get("id") == eid), None)
    if row is None:
        raise ValueError(f"no inventory item {eid!r}")
    for k in FIELDS:
        if k in values:
            if k == "cut":
                v = number(values[k])
                row[k] = int(v) if v is not None else None
            elif k == "size":
                row[k] = number(values[k])
            elif k == "count":
                row[k] = int(number(values[k]) or 1)
            elif k == "unit":
                row[k] = values[k] or cfg.unit
            else:
                row[k] = values[k]
    write(root, cfg, data)


def delete(root: Path, cfg, eid: str) -> None:
    data = read(root, cfg)
    rows = data["items"]
    found = next((r for r in rows if r.get("id") == eid), None)
    if found is None:
        raise ValueError(f"no inventory item {eid!r}")
    rows.remove(found)
    write(root, cfg, data)


def number(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return v
    m = re.search(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)", str(v))
    return float(m.group()) if m else None
