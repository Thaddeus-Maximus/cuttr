"""Operations shared by the CLI and the web server."""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from . import config, frontmatter, inventory as inv_mod, orders as ord_mod, patches as patch_mod
from . import pdf as pdf_mod, pricing as pricing_mod
from . import sheets as sheets_mod
from .index import Index
from .model import InventoryItem, OrderLine, build, number
from .writes import WriteError, safe_name, save_upload, trash


class Cuttr:
    def __init__(self, root: Path):
        self.root = root
        self.cfg = config.load(root)
        self.index = Index(root, self.cfg)
        self.pricing = pricing_mod.Pricing(root, self.cfg)
        self.patches = patch_mod.patches(root, self.cfg)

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

    def baseline_counts(self) -> dict[str, int]:
        """Counts after patches, before orders (the current baseline)."""
        return patch_mod.apply(self.inventory(), self.patches)

    def effective_inventory(self) -> list[InventoryItem]:
        counts = self.baseline_counts()
        return [replace(i, count=counts.get(i.id, i.count)) for i in self.inventory()]

    def apply_patch(self, item_id: str, kind: str, qty: int,
                    date: str, note: str) -> object:
        if kind not in ("add", "subtract", "overwrite"):
            raise WriteError(f"unknown patch type {kind!r}")
        item = next((i for i in self.inventory() if i.id == item_id), None)
        if item is None:
            raise WriteError(f"no inventory item {item_id!r}")
        if qty < 0 or (kind != "overwrite" and qty == 0):
            raise WriteError("quantity must be positive")
        before = self.baseline_counts().get(item_id, 0)
        if kind == "add":
            after = before + qty
        elif kind == "subtract":
            after = max(0, before - qty)
        else:
            after = qty
        p = patch_mod.create(self.root, self.cfg, item_id, item.name, kind, qty,
                             date or datetime.now().date().isoformat(), note, before, after)
        self.patches = patch_mod.patches(self.root, self.cfg)
        return p

    def current_inventory(self) -> list[InventoryItem]:
        """Displayed stock = patched baseline minus ordered quantities."""
        taken = self.taken()
        counts = self.baseline_counts()
        return [replace(i, count=counts.get(i.id, i.count) - taken.get(i.id, 0))
                for i in self.inventory()
                if counts.get(i.id, i.count) - taken.get(i.id, 0) > 0]

    def price_for(self, item):
        return self.pricing.resolve(item)

    def save_pricing(self, text: str) -> None:
        self.pricing.save(text)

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

    def cart(self) -> dict[str, int]:
        return ord_mod.cart(self.root, self.cfg)

    def taken(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for order in ord_mod.orders(self.root, self.cfg):
            if order.cancelled:
                continue
            for line in order.lines:
                out[line.id] = out.get(line.id, 0) + line.count
        return out

    def remaining(self, eid: str) -> int:
        return self.baseline_counts().get(eid, 0) - self.taken().get(eid, 0)

    def add_to_cart(self, eid: str, count: int) -> None:
        if not any(i.id == eid for i in self.inventory()):
            raise WriteError(f"no inventory item {eid!r}")
        remaining = self.remaining(eid)
        if count < 1 or count > remaining:
            raise WriteError(f"only {max(0, remaining)} available to take")
        cart = self.cart()
        want = cart.get(eid, 0) + count
        if want > remaining:
            raise WriteError(f"only {remaining} available to take (cart already has {cart.get(eid, 0)})")
        cart[eid] = want
        ord_mod.set_cart(self.root, self.cfg, cart)

    def set_cart(self, counts: dict[str, int]) -> None:
        ord_mod.set_cart(self.root, self.cfg, counts)

    def set_cart_item(self, eid: str, qty: int, keep_zero: bool = False) -> int:
        available = self.remaining(eid)
        qty = max(0, min(int(qty), max(0, available)))
        cart = self.cart()
        if qty > 0 or keep_zero:
            cart[eid] = qty      # the cart page keeps zero lines; inventory does not
        else:
            cart.pop(eid, None)
        ord_mod.set_cart(self.root, self.cfg, cart)
        return qty

    def remove_from_cart(self, eid: str) -> None:
        cart = self.cart()
        cart.pop(eid, None)
        ord_mod.set_cart(self.root, self.cfg, cart)

    def orders(self):
        return ord_mod.orders(self.root, self.cfg)

    def delete_order(self, oid: str) -> None:
        order = next((o for o in self.orders() if o.id == oid), None)
        if order is None:
            raise WriteError(f"no order {oid!r}")
        trash(self.root, f"{self.cfg.orders_dir}/{oid}.md")

    def bulk_delete_orders(self, ids: list[str]) -> int:
        done = 0
        for oid in ids:
            if any(o.id == oid for o in self.orders()):
                self.delete_order(oid)
                done += 1
        return done

    def set_order_cancelled(self, oid: str, cancelled: bool = True) -> None:
        try:
            ord_mod.set_cancelled(self.root, self.cfg, oid, cancelled)
        except KeyError as exc:
            raise WriteError(f"no order {oid!r}") from exc

    def bulk_cancel_orders(self, ids: list[str], cancelled: bool = True) -> int:
        valid = {o.id for o in self.orders()}
        done = 0
        for oid in ids:
            if oid in valid:
                self.set_order_cancelled(oid, cancelled)
                done += 1
        return done

    def update_order_price(self, oid: str, discount, total_override) -> None:
        from .model import parse_discount, parse_money
        try:
            parse_discount(discount)      # validate before writing
            override = parse_money(total_override)
            ord_mod.set_price(self.root, self.cfg, oid,
                              str(discount or "").strip(),
                              float(override) if override is not None else None)
        except ValueError as exc:
            raise WriteError(str(exc)) from exc
        except KeyError as exc:
            raise WriteError(f"no order {oid!r}") from exc

    def update_order(self, oid: str, values: dict) -> None:
        from . import frontmatter
        path = self.root / self.cfg.orders_dir / f"{oid}.md"
        if not path.is_file():
            raise WriteError(f"no order {oid!r}")
        data, body = frontmatter.read(path)
        for k in ("description", "recipient", "date"):
            if k in values:
                data[k] = values[k]
        existing = data.get("lines") or []
        lines = []
        i = 0
        while f"c{i}_name" in values or f"c{i}_count" in values:
            old = existing[i] if i < len(existing) else {}
            lines.append({
                "id": values.get(f"c{i}_id", ""),
                "name": values.get(f"c{i}_name", ""),
                "size": number(values.get(f"c{i}_size")),
                "count": int(number(values.get(f"c{i}_count")) or 0),
                "unit": values.get(f"c{i}_unit") or self.cfg.unit,
                "source": values.get(f"c{i}_source", ""),
                "cut": int(c) if (c := number(values.get(f"c{i}_cut"))) is not None else None,
                "unit_price": old.get("unit_price"),
                "basis": old.get("basis") or "",
                "line_total": old.get("line_total"),
                "price_rule": old.get("price_rule") or "",
            })
            i += 1
        if lines:
            data["lines"] = lines
        frontmatter.write(path, data, body)

    def inventory_pdf(self) -> bytes:
        return pdf_mod.inventory_pdf(self.current_inventory(), self.cfg, self.pricing)

    def orders_pdf(self, ids: list[str]) -> bytes:
        selected = [o for o in self.orders() if o.id in ids]
        if not selected:
            raise WriteError("no orders selected")
        return pdf_mod.orders_pdf(selected, self.cfg)

    def checkout(self, form) -> str:
        cart = self.cart()
        if not cart:
            raise WriteError("the cart is empty")
        by_id = {i.id: i for i in self.inventory()}
        lines = []
        for eid, count in cart.items():
            item = by_id.get(eid)
            if item is None:
                raise WriteError(f"no inventory item {eid!r} in the cart")
            if count > self.remaining(eid):
                raise WriteError(f"only {self.remaining(eid)} of {item.name} available")
            if count <= 0:
                continue
            price = self.price_for(replace(item, count=int(count)))
            lines.append(OrderLine(id=eid, name=item.name, size=item.size,
                                   count=int(count), unit=item.unit,
                                   source=item.source, cut=item.cut,
                                   unit_price=float(price.unit), basis=price.basis,
                                   line_total=float(price.total), price_rule=price.rule_id))
        if not lines:
            raise WriteError("the cart has no items to check out")
        return ord_mod.create_order(self.root, self.cfg, dict(form), lines)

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

    def attach_pdf(self, eid: str, filename: str, data: bytes) -> str:
        s = self.sheet(eid)
        if s is None:
            raise WriteError(f"no cutsheet for {eid!r}")
        rel = save_upload(self.root, self.cfg, filename, data)
        path = self.root / s.path
        fields, body = frontmatter.read(path)
        fields.setdefault("attachments", [])
        if rel not in fields["attachments"]:
            fields["attachments"].append(rel)
        frontmatter.write(path, fields, body)
        self.index.refresh(force=True)
        return rel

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
