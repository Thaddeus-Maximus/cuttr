"""Inventory items, stored as a human-readable inventory.yaml in the data root."""
from __future__ import annotations

import re
import uuid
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


def number(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return v
    m = re.search(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)", str(v))
    return float(m.group()) if m else None


def _new_id(data: CommentedMap) -> str:
    used = {str(r.get("id")) for r in data["items"]}
    while True:
        eid = uuid.uuid4().hex[:12]
        if eid not in used:
            return eid


def _set(row: CommentedMap, values: dict, cfg) -> None:
    for k in FIELDS:
        if k not in values:
            continue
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


def apply(root: Path, cfg, updates=(), additions=()) -> list[str]:
    """One read and one write for any number of edits and additions."""
    data = read(root, cfg)
    by_id = {str(r.get("id")): r for r in data["items"]}
    for eid, values in updates:
        row = by_id.get(str(eid))
        if row is None:
            raise ValueError(f"no inventory item {eid!r}")
        _set(row, values, cfg)

    new_ids = []
    for values in additions:
        eid = _new_id(data)
        row = CommentedMap([("id", eid)] + [(k, values.get(k, "" if k != "count" else 1))
                                            for k in FIELDS])
        _set(row, dict(values, unit=values.get("unit") or cfg.unit), cfg)
        data["items"].append(row)
        by_id[eid] = row
        new_ids.append(eid)
    write(root, cfg, data)
    return new_ids


def add(root: Path, cfg, values: dict) -> str:
    return apply(root, cfg, additions=[values])[0]


def update(root: Path, cfg, eid: str, values: dict) -> None:
    apply(root, cfg, updates=[(eid, values)])


def delete(root: Path, cfg, eid: str) -> None:
    data = read(root, cfg)
    rows = data["items"]
    found = next((r for r in rows if r.get("id") == eid), None)
    if found is None:
        raise ValueError(f"no inventory item {eid!r}")
    rows.remove(found)
    write(root, cfg, data)
