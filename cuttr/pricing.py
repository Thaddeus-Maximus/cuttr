"""Case-insensitive pricing rules, stored as editable YAML in the data root."""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from importlib import resources
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq

from .paths import atomic_write

CENT = Decimal("0.01")


class PricingError(ValueError):
    """A bad rule or bad YAML in pricing.yaml."""


@dataclass(frozen=True)
class Rule:
    id: str
    match: str
    price: Decimal
    basis: str
    priority: int = 100

    def matches(self, name: str) -> bool:
        text = self.match.strip()
        low = name.casefold()
        if text == "*":
            return True
        if text.startswith("regex:"):
            return bool(re.search(text[6:], low, re.IGNORECASE))
        for clause in text.split("|"):
            words = [w.strip() for w in clause.split("&") if w.strip()]
            if words and all(re.search(r"\b" + re.escape(w) + r"\b", low) for w in words):
                return True
        return False


@dataclass(frozen=True)
class Price:
    unit: Decimal
    basis: str
    rule_id: str
    total: Decimal
    each: Decimal = Decimal(0)   # price for one item/pack, not the whole line

    def money(self, value: Decimal) -> str:
        return f"${value.quantize(CENT, rounding=ROUND_HALF_UP):,.2f}"

    @property
    def label(self) -> str:
        return f"{self.money(self.unit)}/{self.basis}"
    
    @property
    def total_label(self) -> str:
        return self.money(self.total)

    @property
    def each_label(self) -> str:
        return self.money(self.each)


def to_yaml(rows: list[dict]) -> str:
    """Serialize table-editor rows back into pricing.yaml."""
    import io
    data = CommentedMap()
    data["rules"] = CommentedSeq([
        CommentedMap([("id", r.get("id", "")), ("match", r.get("match", "")),
                      ("price", r.get("price", "")), ("basis", r.get("basis", "lb")),
                      ("priority", int(r.get("priority") or 100))])
        for r in rows])
    buf = io.StringIO()
    YAML().dump(data, buf)
    return buf.getvalue()


class Pricing:
    def __init__(self, root: Path, cfg):
        self.path = root / cfg.pricing_file
        self.unit = cfg.unit
        self.rules = self._parse(self.text)

    @property
    def text(self) -> str:
        if self.path.exists():
            return self.path.read_text(encoding="utf-8-sig")
        return resources.files("cuttr").joinpath("pricing-defaults.yaml").read_text(encoding="utf-8")

    @staticmethod
    def _parse(text: str) -> list[Rule]:
        try:
            data = YAML(typ="safe").load(text)
        except Exception as exc:
            raise PricingError(f"bad YAML: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
            raise PricingError("pricing.yaml needs a rules: list")
        rules, ids = [], set()
        for i, raw in enumerate(data["rules"], 1):
            if not isinstance(raw, dict):
                raise PricingError(f"rule {i} must be a mapping")
            rid = str(raw.get("id") or f"rule-{i}")
            if rid in ids:
                raise PricingError(f"duplicate rule id {rid!r}")
            ids.add(rid)
            try:
                price = Decimal(str(raw.get("price", 0)))
            except InvalidOperation as exc:
                raise PricingError(f"rule {rid}: bad price") from exc
            if price < 0:
                raise PricingError(f"rule {rid}: price cannot be negative")
            basis = str(raw.get("basis") or "lb")
            if basis not in ("lb", "pack", "each"):
                raise PricingError(f"rule {rid}: unknown basis {basis!r}")
            match = str(raw.get("match") or "")
            rule = Rule(rid, match, price, basis, int(raw.get("priority", 100)))
            if match.startswith("regex:"):
                try:
                    re.compile(match[6:], re.IGNORECASE)
                except re.error as exc:
                    raise PricingError(f"rule {rid}: bad regex: {exc}") from exc
            rules.append((i, rule))
        return [rule for _, rule in sorted(rules, key=lambda pair: (pair[1].priority, pair[0]))]

    def save(self, text: str) -> None:
        self.rules = self._parse(text)   # validate before writing
        atomic_write(self.path, text)

    def resolve(self, item) -> Price:
        for rule in self.rules:
            if rule.matches(item.name):
                each_qty = Decimal(str(item.size or 0)) if rule.basis == "lb" else Decimal(1)
                line_qty = each_qty * item.count
                each = (rule.price * each_qty).quantize(CENT, rounding=ROUND_HALF_UP)
                total = (rule.price * line_qty).quantize(CENT, rounding=ROUND_HALF_UP)
                return Price(rule.price, rule.basis, rule.id, total, each)
        return Price(Decimal(0), "lb", "", Decimal(0))
