"""`cuttr server`: stdlib HTTP server + Jinja2 templates."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import mimetypes
import re
import secrets
import threading
import traceback
from datetime import datetime
from decimal import Decimal
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from jinja2 import Environment, PackageLoader, select_autoescape

from . import branding as branding_mod, pdf as pdf_mod, render
from .api import Cuttr
from .model import number, order_totals
from .paths import atomic_write, under
from . import pricing as pricing_mod
from .pricing import PricingError
from .writes import WriteError

STATIC = Path(__file__).parent / "static"


class Redirect(Exception):
    def __init__(self, url: str, headers: dict | None = None):
        self.url = url
        self.headers = headers or {}


class NotFound(Exception):
    pass


def sheet_url(eid: str) -> str:
    return "/s/" + quote(eid)


class App:
    def __init__(self, farm: Cuttr):
        self.farm = farm
        self.branding = branding_mod.load(farm.root, farm.cfg)
        self.lock = farm.index.lock
        self.session_token = secrets.token_urlsafe(24)
        self.secret_path = farm.root / ".cuttr-session-secret"
        self._local = threading.local()
        self._secret = self._load_secret()
        self.env = Environment(loader=PackageLoader("cuttr", "templates"),
                               autoescape=select_autoescape(["html"]), trim_blocks=True,
                               lstrip_blocks=True, extensions=["jinja2.ext.do"])
        self.env.globals.update(app=self, branding=self.branding,
                                is_admin=lambda: self.is_admin(), now=datetime.now,
                                inline=render.inline, static=self.static_url)
        self.env.filters.update(q=lambda s: quote(str(s)))

    def _load_secret(self) -> str:
        if self.secret_path.is_file():
            return self.secret_path.read_text(encoding="utf-8").strip()
        secret = secrets.token_hex(32)
        atomic_write(self.secret_path, secret + "\n")
        return secret

    def persistent_token(self) -> str:
        token = secrets.token_urlsafe(24)
        sig = hmac.new(self._secret.encode(), token.encode(), hashlib.sha256).hexdigest()
        return f"p.{token}.{sig}"

    def valid_session(self, value: str) -> bool:
        if hmac.compare_digest(value, self.session_token):
            return True
        if value.startswith("p."):
            parts = value.split(".")
            if len(parts) == 3:
                sig = hmac.new(self._secret.encode(), parts[1].encode(), hashlib.sha256).hexdigest()
                return hmac.compare_digest(parts[2], sig)
        return False

    @staticmethod
    def static_url(rel: str) -> str:
        try:
            v = int((STATIC / rel).stat().st_mtime)
        except OSError:
            v = 0
        return f"/static/{rel}?v={v}"

    def page(self, name: str, **ctx) -> str:
        return self.env.get_template(name).render(**ctx)

    def warning_count(self) -> int:
        return sum(1 for w in self.farm.warnings() if w["severity"] != "info")

    def unit(self) -> str:
        return self.farm.config.unit

    def yield_pct(self, sheet, cut) -> str:
        pct = sheet.yield_pct(cut, self.farm.config)
        return "" if pct is None else f"{pct:.1f}"

    def num(self, v) -> str:
        return "" if v is None else f"{v:g}"

    def cart_count(self) -> int:
        return sum(n for n in self.farm.cart().values() if n > 0)

    def has_weights(self, s) -> bool:
        return any(v is not None for v in (s.live_weight, s.hanging_weight, s.carcass_weight))

    # --- routing -------------------------------------------------------------
    ROUTES = [
        ("GET", r"/attachment", "attachment"),
        ("POST", r"/attach/(?P<eid>[^/]+)", "attach"),
        ("GET", r"/branding/logo", "branding_logo"),
        ("GET", r"/login", "login"),
        ("POST", r"/login", "login_post"),
        ("GET", r"/logout", "logout"),
        ("GET", r"/", "browse"),
        ("GET", r"/browse", "browse"),
        ("GET", r"/cutsheets", "home"),
        ("GET", r"/create", "create"),
        ("POST", r"/create", "create_save"),
        ("GET", r"/cart", "cart"),
        ("POST", r"/cart/add", "cart_add"),
        ("POST", r"/cart/set/(?P<eid>[^/]+)", "cart_set"),
        ("POST", r"/cart/remove/(?P<eid>[^/]+)", "cart_remove"),
        ("POST", r"/cart", "cart_save"),
        ("POST", r"/checkout", "checkout"),
        ("GET", r"/orders/(?P<oid>[^/]+)/receipt\.pdf", "order_receipt_pdf"),
        ("GET", r"/orders/(?P<oid>[^/]+)/receipt", "order_receipt"),
        ("GET", r"/orders/(?P<oid>[^/]+)", "order"),
        ("GET", r"/orders", "orders"),
        ("POST", r"/orders/pdf", "orders_pdf"),
        ("POST", r"/orders/delete", "orders_delete"),
        ("POST", r"/orders/price", "orders_price"),
        ("POST", r"/orders/cancel", "orders_cancel"),
        ("POST", r"/orders/restore", "orders_restore"),
        ("POST", r"/orders/edit", "orders_edit"),
        ("POST", r"/orders/save-all", "orders_save_all"),
        ("GET", r"/inventory/export/(?P<fmt>html|pdf)", "inventory_export"),
        ("GET", r"/inventory", "inventory"),
        ("POST", r"/inventory", "inventory_add"),
        ("POST", r"/patch", "patch"),
        ("GET", r"/patch-file/(?P<pid>[^/]+)", "patch_file"),
        ("POST", r"/inventory/from-cut", "inventory_from_cut"),
        ("POST", r"/inventory/save-all", "inventory_save_all"),
        ("POST", r"/inventory/(?P<eid>[^/]+)/delete", "inventory_delete"),
        ("POST", r"/inventory/(?P<eid>[^/]+)", "inventory_save"),
        ("GET", r"/prices", "prices"),
        ("POST", r"/prices/save", "prices_save"),
        ("POST", r"/prices/save-table", "prices_save_table"),
        ("GET", r"/api/price-test", "prices_test"),
        ("GET", r"/lint", "lint"),
        ("GET", r"/api/next-id", "api_next_id"),
        ("POST", r"/bulk/delete", "bulk_delete"),
        ("POST", r"/bulk/edit", "bulk_edit"),
        ("POST", r"/bulk/edit/save", "bulk_edit_save"),
        ("POST", r"/bulk/print", "bulk_print"),
        ("POST", r"/bulk/pdf", "bulk_pdf"),
        ("GET", r"/s/(?P<eid>[^/]+)\.(?P<fmt>md|pdf)", "download"),
        ("GET", r"/s/(?P<eid>[^/]+)/print", "print"),
        ("GET", r"/s/(?P<eid>[^/]+)", "sheet"),
        ("POST", r"/s/(?P<eid>[^/]+)", "sheet_save"),
        ("POST", r"/delete/(?P<eid>[^/]+)", "delete"),
        ("POST", r"/rename/(?P<eid>[^/]+)", "rename"),
        ("POST", r"/status/(?P<eid>[^/]+)", "status"),
    ]

    ADMIN_ONLY = {
        "home", "create", "create_save", "lint", "api_next_id", "attach", "attachment",
        "prices", "prices_save", "prices_save_table", "prices_test",
        "bulk_delete", "bulk_edit", "bulk_edit_save", "bulk_print", "bulk_pdf",
        "download", "print", "sheet", "sheet_save",
        "delete", "rename", "status", "inventory", "inventory_add",
        "inventory_save", "inventory_delete", "patch", "patch_file",
        "inventory_from_cut", "inventory_save_all", "inventory_export",
        "orders_delete", "orders_cancel", "orders_restore", "orders_price",
        "orders_edit", "orders_save_all",
    }

    def is_admin(self) -> bool:
        return bool(getattr(self._local, "admin", False))

    def dispatch(self, method: str, path: str, query: dict, form: dict):
        for m, pattern, name in self.ROUTES:
            if m != method:
                continue
            mt = re.fullmatch(pattern, path)
            if mt:
                if name in self.ADMIN_ONLY and not self.is_admin():
                    raise Redirect("/login?next=" + quote(path))
                kw = {k: unquote(v) for k, v in mt.groupdict().items()}
                return getattr(self, "r_" + name)(query=query, form=form, **kw)
        raise NotFound()

    # --- pages ---------------------------------------------------------------
    def r_home(self, query, **_):
        return self.page("home.html", sheets=self.farm.sheets(),
                         warnings=self.farm.warnings())

    def r_create(self, query, **_):
        return self.page("create.html", species=self.farm.species(),
                         default=self.farm.config.raw["default_species"],
                         templates=self.farm.sheets(), template=query.get("template", ""),
                         id=query.get("id", ""))

    def r_create_save(self, form, **_):
        eid = self.farm.create(form)
        raise Redirect(sheet_url(eid))

    def r_attachment(self, query, **_):
        name = query.get("name", "")
        p = under(self.farm.root, name)
        allowed = under(self.farm.root, self.farm.config.attachment_dir)
        if allowed not in p.parents or not p.is_file():
            raise NotFound()
        return ("application/pdf", p.read_bytes())

    def r_attach(self, eid, **_):
        files = getattr(self._local, "files", {})
        if "file" not in files:
            raise WriteError("no PDF selected")
        filename, data = files["file"]
        self.farm.attach_pdf(eid, filename, data)
        raise Redirect(sheet_url(eid))

    def r_sheet(self, eid, **_):
        s = self.farm.sheet(eid)
        if s is None:
            raise NotFound()
        definition = self.farm.definition(s.species)
        return self.page("sheet.html", s=s, definition=definition,
                         attachments=s.fields.get("attachments") or [],
                         diagram=render.diagram(definition),
                         warnings=[w for w in self.farm.warnings()
                                   if w["path"] == s.path and w["severity"] != "info"],
                         unit=self.farm.config.unit)

    def r_sheet_save(self, eid, form, **_):
        self.farm.save(eid, form)
        raise Redirect(sheet_url(eid))

    def r_status(self, eid, form, **_):
        self.farm.set_status(eid, form.get("status", ""))
        raise Redirect(sheet_url(eid))

    def r_rename(self, eid, form, **_):
        new_id = self.farm.rename(eid, form.get("new", ""))
        raise Redirect(sheet_url(new_id))

    def r_delete(self, eid, **_):
        self.farm.delete(eid)
        raise Redirect("/")

    def r_print(self, eid, **_):
        s = self.farm.sheet(eid)
        if s is None:
            raise NotFound()
        definition = self.farm.definition(s.species)
        return self.page("print.html", s=s, diagram=render.diagram(definition),
                         logo_uri=self.logo_uri(), unit=self.farm.config.unit)

    def r_download(self, eid, fmt, **_):
        if fmt == "md":
            return ("text/markdown; charset=utf-8", self.farm.markdown(eid).encode("utf-8"),
                    {"Content-Disposition": f'attachment; filename="{eid}.md"'})
        return ("application/pdf", self.farm.pdf(eid),
                {"Content-Disposition": f'attachment; filename="{eid}.pdf"'})

    def _cart_lines(self):
        cart = self.farm.cart()
        by_id = {i.id: i for i in self.farm.inventory()}
        return [(eid, by_id[eid], n, self.farm.remaining(eid))
                for eid, n in cart.items() if eid in by_id]

    def r_cart(self, **_):
        lines = self._cart_lines()
        prices = {eid: self.farm.price_for(item) for eid, item, _, _ in lines}
        total = Decimal(0)
        line_values = {}
        for eid, item, qty, _ in lines:
            p = prices[eid]
            q = (Decimal(str(item.size or 0)) * qty) if p.basis == "lb" else Decimal(qty)
            line_values[eid] = p.money(p.unit * q)
            total += p.unit * q
        return self.page("cart.html", lines=lines, prices=prices,
                         line_values=line_values, cart_total=f"${total:,.2f}",
                         unit=self.farm.config.unit)

    def r_cart_add(self, form, **_):
        eid = form.get("id", "")
        count = int(number(form.get(f"qty_{eid}")) or 1)
        self.farm.add_to_cart(eid, count)
        if form.get("ajax"):
            return ("application/json", json.dumps({
                "id": eid, "item": self.farm.cart().get(eid, 0),
                "total": sum(n for n in self.farm.cart().values() if n > 0)}).encode())
        raise Redirect("/")

    def r_cart_set(self, eid, form, **_):
        qty = self.farm.set_cart_item(eid, int(number(form.get("qty")) or 0),
                                      keep_zero=bool(form.get("keep_zero")))
        return ("application/json", json.dumps({
            "id": eid, "item": qty, "total": sum(n for n in self.farm.cart().values() if n > 0),
            "available": self.farm.remaining(eid)}).encode())

    def r_cart_remove(self, eid, form, **_):
        self.farm.remove_from_cart(eid)
        if form.get("ajax"):
            return ("application/json", json.dumps({
                "total": sum(n for n in self.farm.cart().values() if n > 0)}).encode())
        raise Redirect("/cart")

    def r_cart_save(self, form, **_):
        counts = {}
        for eid in form.getlist("id"):
            n = int(number(form.get(f"qty_{eid}")) or 0)
            if n > 0:
                counts[eid] = n
        self.farm.set_cart(counts)
        raise Redirect("/cart")

    def r_checkout(self, form, **_):
        values = dict(form)
        if not values.get("date"):
            values["date"] = datetime.now().date().isoformat()
        oid = self.farm.checkout(values)
        raise Redirect(f"/orders/{oid}")

    def r_orders(self, **_):
        orders = self.farm.orders()
        totals = {o.id: f"${order_totals(o)[2]:,.2f}" for o in orders}
        return self.page("orders.html", orders=orders, totals=totals)

    def r_order(self, oid, **_):
        order = next((o for o in self.farm.orders() if o.id == oid), None)
        if order is None:
            raise NotFound()
        sub, disc, total = order_totals(order)
        return self.page("order.html", order=order,
                         subtotal=f"${sub:,.2f}", discount=f"${disc:,.2f}",
                         total=f"${total:,.2f}", has_discount=disc > 0)

    def r_login(self, query, **_):
        return self.page("login.html", next=query.get("next", ""), error="")

    def r_login_post(self, form, **_):
        cfg = self.farm.config
        ok = (hmac.compare_digest(form.get("username", ""), cfg.admin_user)
              and hmac.compare_digest(form.get("password", ""), cfg.admin_password))
        target = form.get("next", "")
        if not target.startswith("/"):
            target = "/"
        if ok:
            self._local.admin = True
            if form.get("stay"):
                value, extra = self.persistent_token(), "; Max-Age=2592000"
            else:
                value, extra = self.session_token, ""
            raise Redirect(target, headers={
                "Set-Cookie": f"cuttr_session={value}; Path=/; HttpOnly; SameSite=Lax{extra}"})
        return self.page("login.html", next=target, error="Wrong username or password")

    def r_logout(self, **_):
        self._local.admin = False
        self._secret = secrets.token_hex(32)
        atomic_write(self.secret_path, self._secret + "\n")
        raise Redirect("/login", headers={
            "Set-Cookie": "cuttr_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"})

    def r_orders_pdf(self, form, **_):
        data = self.farm.orders_pdf(form.getlist("order"))
        return ("application/pdf", data,
                {"Content-Disposition": 'attachment; filename="orders.pdf"'})

    def r_orders_delete(self, form, **_):
        self.farm.bulk_delete_orders(form.getlist("order"))
        raise Redirect("/orders")

    def _order_action_redirect(self, form) -> str:
        target = form.get("next", "")
        return target if target.startswith("/orders/") or target == "/orders" else "/orders"

    def r_orders_cancel(self, form, **_):
        self.farm.bulk_cancel_orders(form.getlist("order"), True)
        raise Redirect(self._order_action_redirect(form))

    def r_orders_restore(self, form, **_):
        self.farm.bulk_cancel_orders(form.getlist("order"), False)
        raise Redirect(self._order_action_redirect(form))

    def r_orders_price(self, form, **_):
        self.farm.update_order_price(form.get("order", ""), form.get("discount", ""),
                                     form.get("total_override", ""))
        raise Redirect(self._order_action_redirect(form))

    def r_orders_edit(self, form, **_):
        orders = [o for o in self.farm.orders() if o.id in form.getlist("order")]
        if not orders:
            raise WriteError("no orders selected")
        return self.page("bulk_edit_orders.html", orders=orders)

    def r_orders_save_all(self, form, **_):
        for oid in form.getlist("order"):
            sub = {k: v for k, v in form.items() if k.startswith(f"{oid}_")}
            sub = {k[len(oid) + 1:]: v for k, v in sub.items()}
            self.farm.update_order(oid, sub)
        raise Redirect("/orders")

    def _inventory_groups(self, items, taken=None):
        taken = taken or {}
        groups, n = [], 0
        for it in items:
            if not groups or groups[-1]["key"] != it.name.casefold():
                groups.append({"key": it.name.casefold(), "name": it.name, "rows": []})
            groups[-1]["rows"].append((n, it))
            n += 1
        for g in groups:
            g["search"] = " ".join([g["name"]] + [f"{i.source} {i.notes} {i.cut or ''}" for _, i in g["rows"]]).casefold()
            g["total"] = sum((i.size or 0) * (i.count - taken.get(i.id, 0))
                             for _, i in g["rows"])
        return groups

    def r_prices(self, query, **_):
        return self.page("prices.html", text=self.farm.pricing.text,
                         rules=self.farm.pricing.rules, error="",
                         sample=query.get("q", ""))

    def r_prices_save(self, form, **_):
        text = form.get("text", "")
        try:
            self.farm.save_pricing(text)
        except PricingError as exc:
            return self.page("prices.html", text=text, rules=self.farm.pricing.rules,
                             error=str(exc), sample="")
        raise Redirect("/prices")

    def r_prices_save_table(self, form, **_):
        rows, i = [], 0
        while f"r{i}_match" in form:
            rows.append({
                "id": form.get(f"r{i}_id", ""), "match": form.get(f"r{i}_match", ""),
                "price": form.get(f"r{i}_price", ""), "basis": form.get(f"r{i}_basis", "lb")})
            i += 1
        move = form.get("move", "")
        if move and not rows:
            rows = [{"id": r.id, "match": r.match, "price": str(r.price), "basis": r.basis}
                    for r in self.farm.pricing.rules]
        if move:
            direction, raw_idx = move.split(":", 1)
            idx = int(raw_idx)
            j = idx + (-1 if direction == "up" else 1)
            if 0 <= j < len(rows):
                rows[idx], rows[j] = rows[j], rows[idx]
        try:
            self.farm.save_pricing(pricing_mod.to_yaml(rows))
        except (PricingError, ValueError) as exc:
            return self.page("prices.html", text=self.farm.pricing.text,
                             rules=self.farm.pricing.rules, error=str(exc), sample="")
        raise Redirect("/prices")

    def r_prices_test(self, query, **_):
        name = query.get("q", "")
        item = type("Item", (), {"name": name, "size": 1.0, "count": 1})()
        price = self.farm.price_for(item)
        return ("application/json", json.dumps({
            "rule": price.rule_id, "label": price.label,
            "total": price.total_label}).encode())

    def _find_order(self, oid):
        order = next((o for o in self.farm.orders() if o.id == oid), None)
        if order is None:
            raise NotFound()
        return order

    def logo_uri(self) -> str:
        if not self.branding.logo:
            return ""
        p = under(self.farm.root, self.branding.logo)
        if not p.is_file():
            return ""
        ctype = mimetypes.guess_type(p.name)[0] or "image/jpeg"
        return "data:" + ctype + ";base64," + base64.b64encode(p.read_bytes()).decode()

    def font_uri(self) -> str:
        if not self.branding.font:
            return ""
        p = under(self.farm.root, self.branding.font)
        if not p.is_file():
            return ""
        ctype = {".ttf": "font/ttf", ".otf": "font/otf",
                 ".woff": "font/woff", ".woff2": "font/woff2"}.get(p.suffix.lower(),
                                                                   "font/ttf")
        return "data:" + ctype + ";base64," + base64.b64encode(p.read_bytes()).decode()

    def r_order_receipt(self, oid, **_):
        order = self._find_order(oid)
        sub, disc, total = order_totals(order)
        return self.page("receipt.html", order=order,
                         subtotal=f"${sub:,.2f}", discount=f"${disc:,.2f}",
                         total=f"${total:,.2f}", has_discount=disc > 0,
                         logo_uri=self.logo_uri(), font_uri=self.font_uri())

    def r_order_receipt_pdf(self, oid, **_):
        order = self._find_order(oid)
        logo_path = ""
        if self.branding.logo:
            p = under(self.farm.root, self.branding.logo)
            if p.is_file():
                logo_path = str(p)
        font_path = ""
        if self.branding.font:
            p = under(self.farm.root, self.branding.font)
            if p.is_file():
                font_path = str(p)
        return ("application/pdf",
                pdf_mod.order_receipt_pdf(order, self.farm.config, self.branding,
                                          logo_path, font_path),
                {"Content-Disposition": f'attachment; filename="{order.id}-receipt.pdf"'})

    def r_branding_logo(self, **_):
        if not self.branding.logo:
            raise NotFound()
        p = under(self.farm.root, self.branding.logo)
        if not p.is_file():
            raise NotFound()
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        return (ctype, p.read_bytes())

    def r_inventory_export(self, fmt, **_):
        items = sorted(self.farm.current_inventory(),
                       key=lambda i: (i.name.casefold(), i.size or 0))
        name = "inventory." + fmt
        if fmt == "pdf":
            return ("application/pdf", self.farm.inventory_pdf(),
                    {"Content-Disposition": f'attachment; filename="{name}"'})
        html = self.page("inventory_export.html", groups=self._inventory_groups(items),
                         items=items, prices={i.id: self.farm.price_for(i) for i in items},
                         logo_uri=self.logo_uri(), unit=self.farm.config.unit)
        return ("text/html; charset=utf-8", html.encode("utf-8"),
                {"Content-Disposition": f'attachment; filename="{name}"'})

    def r_browse(self, query, **_):
        items = sorted(self.farm.current_inventory(),
                       key=lambda i: (i.name.casefold(), i.size or 0))
        groups = self._inventory_groups(items)
        return self.page("browse.html", items=items, groups=groups,
                         prices={i.id: self.farm.price_for(i) for i in items},
                         cart=self.farm.cart(), unit=self.farm.config.unit)

    def r_inventory(self, query, **_):
        raw = sorted(self.farm.inventory(), key=lambda i: (i.name.casefold(), i.size or 0))
        baseline = self.farm.baseline_counts()
        taken = self.farm.taken()
        rows = [(i, baseline.get(i.id, i.count),
                 max(0, baseline.get(i.id, i.count) - taken.get(i.id, 0))) for i in raw]
        return self.page("inventory.html", rows=rows, patches=self.farm.patches,
                         unit=self.farm.config.unit)

    def r_patch_file(self, pid, **_):
        p = next((p for p in self.farm.patches if p.id == pid), None)
        if p is None:
            raise NotFound()
        return ("text/plain; charset=utf-8", (self.farm.root / p.path).read_text(encoding="utf-8").encode())

    def r_patch(self, form, **_):
        action = form.get("action", "")
        kind, eid = action.split("|", 1)
        qty = int(number(form.get(f"qty_{eid}")) or 0)
        self.farm.apply_patch(eid, kind, qty, form.get("date", ""), form.get("note", ""))
        raise Redirect("/inventory")

    def _new_inventory_rows(self, form) -> list[dict]:
        fields = ("name", "size", "count", "source", "cut", "date", "notes", "unit")
        out = []
        for i, name in enumerate(form.getlist("name")):
            if not name.strip():
                continue
            out.append({k: (form.getlist(k) or [""])[i] if i < len(form.getlist(k)) else ""
                        for k in fields})
        return out

    def _add_inventory_rows(self, form) -> None:
        self.farm.apply_inventory(additions=self._new_inventory_rows(form))

    def r_inventory_add(self, form, **_):
        self._add_inventory_rows(form)
        raise Redirect("/inventory")

    def r_inventory_from_cut(self, form, **_):
        s = self.farm.sheet(form.get("sheet", ""))
        if s is None:
            raise WriteError("no such cutsheet")
        raw = form.get("add_cut") or form.get("cut", "")
        cut = next((c for c in s.cuts if c.number == int(raw)), None) if raw else None
        if cut is None:
            raise WriteError("no such cut")
        self.farm.add_inventory({
            "name": cut.name, "size": self.num(cut.weight),
            "count": self.num(cut.packages) or "1", "unit": self.farm.config.unit,
            "source": s.id, "cut": str(cut.number), "date": "", "notes": "",
        })
        raise Redirect("/inventory")

    def r_inventory_save_all(self, form, **_):
        updates = []
        for i, eid in enumerate(form.getlist("item")):
            prefix = f"i{i}_"
            sub = {k[len(prefix):]: v for k, v in form.items() if k.startswith(prefix)}
            updates.append((eid, sub))
        self.farm.apply_inventory(updates=updates, additions=self._new_inventory_rows(form))
        raise Redirect("/inventory")

    def r_inventory_save(self, eid, form, **_):
        self.farm.update_inventory(eid, form)
        raise Redirect("/inventory")

    def r_inventory_delete(self, eid, **_):
        self.farm.delete_inventory(eid)
        raise Redirect("/inventory")

    def r_api_next_id(self, query, **_):
        species = query.get("species") or self.farm.config.raw["default_species"]
        return ("application/json", json.dumps({"id": self.farm.next_id(species)}).encode())

    def r_bulk_delete(self, form, **_):
        ids = form.getlist("sheet")
        if not ids:
            raise WriteError("no cutsheets selected")
        n = self.farm.bulk_delete(ids)
        raise Redirect("/")

    def r_bulk_edit(self, form, **_):
        sheets = self.farm.selected(form.getlist("sheet"))
        if not sheets:
            raise WriteError("no cutsheets selected")
        columns = [{"s": s, "cuts": {c.number: c for c in s.cuts},
                    "has_weights": self.has_weights(s)} for s in sheets]
        return self.page("bulk_edit.html", sheets=sheets, columns=columns,
                         rows=sheets[0].cuts, unit=self.farm.config.unit)

    def r_bulk_edit_save(self, form, **_):
        ids = form.getlist("sheet")
        for i, eid in enumerate(ids):
            prefix = f"e{i}_"
            sub = {k[len(prefix):]: v for k, v in form.items() if k.startswith(prefix)}
            self.farm.save(eid, sub)
        raise Redirect("/")

    def r_bulk_print(self, form, **_):
        ids = form.getlist("sheet")
        sheets = self.farm.selected(ids)
        if not sheets:
            raise WriteError("no cutsheets selected")
        diagrams = {s.id: render.diagram(self.farm.definition(s.species)) for s in sheets}
        return self.page("bulk_print.html", sheets=sheets, diagrams=diagrams,
                         unit=self.farm.config.unit)

    def r_bulk_pdf(self, form, **_):
        data = self.farm.bulk_pdf(form.getlist("sheet"))
        return ("application/pdf", data,
                {"Content-Disposition": 'attachment; filename="cutsheets.pdf"'})

    def r_lint(self, query, **_):
        groups: dict[str, list] = {}
        for w in self.farm.warnings():
            groups.setdefault(w["path"], []).append(w)
        return self.page("lint.html", groups=groups)


def parse_multipart(body: bytes, content_type: str):
    """Small multipart parser: → (fields, {name: (filename, bytes)})."""
    m = re.search(r'boundary="?([^";]+)"?', content_type)
    if not m:
        raise WriteError("bad upload")
    boundary = b"--" + m.group(1).encode()
    fields: dict[str, list[str]] = {}
    files: dict[str, tuple[str, bytes]] = {}
    for part in body.split(boundary)[1:]:
        if part.startswith(b"--"):
            break
        head, _, data = part.lstrip(b"\r\n").partition(b"\r\n\r\n")
        data = data[:-2] if data.endswith(b"\r\n") else data
        disp = re.search(rb'name="([^"]*)"(?:; filename="([^"]*)")?', head)
        if not disp:
            continue
        name = disp.group(1).decode()
        if disp.group(2) is not None:
            files[name] = (disp.group(2).decode("utf-8", "replace"), data)
        else:
            fields.setdefault(name, []).append(data.decode("utf-8", "replace"))
    return Form(fields), files


class Form(dict):
    """Single values by key; getlist() for completeness, as in grazr."""

    def __init__(self, multi: dict[str, list[str]]):
        super().__init__({k: v[-1] for k, v in multi.items()})
        self.multi = multi

    def getlist(self, key):
        return self.multi.get(key, [])


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "cuttr"

        def log_message(self, fmt, *args):
            pass

        def _send(self, status, body: bytes, ctype="text/html; charset=utf-8", headers=None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

        def _same_origin(self) -> bool:
            origin = self.headers.get("Origin") or self.headers.get("Referer")
            if not origin:
                return True
            return urlparse(origin).netloc in (self.headers.get("Host"),
                                               self.headers.get("X-Forwarded-Host"))

        def _handle(self, method):
            url = urlparse(self.path)
            path = url.path
            query = {k: v[-1] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
            try:
                if method == "GET" and path.startswith("/static/"):
                    p = (STATIC / unquote(path[8:])).resolve()
                    if STATIC.resolve() not in p.parents or not p.is_file():
                        raise NotFound()
                    ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
                    return self._send(200, p.read_bytes(), ctype,
                                      {"Cache-Control": "max-age=86400" if "v=" in url.query else "no-cache"})
                cookie = SimpleCookie()
                cookie.load(self.headers.get("Cookie", ""))
                token = cookie.get("cuttr_session")
                app._local.admin = bool(token and app.valid_session(token.value))
                form = Form({})
                if method == "POST":
                    if not self._same_origin():
                        return self._send(403, b"cross-site request refused", "text/plain")
                    n = int(self.headers.get("Content-Length") or 0)
                    if n > 8 * 1024 * 1024:
                        return self._send(413, b"too large", "text/plain")
                    body = self.rfile.read(n)
                    ctype = self.headers.get("Content-Type", "")
                    files = {}
                    if ctype.startswith("multipart/form-data"):
                        form, files = parse_multipart(body, ctype)
                    else:
                        form = Form(parse_qs(body.decode("utf-8"), keep_blank_values=True))
                    app._local.files = files
                with app.lock:
                    out = app.dispatch(method, path, query, form)
                if isinstance(out, tuple):
                    return self._send(200, out[1], out[0], out[2] if len(out) > 2 else None)
                return self._send(200, out.encode("utf-8"))
            except Redirect as r:
                headers = dict(r.headers)
                headers["Location"] = r.url
                self._send(303, b"", headers=headers)
            except NotFound:
                self._send(404, app.page("error.html", title="Not found",
                                         message=f"Nothing at {path}").encode("utf-8"))
            except (WriteError, KeyError, ValueError) as e:
                msg = str(e) if isinstance(e, WriteError) else f"{type(e).__name__}: {e}"
                self._send(400, app.page("error.html", title="Couldn't save", message=msg).encode("utf-8"))
            except Exception:
                tb = traceback.format_exc()
                print(tb)
                self._send(500, app.page("error.html", title="Error", message=tb).encode("utf-8"))

        do_HEAD = do_GET

    return Handler


def run(root: Path, host: str = "127.0.0.1", port: int = 8715):
    print(f"indexing {root} …", flush=True)
    farm = Cuttr(root)
    print(farm.summary_text(), flush=True)
    app = App(farm)
    httpd = ThreadingHTTPServer((host, port), make_handler(app))
    print(f"cuttr serving {root} at http://{host}:{port}  (Ctrl+C to stop)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
