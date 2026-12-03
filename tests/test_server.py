import threading
import urllib.parse
import urllib.request

import pytest

from cuttr.server import App, Form, Redirect, make_handler
from http.server import ThreadingHTTPServer


@pytest.fixture
def app(farm):
    return App(farm)


def test_home_and_create_pages(app):
    assert "Cutsheets" in app.dispatch("GET", "/", {}, Form({}))
    page = app.dispatch("GET", "/create", {}, Form({}))
    assert "New cutsheet" in page and "copy_carcass" in page


def test_create_and_sheet_page(app):
    with pytest.raises(Redirect) as r:
        app.dispatch("POST", "/create", {}, Form({"id": ["hog-001"], "species": ["hog"]}))
    assert r.value.url == "/s/hog-001"
    page = app.dispatch("GET", "/s/hog-001", {}, Form({}))
    assert 'class="cut-diagram"' in page
    assert 'data-cut="1"' in page
    assert 'name="c_1_weight"' in page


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
    assert "hog-002.pdf" in headers["Content-Disposition"]

    assert "cut-diagram" in app.dispatch("GET", "/s/hog-002/print", {}, Form({}))
    assert "missing-cut-weight" in app.dispatch("GET", "/lint", {}, Form({}))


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
        with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=5) as res:
            assert res.status == 200
        assert app.farm.sheet("hog-004").cuts[0].weight == 25
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)
