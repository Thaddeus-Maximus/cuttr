from decimal import Decimal

import pytest

from cuttr import config
from cuttr.model import InventoryItem
from cuttr.pricing import Pricing, PricingError


def item(name, size=1.0, count=20):
    return InventoryItem(id="x", name=name, size=size, count=count)


def test_default_rules(root):
    pricing = Pricing(root, config.load(root))

    a = pricing.resolve(item("Pork Italian Sausage"))
    b = pricing.resolve(item("PORK CHORIZO SAUSAGE"))
    assert a.rule_id == b.rule_id == "pork-sausage"
    assert a.unit == Decimal("6.50")
    assert a.total == Decimal("130.00")
    assert a.each == Decimal("6.50")

    shoulder = pricing.resolve(item("pork shoulder roast", size=2.0, count=1))
    assert shoulder.rule_id == "pork-shoulder"
    assert shoulder.total == Decimal("10.50")
    assert shoulder.each == Decimal("10.50")

    roast = pricing.resolve(item("lamb leg roast", size=2.8, count=2))
    assert roast.each == Decimal("25.20") and roast.total == Decimal("50.40")

    assert pricing.resolve(item("mystery meat")).rule_id == "default"


def test_save_validates_before_writing(root):
    pricing = Pricing(root, config.load(root))
    bad = "rules:\n  - id: x\n    match: 'regex:['\n    price: 1\n"
    with pytest.raises(PricingError):
        pricing.save(bad)
    assert not (root / "pricing.yaml").exists()

    good = """rules:
  - id: custom
    match: "pork & chorizo"
    price: 7.25
    basis: pack
  - id: default
    match: "*"
    price: 0
"""
    pricing.save(good)
    assert (root / "pricing.yaml").exists()
    result = pricing.resolve(item("Pork Chorizo", count=3))
    assert result.rule_id == "custom" and result.total == Decimal("21.75")
