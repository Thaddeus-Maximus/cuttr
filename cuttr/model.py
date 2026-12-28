"""Sheets and their cuts (the structural fields of a cutsheet)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from .parse import Warning


def number(v) -> float | None:
    """A loose number: 250, 250.5, '250 lb', '250lbs' → 250.0; blank → None."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    m = re.search(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)", str(v).replace(",", ""))
    return float(m.group()) if m else None


def text(v) -> str:
    return "" if v is None else str(v)


def parse_discount(raw) -> Decimal:
    """'10%' → 10 percent; '5.00' or '$5' → $5 off. Blank → 0."""
    s = str(raw or "").strip()
    if not s:
        return Decimal("0")
    pct = s.endswith("%")
    body = s[:-1] if pct else s
    body = body.strip().lstrip("$").replace(",", "").strip()
    try:
        d = Decimal(body)
    except InvalidOperation as exc:
        raise ValueError(f"bad discount {raw!r}: use 10% or 5.00") from exc
    if not d.is_finite() or d < 0:
        raise ValueError(f"bad discount {raw!r}: must be non-negative")
    return d


def parse_money(raw) -> Decimal | None:
    s = str(raw or "").strip()
    if not s:
        return None
    body = s.lstrip("$").replace(",", "").strip()
    try:
        d = Decimal(body)
    except InvalidOperation as exc:
        raise ValueError(f"bad amount {raw!r}") from exc
    if not d.is_finite() or d < 0:
        raise ValueError(f"bad amount {raw!r}: must be non-negative")
    return d


def order_totals(order: "Order") -> tuple[Decimal, Decimal, Decimal]:
    """→ (subtotal, discount amount, final total), rounded to cents."""
    cent = Decimal("0.01")
    subtotal = sum((Decimal(str(l.line_total or 0)) for l in order.lines), Decimal("0"))
    subtotal = subtotal.quantize(cent, rounding=ROUND_HALF_UP)
    raw = str(order.discount or "").strip()
    disc = Decimal("0")
    if raw:
        spec = parse_discount(raw)
        disc = (subtotal * spec / Decimal("100") if raw.endswith("%") else spec)
        disc = disc.quantize(cent, rounding=ROUND_HALF_UP)
    total = (Decimal(str(order.total_override)).quantize(cent, rounding=ROUND_HALF_UP)
             if order.total_override is not None
             else max(Decimal("0.00"), subtotal - disc))
    return subtotal, disc, total


@dataclass
class Cut:
    number: int
    name: str = ""
    subs: str = ""
    weight: float | None = None
    treatment: str = ""
    bone: str = ""
    packaging: str = ""
    packages: int | None = None


@dataclass
class OrderLine:
    id: str                 # inventory item ID this came from
    name: str
    size: float | None
    count: int
    unit: str = "lb"
    source: str = ""
    cut: int | None = None
    unit_price: float | None = None
    basis: str = ""
    line_total: float | None = None
    price_rule: str = ""


@dataclass
class Order:
    id: str
    description: str = ""
    recipient: str = ""
    date: str = ""
    lines: list[OrderLine] = field(default_factory=list)
    notes: str = ""
    cancelled: bool = False
    discount: str = ""              # e.g. "10%" or "5.00" off
    total_override: float | None = None


@dataclass
class InventoryItem:
    id: str
    name: str
    size: float | None = None       # weight of one piece/pack
    count: int = 1
    unit: str = "lb"
    source: str = ""               # cutsheet ID
    cut: int | None = None         # cut number on that sheet
    date: str = ""                 # date from the source sheet
    notes: str = ""

    @property
    def total(self) -> float:
        return (self.size or 0) * self.count


@dataclass
class Sheet:
    id: str
    species: str
    path: str
    fields: dict
    body: str = ""
    live_weight: float | None = None
    hanging_weight: float | None = None
    carcass_weight: float | None = None
    status: str = "drafted"
    cuts: list[Cut] = field(default_factory=list)
    warnings: list[Warning] = field(default_factory=list)

    def basis(self, cfg) -> float | None:
        """The weight cut yields are measured against."""
        if cfg.yield_basis == "carcass":
            return self.carcass_weight or self.hanging_weight
        return self.hanging_weight or self.carcass_weight

    def yield_pct(self, cut: Cut, cfg) -> float | None:
        b = self.basis(cfg)
        return (cut.weight / b * 100) if (b and cut.weight is not None) else None


def build(eid: str, species: str, path: str, fields: dict, body: str,
          default_status: str = "drafted") -> Sheet:
    cuts = []
    for i, raw in enumerate(fields.get("cuts") or [], 1):
        raw = raw or {}
        n = number(raw.get("number"))
        cuts.append(Cut(
            number=int(n) if n else i,
            name=text(raw.get("name")),
            subs=text(raw.get("subs")),
            weight=number(raw.get("weight")),
            treatment=text(raw.get("treatment")),
            bone=text(raw.get("bone")),
            packaging=text(raw.get("packaging")),
            packages=int(p) if (p := number(raw.get("packages"))) is not None else None,
        ))
    return Sheet(
        id=eid,
        species=species or "hog",
        path=path,
        fields=fields,
        body=body,
        live_weight=number(fields.get("live_weight")),
        hanging_weight=number(fields.get("hanging_weight")),
        carcass_weight=number(fields.get("carcass_weight")),
        status=str(fields.get("status") or default_status),
        cuts=cuts,
    )
