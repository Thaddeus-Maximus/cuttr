import re

from cuttr import inventory
from cuttr.config import load


def test_apply_batches_and_uses_uuid_ids(root):
    cfg = load(root)
    ids = inventory.apply(root, cfg, additions=[
        {"name": "Roast A", "size": "1", "count": "2"},
        {"name": "Roast B", "size": "2", "count": "1"},
    ])
    assert len(ids) == 2
    assert all(re.fullmatch(r"[0-9a-f]{12}", i) for i in ids)

    rows = inventory.items(root, cfg)
    assert [r["name"] for r in rows] == ["Roast A", "Roast B"]

    inventory.apply(root, cfg, updates=[(ids[0], {"count": "5"})])
    rows = inventory.items(root, cfg)
    assert next(r for r in rows if r["id"] == ids[0])["count"] == 5
