import pytest

from cuttr import branding
from cuttr.server import App, Form, Redirect


def test_branding_is_optional(root):
    from cuttr.api import Cuttr
    assert not branding.load(root, Cuttr(root).cfg).enabled


def test_branding_on_receipts(root):
    from cuttr.api import Cuttr
    (root / "branding").mkdir()
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="40">' \
          '<path d="M0 0 H120 V40 H0 Z" fill="#000"/></svg>'
    (root / "branding" / "logo.svg").write_text(svg, encoding="utf-8")
    import reportlab
    from pathlib import Path
    ttf = (Path(reportlab.__file__).parent / "fonts" / "hb-test.ttf").read_bytes()
    (root / "branding" / "PartsList.ttf").write_bytes(ttf)
    (root / "branding.yaml").write_text(
        "name: Test Farm\naddress: 1 Test Rd\nphone: '555-0100'\n"
        "payment: cash or check\nlogo: branding/logo.svg\nfont: branding/PartsList.ttf\n"
        "primary: '#35532B'\n",
        encoding="utf-8")

    farm = Cuttr(root)
    app = App(farm)
    assert app.branding.name == "Test Farm"
    assert app.logo_uri().startswith("data:image/svg+xml;base64,")
    assert app.font_uri().startswith("data:font/ttf;base64,")

    eid = farm.add_inventory({"name": "Test Sausage", "size": "1", "count": "3"})
    farm.add_to_cart(eid, 2)
    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/checkout", {}, Form({
            "description": ["Test order"], "recipient": ["Tester"]}))
    oid = r.value.url.rsplit("/", 1)[-1]

    ctype, data = app.dispatch("GET", "/branding/logo", {}, Form({}))
    assert ctype == "image/svg+xml" and b"<svg" in data

    html = app.dispatch("GET", f"/orders/{oid}/receipt", {}, Form({}))
    assert "Test Farm" in html and "1 Test Rd" in html and "cash or check" in html
    assert "data:image/svg+xml;base64," in html
    assert "@font-face" in html and "data:font/ttf;base64," in html

    ctype, data, _ = app.dispatch("GET", f"/orders/{oid}/receipt.pdf", {}, Form({}))
    assert ctype == "application/pdf" and data.startswith(b"%PDF")
    assert b"/Subtype /TrueType" in data
