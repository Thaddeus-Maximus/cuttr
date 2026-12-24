import pytest

from cuttr import branding
from cuttr.server import App, Form, Redirect


def test_branding_is_optional(root):
    from cuttr.api import Cuttr
    assert not branding.load(root, Cuttr(root).cfg).enabled


def test_branding_on_receipts(root):
    from cuttr.api import Cuttr
    (root / "branding").mkdir()
    import base64
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    (root / "branding" / "logo.png").write_bytes(png)
    (root / "branding.yaml").write_text(
        "name: Test Farm\naddress: 1 Test Rd\nphone: '555-0100'\n"
        "payment: cash or check\nlogo: branding/logo.png\nprimary: '#35532B'\n",
        encoding="utf-8")

    farm = Cuttr(root)
    app = App(farm)
    assert app.branding.name == "Test Farm"
    assert app.logo_uri().startswith("data:image/png;base64,")

    eid = farm.add_inventory({"name": "Test Sausage", "size": "1", "count": "3"})
    farm.add_to_cart(eid, 2)
    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/checkout", {}, Form({
            "description": ["Test order"], "recipient": ["Tester"]}))
    oid = r.value.url.rsplit("/", 1)[-1]

    ctype, data = app.dispatch("GET", "/branding/logo", {}, Form({}))
    assert ctype == "image/png" and data.startswith(b"\x89PNG")

    html = app.dispatch("GET", f"/orders/{oid}/receipt", {}, Form({}))
    assert "Test Farm" in html and "1 Test Rd" in html and "cash or check" in html
    assert "data:image/png;base64," in html

    ctype, data, _ = app.dispatch("GET", f"/orders/{oid}/receipt.pdf", {}, Form({}))
    assert ctype == "application/pdf" and data.startswith(b"%PDF")
