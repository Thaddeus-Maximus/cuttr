"""Cart and order files. Orders are records of takes; inventory is never reduced."""
from __future__ import annotations

from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq

from . import frontmatter
from .model import Order, OrderLine, number
from .paths import atomic_write

_yaml = YAML()
_yaml.preserve_quotes = True


def cart_path(root: Path, cfg) -> Path:
    return root / cfg.cart_file


def read_cart(root: Path, cfg) -> CommentedMap:
    p = cart_path(root, cfg)
    if not p.exists():
        data = CommentedMap()
        data["lines"] = CommentedSeq()
        return data
    data = _yaml.load(p.read_text(encoding="utf-8-sig"))
    if not isinstance(data, CommentedMap):
        data = CommentedMap()
    if not isinstance(data.get("lines"), CommentedSeq):
        data["lines"] = CommentedSeq()
    return data


def write_cart(root: Path, cfg, data: CommentedMap) -> None:
    from io import StringIO
    buf = StringIO()
    _yaml.dump(data, buf)
    atomic_write(cart_path(root, cfg), buf.getvalue())


def cart(root: Path, cfg) -> dict[str, int]:
    out = {}
    for row in read_cart(root, cfg)["lines"]:
        n = int(number(row.get("count")) or 0)
        if n >= 0 and row.get("id"):
            out[str(row.get("id"))] = n
    return out


def set_cart(root: Path, cfg, counts: dict[str, int]) -> None:
    data = read_cart(root, cfg)
    data["lines"] = CommentedSeq([
        CommentedMap([("id", eid), ("count", int(n))])
        for eid, n in counts.items() if int(n) >= 0])
    write_cart(root, cfg, data)


def order_dir(root: Path, cfg) -> Path:
    return root / cfg.orders_dir


def _flag(v) -> bool:
    if isinstance(v, bool):
        return v
    return str(v or "").strip().lower() in ("true", "yes", "1", "on")


def orders(root: Path, cfg) -> list[Order]:
    d = order_dir(root, cfg)
    if not d.is_dir():
        return []
    out = []
    for p in sorted(d.glob("*.md")):
        fields, body = frontmatter.read(p)
        lines = [OrderLine(
            id=str(r.get("id", "")), name=str(r.get("name", "")),
            size=number(r.get("size")), count=int(number(r.get("count")) or 0),
            unit=str(r.get("unit") or "lb"), source=str(r.get("source") or ""),
            cut=int(c) if (c := number(r.get("cut"))) is not None else None,
            unit_price=number(r.get("unit_price")), basis=str(r.get("basis") or ""),
            line_total=number(r.get("line_total")), price_rule=str(r.get("price_rule") or ""))
            for r in (fields.get("lines") or [])]
        out.append(Order(
            id=str(fields.get("id") or p.stem), description=str(fields.get("description") or ""),
            recipient=str(fields.get("recipient") or ""), date=str(fields.get("date") or ""),
            lines=lines, notes=body.strip(), cancelled=_flag(fields.get("cancelled")),
            discount=str(fields.get("discount") or ""),
            total_override=number(fields.get("total_override"))))
    return out


def set_cancelled(root: Path, cfg, oid: str, cancelled: bool = True) -> None:
    """Mark an order cancelled (or restore it) without deleting its file."""
    path = order_dir(root, cfg) / f"{oid}.md"
    if not path.is_file():
        raise KeyError(oid)
    data, body = frontmatter.read(path)
    if cancelled:
        data["cancelled"] = True
    else:
        data.pop("cancelled", None)
    frontmatter.write(path, data, body)


def set_price(root: Path, cfg, oid: str, discount, total_override) -> None:
    path = order_dir(root, cfg) / f"{oid}.md"
    if not path.is_file():
        raise KeyError(oid)
    data, body = frontmatter.read(path)
    d = str(discount or "").strip()
    if d:
        data["discount"] = d
    else:
        data.pop("discount", None)
    if total_override is None:
        data.pop("total_override", None)
    else:
        data["total_override"] = total_override
    frontmatter.write(path, data, body)


def next_id(root: Path, cfg) -> str:
    """Sequential order-NNNNN, one past the highest existing order."""
    d = order_dir(root, cfg)
    n = 0
    if d.is_dir():
        for p in d.glob("order-*.md"):
            stem = p.stem[len("order-"):]
            if stem.isdigit():
                n = max(n, int(stem))
    return f"order-{n + 1:05d}"


def create_order(root: Path, cfg, values: dict, lines: list[OrderLine]) -> str:
    d = order_dir(root, cfg)
    d.mkdir(parents=True, exist_ok=True)
    oid = next_id(root, cfg)
    data = CommentedMap()
    data["id"] = oid
    data["description"] = values.get("description", "")
    data["recipient"] = values.get("recipient", "")
    data["date"] = values.get("date", "")
    data["lines"] = CommentedSeq([
        CommentedMap([("id", l.id), ("name", l.name), ("size", l.size),
                      ("count", l.count), ("unit", l.unit), ("source", l.source),
                      ("cut", l.cut), ("unit_price", l.unit_price), ("basis", l.basis),
                      ("line_total", l.line_total), ("price_rule", l.price_rule)]) for l in lines])
    body = (f"# {oid}\n\n{values.get('description', '')}\n").rstrip() + "\n"
    frontmatter.write(d / (oid + ".md"), data, body)
    set_cart(root, cfg, {})
    return oid
