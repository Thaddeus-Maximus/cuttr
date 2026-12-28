import json
import re
import threading
import urllib.parse
import urllib.request

import pytest

from cuttr.server import App, Form, NotFound, Redirect, make_handler
from cuttr.writes import WriteError
from http.server import ThreadingHTTPServer


@pytest.fixture
def app(farm):
    a = App(farm)
    a._local.admin = True
    return a


def test_home_and_create_pages(app):
    home = app.dispatch("GET", "/cutsheets", {}, Form({}))
    assert "Cutsheets" in home and "New cutsheet" in home
    topbar = app.dispatch("GET", "/", {}, Form({}))
    desktop = topbar.split('class="desktop-nav"')[1].split("</nav>")[0]
    assert 'href="/create"' not in desktop
    assert "No inventory on hand" in topbar
    page = app.dispatch("GET", "/create", {}, Form({}))
    assert "New cutsheet" in page and "copy_carcass" in page


def test_create_and_sheet_page(app):
    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/create", {}, Form({"id": ["hog-001"], "species": ["hog"]}))
    assert r.value.url == "/s/hog-001"
    page = app.dispatch("GET", "/s/hog-001", {}, Form({}))
    assert 'class="cut-diagram"' in page
    assert 'data-cut="1"' in page
    assert 'name="c_1_treatment"' in page
    assert 'name="c_1_weight"' not in page        # no weights yet: numeric columns hidden
    assert 'name="c_1_name"' not in page          # cut names are read-only
    assert 'aria-label="bone"' not in page        # no Bone column


def test_inline_save_and_outputs(app):
    with pytest.raises(Redirect):
        app.dispatch("POST", "/create", {}, Form({"id": ["hog-002"], "species": ["hog"]}))
    form = Form({"hanging_weight": ["170"], "c_1_weight": ["30"], "c_1_packages": ["2"]})
    with pytest.raises(Redirect):
        app.dispatch("POST", "/s/hog-002", {}, form)
    assert app.farm.sheet("hog-002").cuts[0].weight == 30

    md_ctype, md, headers = app.dispatch("GET", "/s/hog-002.md", {}, Form({}))
    assert md_ctype.startswith("text/markdown") and b"hog-002" in md
    assert 'attachment; filename="hog-002.md"' in headers["Content-Disposition"]

    pdf_ctype, data, headers = app.dispatch("GET", "/s/hog-002.pdf", {}, Form({}))
    assert pdf_ctype == "application/pdf" and data.startswith(b"%PDF")
    assert b"/MediaBox [ 0 0 612 792 ]" in data   # portrait letter
    assert "hog-002.pdf" in headers["Content-Disposition"]

    assert "cut-diagram" in app.dispatch("GET", "/s/hog-002/print", {}, Form({}))
    assert "No warnings" in app.dispatch("GET", "/lint", {}, Form({}))


def test_bulk_actions_and_next_id(app, root):
    for eid in ("hog-001", "hog-003", "lamb-001"):
        with pytest.raises(Redirect):
            app.dispatch("POST", "/create", {}, Form({"id": [eid], "species": [
                "hog" if eid.startswith("hog") else "lamb"]}))
    assert json.loads(app.dispatch("GET", "/api/next-id", {"species": "hog"}, Form({}))[1])["id"] == "hog-004"
    assert json.loads(app.dispatch("GET", "/api/next-id", {"species": "lamb"}, Form({}))[1])["id"] == "lamb-002"

    page = app.dispatch("GET", "/cutsheets", {}, Form({}))
    assert 'name="sheet"' in page and "Delete selected" in page

    selection = Form({"sheet": ["hog-001", "hog-003"]})
    printed = app.dispatch("POST", "/bulk/print", {}, selection)
    assert "hog-001" in printed and "hog-003" in printed
    ctype, data, headers = app.dispatch("POST", "/bulk/pdf", {}, selection)
    assert ctype == "application/pdf" and data.startswith(b"%PDF")

    with pytest.raises(Redirect):
        app.dispatch("POST", "/bulk/delete", {}, selection)
    assert app.farm.sheet("hog-001") is None and app.farm.sheet("hog-003") is None
    assert app.farm.sheet("lamb-001") is not None


def test_inventory_browse_mode_and_cart_checkout(app, root):
    default = app.dispatch("GET", "/", {}, Form({}))
    assert 'id="cart-banner"' in default
    assert ">Taken<" not in default and ">Remaining<" not in default
    ledger = app.dispatch("GET", "/inventory", {}, Form({}))
    assert 'id="patchform"' in ledger and "Store new items" in ledger

    eid = app.farm.add_inventory({"name": "Pork Sausage", "size": "1", "count": "5"})
    browse = app.dispatch("GET", "/", {}, Form({}))
    assert "cart-cell" in browse and "cart-minus" in browse and "cart-plus" in browse
    assert "5\u00d7</span> 1lb" in browse
    assert "$6.50/lb" in browse and "($6.50/ea)" in browse
    assert "item-detail" in browse and ">CART<" not in browse and ">SIZE<" not in browse
    assert ">Taken<" not in browse and ">Remaining<" not in browse
    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/cart/add", {}, Form({"id": [eid], f"qty_{eid}": ["2"]}))
    assert r.value.url == "/"
    assert app.farm.cart() == {eid: 2}

    ctype, raw = app.dispatch("POST", "/cart/add", {}, Form({
        "id": [eid], f"qty_{eid}": ["1"], "ajax": ["1"]}))
    assert ctype == "application/json"
    assert json.loads(raw)["item"] == 3

    ctype, raw = app.dispatch("POST", f"/cart/set/{eid}", {}, Form({"qty": ["99"]}))
    assert json.loads(raw)["item"] == 5          # capped at what's available
    ctype, raw = app.dispatch("POST", f"/cart/set/{eid}", {}, Form({"qty": ["-2"]}))
    assert json.loads(raw)["item"] == 0          # never negative
    assert app.farm.cart() == {}                  # inventory page removes zero lines
    app.dispatch("POST", f"/cart/set/{eid}", {}, Form({"qty": ["0"], "keep_zero": ["1"]}))
    assert app.farm.cart() == {eid: 0}            # cart page keeps zero lines
    assert app.cart_count() == 0
    with pytest.raises(WriteError):
        app.dispatch("POST", "/checkout", {}, Form({"description": ["x"], "recipient": ["y"]}))
    with pytest.raises(Redirect):
        app.dispatch("POST", "/cart/add", {}, Form({"id": [eid], f"qty_{eid}": ["2"]}))

    ctype, raw = app.dispatch("POST", f"/cart/remove/{eid}", {}, Form({"ajax": ["1"]}))
    assert ctype == "application/json" and json.loads(raw)["total"] == 0
    assert app.farm.cart() == {}
    with pytest.raises(Redirect):
        app.dispatch("POST", "/cart/add", {}, Form({"id": [eid], f"qty_{eid}": ["2"]}))
    assert app.farm.cart() == {eid: 2}
    assert app.farm.inventory()[0].count == 5          # inventory is a permanent record
    assert app.farm.remaining(eid) == 5                # the cart doesn't reduce stock

    cart = app.dispatch("GET", "/cart", {}, Form({}))
    assert "Pork Sausage" in cart and "cart-cell" in cart and "cart-remove" in cart
    assert "$6.50/lb" in cart
    assert 'type="date" name="date"' in cart
    assert 'value="2"' in cart

    with pytest.raises(WriteError):
        app.dispatch("POST", "/cart/add", {}, Form({"id": [eid], f"qty_{eid}": ["9"]}))

    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/checkout", {}, Form({
            "description": ["Butcher order"], "recipient": ["Neighbour"], "date": [""]}))
    oid = r.value.url.rsplit("/", 1)[-1]
    assert oid == "order-00001"
    assert (root / "orders" / f"{oid}.md").is_file()
    assert app.farm.cart() == {}
    assert app.farm.remaining(eid) == 3
    after = app.dispatch("GET", "/", {}, Form({}))
    assert "3\u00d7</span> 1lb" in after and "(5 − 2)" not in after
    assert "3 lb ·" in after

    assert oid in app.dispatch("GET", "/orders", {}, Form({}))
    detail = app.dispatch("GET", f"/orders/{oid}", {}, Form({}))
    assert "Butcher order" in detail and "Neighbour" in detail and "Pork Sausage" in detail
    assert "$6.5/lb" in detail
    line = app.farm.orders()[0].lines[0]
    assert line.unit_price == 6.5 and line.price_rule == "pork-sausage"
    assert line.line_total == 13.0     # 2 packs at $6.50/lb, not the full 5-pack line
    from datetime import date
    assert app.farm.orders()[0].date == date.today().isoformat()


def test_inventory_crud_and_from_cut(app, root):
    page = app.dispatch("GET", "/inventory", {}, Form({}))
    assert "0 baseline items" in page
    assert '<template id="addrow-template">' in page and 'id="addrows"' in page

    with pytest.raises(Redirect):
        app.dispatch("POST", "/inventory", {}, Form({
            "name": ["Lamb rack", "Lamb chops"], "size": ["2.5", "1.0"],
            "count": ["1", "8"], "source": ["", ""], "cut": ["", ""],
            "date": ["", ""], "notes": ["", ""]}))
    assert [i.name for i in app.farm.inventory()] == ["Lamb rack", "Lamb chops"]
    assert [i.total for i in app.farm.inventory()] == [2.5, 8]

    app.farm.add_inventory({"name": "Ground Pork", "size": "1", "count": "4"})
    app.farm.add_inventory({"name": "Ground Pork", "size": "1", "count": "7"})
    merged = [i for i in app.farm.inventory() if i.name == "Ground Pork"]
    assert len(merged) == 1 and merged[0].count == 11

    ctype, html, headers = app.dispatch("GET", "/inventory/export/html", {}, Form({}))
    text = html.decode("utf-8")
    assert ctype.startswith("text/html") and "Ground Pork" in text
    assert 'id="invsearch"' in text and "data-search=" in text and "autofocus" in text
    assert 'filename="inventory.html"' in headers["Content-Disposition"]
    ctype, data, headers = app.dispatch("GET", "/inventory/export/pdf", {}, Form({}))
    assert ctype == "application/pdf" and data.startswith(b"%PDF")
    assert 'filename="inventory.pdf"' in headers["Content-Disposition"]

    app.farm.add_inventory({"name": "Small roast", "size": ".76", "count": "2"})
    small = next(i for i in app.farm.inventory() if i.name == "Small roast")
    assert small.size == 0.76 and small.total == 1.52

    page = app.dispatch("GET", "/", {}, Form({}))
    assert 'id="invsearch"' in page and "autofocus" in page and "data-search=" in page

    eid = app.farm.add_inventory({"name": "Pork shoulder roast", "size": "4.2",
                                  "count": "1", "source": "hog-001", "cut": "1", "notes": "roast"})
    item = next(i for i in app.farm.inventory() if i.id == eid)
    assert item.total == 4.2 and item.source == "hog-001"
    assert re.fullmatch(r"[0-9a-f]{12}", item.id)
    assert "Pork shoulder roast" in (root / "inventory.yaml").read_text(encoding="utf-8")

    with pytest.raises(Redirect):
        app.dispatch("POST", "/inventory/save-all", {}, Form({
            "item": [eid], "i0_name": ["Pork shoulder roast"], "i0_size": ["2.0"],
            "i0_count": ["3"], "i0_source": ["hog-001"], "i0_cut": ["1"],
            "i0_date": [""], "i0_notes": ["roast"],
            "name": ["New roast"], "size": ["5"], "count": ["2"],
            "source": [""], "cut": [""], "date": [""], "notes": [""]}))
    assert next(i for i in app.farm.inventory() if i.id == eid).total == 6
    assert any(i.name == "New roast" and i.total == 10 for i in app.farm.inventory())

    with pytest.raises(Redirect):
        app.dispatch("POST", "/create", {}, Form({"id": ["hog-cut"], "species": ["hog"]}))
    app.farm.save("hog-cut", {"hanging_weight": "120", "c_1_weight": "12", "c_1_packages": "2"})
    with pytest.raises(Redirect):
        app.dispatch("POST", "/inventory/from-cut", {},
                     Form({"sheet": ["hog-cut"], "add_cut": ["1"]}))
    added = next(i for i in app.farm.inventory() if i.source == "hog-cut")
    assert added.name == "Hams" and added.size == 12 and added.count == 2 and added.cut == 1

    with pytest.raises(Redirect):
        app.dispatch("POST", f"/inventory/{eid}/delete", {}, Form({}))
    assert app.farm.sheet("hog-cut") is not None
    assert eid not in [i.id for i in app.farm.inventory()]


def test_auth_gates_admin_pages(app):
    app._local.admin = False
    with pytest.raises(Redirect) as r:
        app.dispatch("GET", "/cutsheets", {}, Form({}))
    assert r.value.url.startswith("/login")
    public = app.dispatch("GET", "/", {}, Form({}))
    assert "No inventory on hand" in public
    desktop = public.split('class="desktop-nav"')[1].split("</nav>")[0]
    assert "Cutsheets" not in desktop and "Lint" not in desktop
    assert "Orders" in desktop and "Log in" in desktop
    assert "Just browsing" in app.dispatch("GET", "/login", {}, Form({}))

    with pytest.raises(Redirect):
        app.dispatch("GET", "/inventory", {}, Form({}))
    with pytest.raises(Redirect):
        app.dispatch("POST", "/patch", {}, Form({"action": ["add|x"]}))
    with pytest.raises(Redirect):
        app.dispatch("POST", "/create", {}, Form({"id": ["x"], "species": ["hog"]}))
    with pytest.raises(Redirect):
        app.dispatch("POST", "/orders/delete", {}, Form({"order": ["x"]}))
    with pytest.raises(Redirect):
        app.dispatch("GET", "/inventory/export/html", {}, Form({}))
    assert "Cart" in app.dispatch("GET", "/cart", {}, Form({}))

    bad = app.dispatch("POST", "/login", {}, Form({
        "username": ["admin"], "password": ["wrong"]}))
    assert "Wrong username or password" in bad

    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/login", {}, Form({
            "username": ["admin"], "password": ["admin"], "next": ["/"]}))
    assert r.value.url == "/" and "Set-Cookie" in r.value.headers
    assert app.is_admin()

    with pytest.raises(Redirect):
        app.dispatch("GET", "/logout", {}, Form({}))
    assert not app.is_admin()


def test_sequential_order_ids(app, root):
    eid = app.farm.add_inventory({"name": "Pork Sausage", "size": "1", "count": "10"})
    ids = []
    for _ in range(3):
        app.farm.add_to_cart(eid, 1)
        with pytest.raises(Redirect) as r:
            app.dispatch("POST", "/checkout", {}, Form({
                "description": ["Order"], "recipient": ["Neighbour"], "date": [""]}))
        ids.append(r.value.url.rsplit("/", 1)[-1])
    assert ids == ["order-00001", "order-00002", "order-00003"]
    assert sorted(p.stem for p in (root / "orders").glob("*.md")) == ids

    # legacy UUID-named orders are ignored by the counter
    (root / "orders" / "order-41ec95c76331.md").write_text("---\nid: order-41ec95c76331\n---\n", encoding="utf-8")
    from cuttr.orders import next_id
    assert next_id(root, app.farm.cfg) == "order-00004"


def test_cancel_and_restore_orders(app, root):
    eid = app.farm.add_inventory({"name": "Pork Sausage", "size": "1", "count": "5"})
    ids = []
    for _ in range(2):
        app.farm.add_to_cart(eid, 2)
        with pytest.raises(Redirect) as r:
            app.dispatch("POST", "/checkout", {}, Form({
                "description": ["Order"], "recipient": ["Neighbour"], "date": [""]}))
        ids.append(r.value.url.rsplit("/", 1)[-1])
    assert app.farm.remaining(eid) == 1

    # individual cancel
    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/orders/cancel", {}, Form({
            "order": [ids[0]], "next": [f"/orders/{ids[0]}"]}))
    assert r.value.url == f"/orders/{ids[0]}"
    assert app.farm.remaining(eid) == 3
    assert (root / "orders" / f"{ids[0]}.md").is_file()
    assert "cancelled: true" in (root / "orders" / f"{ids[0]}.md").read_text(encoding="utf-8")

    detail = app.dispatch("GET", f"/orders/{ids[0]}", {}, Form({}))
    assert "Cancelled" in detail and "Restore order" in detail
    receipt = app.dispatch("GET", f"/orders/{ids[0]}/receipt", {}, Form({}))
    assert "CANCELLED" in receipt
    ctype, data, _ = app.dispatch("GET", f"/orders/{ids[0]}/receipt.pdf", {}, Form({}))
    assert ctype == "application/pdf" and data.startswith(b"%PDF")

    # bulk cancel, then restore
    with pytest.raises(Redirect):
        app.dispatch("POST", "/orders/cancel", {}, Form({"order": ids}))
    assert app.farm.remaining(eid) == 5
    listing = app.dispatch("GET", "/orders", {}, Form({}))
    assert listing.count("Cancelled") == 2 and "Cancel selected" in listing
    assert "Restore selected" in listing

    with pytest.raises(Redirect):
        app.dispatch("POST", "/orders/restore", {}, Form({"order": ids}))
    assert app.farm.remaining(eid) == 1
    assert "cancelled" not in (root / "orders" / f"{ids[0]}.md").read_text(encoding="utf-8")
    assert "CANCELLED" not in app.dispatch("GET", f"/orders/{ids[0]}/receipt", {}, Form({}))

    # cancelling is admin-only
    app._local.admin = False
    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/orders/cancel", {}, Form({"order": [ids[0]]}))
    assert r.value.url.startswith("/login")
    assert app.farm.orders()[0].cancelled is False


def test_order_discount_and_price_override(app, root):
    eid = app.farm.add_inventory({"name": "Pork Sausage", "size": "1", "count": "5"})
    app.farm.add_to_cart(eid, 2)
    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/checkout", {}, Form({
            "description": [""], "recipient": ["Neighbour"], "date": [""]}))
    oid = r.value.url.rsplit("/", 1)[-1]

    def save(discount="", override=""):
        with pytest.raises(Redirect):
            app.dispatch("POST", "/orders/price", {}, Form({
                "order": [oid], "next": [f"/orders/{oid}"],
                "discount": [discount], "total_override": [override]}))

    save("10%")
    detail = app.dispatch("GET", f"/orders/{oid}", {}, Form({}))
    assert "Discount (10%)" in detail and "$11.70" in detail
    assert "10% off" in app.dispatch("GET", "/orders", {}, Form({}))
    assert "$11.70" in app.dispatch("GET", f"/orders/{oid}/receipt", {}, Form({}))
    ctype, data, _ = app.dispatch("GET", f"/orders/{oid}/receipt.pdf", {}, Form({}))
    assert ctype == "application/pdf" and b"%PDF" in data

    save("$2.50")
    assert "$10.50" in app.dispatch("GET", f"/orders/{oid}", {}, Form({}))

    save("", "40")
    detail = app.dispatch("GET", f"/orders/{oid}", {}, Form({}))
    assert "Price override" in detail and "$40.00" in detail
    assert "$40.00" in app.dispatch("GET", f"/orders/{oid}/receipt", {}, Form({}))

    with pytest.raises(WriteError):
        save("bogus")
    app._local.admin = False
    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/orders/price", {}, Form({
            "order": [oid], "discount": ["10%"]}))
    assert r.value.url.startswith("/login")
    app._local.admin = True

    save()
    assert "<dt>Discount" not in app.dispatch("GET", f"/orders/{oid}", {}, Form({}))


def test_order_bulk_actions(app, root):
    eid = app.farm.add_inventory({"name": "Pork Sausage", "size": "1", "count": "5"})
    app.farm.add_to_cart(eid, 2)
    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/checkout", {}, Form({
            "description": ["Butcher order"], "recipient": ["Neighbour"], "date": [""]}))
    oid = r.value.url.rsplit("/", 1)[-1]
    selection = Form({"order": [oid]})

    page = app.dispatch("GET", "/orders", {}, Form({}))
    assert 'name="order"' in page and "PDF selected" in page and "Delete selected" in page

    ctype, data, headers = app.dispatch("POST", "/orders/pdf", {}, selection)
    assert ctype == "application/pdf" and data.startswith(b"%PDF")

    receipt = app.dispatch("GET", f"/orders/{oid}/receipt", {}, Form({}))
    assert "Receipt" in receipt and "Butcher order" in receipt and "$13.00" in receipt
    ctype, data, headers = app.dispatch("GET", f"/orders/{oid}/receipt.pdf", {}, Form({}))
    assert ctype == "application/pdf" and data.startswith(b"%PDF")
    assert f'filename="{oid}-receipt.pdf"' in headers["Content-Disposition"]

    edit = app.dispatch("POST", "/orders/edit", {}, selection)
    assert f'name="{oid}_description"' in edit and f'name="{oid}_c0_name"' in edit

    with pytest.raises(Redirect):
        app.dispatch("POST", "/orders/save-all", {}, Form({
            "order": [oid], f"{oid}_description": ["Edited order"],
            f"{oid}_recipient": ["Someone"], f"{oid}_date": ["DEC"],
            f"{oid}_c0_id": [eid], f"{oid}_c0_name": ["Ground Pork"],
            f"{oid}_c0_size": ["1"], f"{oid}_c0_count": ["2"],
            f"{oid}_c0_source": [""], f"{oid}_c0_cut": [""]}))
    assert any(o.description == "Edited order" for o in app.farm.orders())

    with pytest.raises(Redirect):
        app.dispatch("POST", "/orders/delete", {}, selection)
    assert not (root / "orders" / f"{oid}.md").exists()
    assert list((root / ".trash").glob(f"*{oid}*.md"))


def test_hidden_number_columns_and_bulk_edit(app, root):
    with pytest.raises(Redirect):
        app.dispatch("POST", "/create", {}, Form({"id": ["hog-a"], "species": ["hog"]}))
    with pytest.raises(Redirect):
        app.dispatch("POST", "/create", {}, Form({"id": ["hog-b"], "species": ["hog"]}))
    page = app.dispatch("GET", "/s/hog-a", {}, Form({}))
    assert 'name="c_1_weight"' not in page and 'name="c_1_packages"' not in page

    selection = Form({"sheet": ["hog-a", "hog-b"]})
    editor = app.dispatch("POST", "/bulk/edit", {}, selection)
    assert "hog-a" in editor and "hog-b" in editor
    assert 'name="e0_c_1_treatment"' in editor and 'name="e1_c_1_treatment"' in editor

    save = Form({
        "sheet": ["hog-a", "hog-b"],
        "e0_live_weight": ["200"], "e0_c_1_treatment": ["Roast slowly"],
        "e1_live_weight": ["210"], "e1_c_1_treatment": ["Grind"],
    })
    with pytest.raises(Redirect):
        app.dispatch("POST", "/bulk/edit/save", {}, save)
    assert app.farm.sheet("hog-a").cuts[0].treatment == "Roast slowly"
    assert app.farm.sheet("hog-b").cuts[0].treatment == "Grind"
    assert app.farm.sheet("hog-a").live_weight == 200


def test_status_stages(app, root):
    with pytest.raises(Redirect):
        app.dispatch("POST", "/create", {}, Form({"id": ["hog-status"], "species": ["hog"]}))
    assert app.farm.sheet("hog-status").status == "drafted"
    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/status/hog-status", {}, Form({"status": ["received"]}))
    assert r.value.url == "/s/hog-status"
    assert app.farm.sheet("hog-status").status == "received"
    assert app.warning_count() == 0      # missing weights are info-only
    with pytest.raises(WriteError):
        app.dispatch("POST", "/status/hog-status", {}, Form({"status": ["nope"]}))


def test_patches_record_adjustments(app, root):
    eid = app.farm.add_inventory({"name": "Pork Chops", "size": "1.2", "count": "10"})
    with pytest.raises(Redirect):
        app.dispatch("POST", "/patch", {}, Form({
            "action": [f"subtract|{eid}"], f"qty_{eid}": ["3"],
            "date": ["2026-12-24"], "note": ["spoilage"]}))
    assert len(list((root / "patches").glob("*.md"))) == 1
    assert app.farm.baseline_counts()[eid] == 7
    assert app.farm.current_inventory()[0].count == 7

    with pytest.raises(Redirect):
        app.dispatch("POST", "/patch", {}, Form({
            "action": [f"add|{eid}"], f"qty_{eid}": ["5"], "date": [""], "note": ["more"]}))
    assert app.farm.baseline_counts()[eid] == 12

    with pytest.raises(Redirect):
        app.dispatch("POST", "/patch", {}, Form({
            "action": [f"overwrite|{eid}"], f"qty_{eid}": ["4"], "date": [""], "note": ["counted"]}))
    assert app.farm.baseline_counts()[eid] == 4
    assert len(app.farm.patches) == 3

    ledger = app.dispatch("GET", "/inventory", {}, Form({}))
    assert "spoilage" in ledger and "3 patches" in ledger
    ctype, raw = app.dispatch("GET", f"/patch-file/{app.farm.patches[0].id}", {}, Form({}))
    assert ctype.startswith("text/plain") and "spoilage" in raw.decode("utf-8")

    with pytest.raises(WriteError):
        app.dispatch("POST", "/patch", {}, Form({
            "action": [f"subtract|{eid}"], f"qty_{eid}": ["0"], "date": [""], "note": [""]}))


def test_zero_remaining_hidden_in_browse_visible_in_edit(app, root):
    eid = app.farm.add_inventory({"name": "Last Jowl End", "size": "0.26", "count": "1"})
    app.farm.add_to_cart(eid, 1)
    with pytest.raises(Redirect):
        app.dispatch("POST", "/checkout", {}, Form({"description": ["Lunch"], "recipient": ["Thad"]}))

    browse = app.dispatch("GET", "/", {}, Form({}))
    ledger = app.dispatch("GET", "/inventory", {}, Form({}))
    assert "Last Jowl End" not in browse
    assert "Last Jowl End" in ledger
    assert "Last Jowl End" not in app.dispatch("GET", "/inventory/export/html", {}, Form({}))[1].decode("utf-8")


def test_stay_signed_in(app):
    app._local.admin = False
    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/login", {}, Form({
            "username": ["admin"], "password": ["admin"], "stay": ["1"]}))
    cookie = r.value.headers["Set-Cookie"]
    assert "Max-Age=2592000" in cookie
    token = cookie.split("cuttr_session=")[1].split(";")[0]

    restarted = App(app.farm)      # new server instance, same data root
    assert restarted.valid_session(token)
    restarted._local.admin = True
    assert "Inventory" in restarted.dispatch("GET", "/", {}, Form({}))

    with pytest.raises(Redirect):
        app.dispatch("GET", "/logout", {}, Form({}))
    after_logout = App(app.farm)
    assert not after_logout.valid_session(token)
    after_logout._local.admin = False
    with pytest.raises(Redirect):
        after_logout.dispatch("GET", "/inventory", {}, Form({}))


def test_pricing_ui(app, root):
    page = app.dispatch("GET", "/prices", {}, Form({}))
    assert "pricing.yaml" in page and "pork-sausage" in page and "name=\"text\"" in page
    assert 'name="r0_match"' in page and 'name="r0_price"' in page
    assert "How the" in page and "Match" in page and 'name="move"' in page

    ctype, raw = app.dispatch("GET", "/api/price-test", {"q": "Pork Chorizo Sausage"}, Form({}))
    assert ctype == "application/json"
    assert json.loads(raw)["rule"] == "pork-sausage"

    good = "rules:\n  - id: x\n    match: '*'\n    price: 1\n"
    with pytest.raises(Redirect):
        app.dispatch("POST", "/prices/save", {}, Form({"text": [good]}))
    assert "price: 1" in (root / "pricing.yaml").read_text(encoding="utf-8")

    with pytest.raises(Redirect):
        app.dispatch("POST", "/prices/save-table", {}, Form({
            "r0_id": ["sausage"], "r0_match": ["pork & sausage"],
            "r0_price": ["3.25"], "r0_basis": ["lb"],
            "r1_id": ["default"], "r1_match": ["*"], "r1_price": ["0"],
            "r1_basis": ["lb"]}))
    text = (root / "pricing.yaml").read_text(encoding="utf-8")
    assert "sausage" in text and "3.25" in text

    with pytest.raises(Redirect):
        app.dispatch("POST", "/prices/save-table", {}, Form({"move": ["down:0"]}))
    lines = (root / "pricing.yaml").read_text(encoding="utf-8").splitlines()
    assert lines.index("- id: default") < lines.index("- id: sausage")

    bad = "rules:\n  - id: x\n    match: 'regex:['\n    price: 1\n"
    result = app.dispatch("POST", "/prices/save", {}, Form({"text": [bad]}))
    assert "bad regex" in result

    app._local.admin = False
    with pytest.raises(Redirect):
        app.dispatch("GET", "/prices", {}, Form({}))


def test_pdf_attachment(app, root):
    with pytest.raises(Redirect):
        app.dispatch("POST", "/create", {}, Form({"id": ["hog-scan"], "species": ["hog"]}))
    app._local.files = {"file": ("butcher scan.pdf", b"%PDF-1.4 test")}
    with pytest.raises(Redirect):
        app.dispatch("POST", "/attach/hog-scan", {}, Form({}))
    sheet = app.farm.sheet("hog-scan")
    assert len(sheet.fields["attachments"]) == 1
    rel = sheet.fields["attachments"][0]
    assert (root / rel).is_file()
    ctype, data = app.dispatch("GET", "/attachment", {"name": rel}, Form({}))
    assert ctype == "application/pdf" and data.startswith(b"%PDF")
    with pytest.raises(ValueError):
        app.dispatch("GET", "/attachment", {"name": "../cuttr.yaml"}, Form({}))
    with pytest.raises(NotFound):
        app.dispatch("GET", "/attachment", {"name": "cuttr.yaml"}, Form({}))


def test_rename_sheet(app, root):
    with pytest.raises(Redirect):
        app.dispatch("POST", "/create", {}, Form({"id": ["hog-old"], "species": ["hog"]}))
    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/rename/hog-old", {}, Form({"new": ["hog-new"]}))
    assert r.value.url == "/s/hog-new"
    assert app.farm.sheet("hog-old") is None
    assert app.farm.sheet("hog-new") is not None
    assert (root / "sheets" / "hog-new.md").is_file()
    assert not (root / "sheets" / "hog-old.md").exists()

    with pytest.raises(Redirect):
        app.dispatch("POST", "/create", {}, Form({"id": ["hog-other"], "species": ["hog"]}))
    with pytest.raises(WriteError):
        app.dispatch("POST", "/rename/hog-new", {}, Form({"new": ["hog-other"]}))


def test_delete_moves_sheet_to_trash(app, root):
    with pytest.raises(Redirect):
        app.dispatch("POST", "/create", {}, Form({"id": ["hog-del"], "species": ["hog"]}))
    assert (root / "sheets" / "hog-del.md").is_file()
    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/delete/hog-del", {}, Form({}))
    assert r.value.url == "/"
    assert app.farm.sheet("hog-del") is None
    assert not (root / "sheets" / "hog-del.md").exists()
    assert list((root / ".trash").glob("*hog-del.md"))


def test_not_found(app):
    from cuttr.server import NotFound
    with pytest.raises(NotFound):
        app.dispatch("GET", "/s/nope", {}, Form({}))


def test_http_post_does_not_deadlock(app):
    """The handler holds the index lock across a save that re-enters refresh()."""
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        app.farm.create({"id": "hog-004", "species": "hog"})
        data = urllib.parse.urlencode({"hanging_weight": "170", "c_1_weight": "25"}).encode()
        url = f"http://127.0.0.1:{httpd.server_port}/s/hog-004"
        request = urllib.request.Request(
            url, data=data, headers={"Cookie": f"cuttr_session={app.session_token}"})
        with urllib.request.urlopen(request, timeout=5) as res:
            assert res.status == 200
        assert app.farm.sheet("hog-004").cuts[0].weight == 25
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)
