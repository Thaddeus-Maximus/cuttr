from cuttr.pdf import cell_text


def test_cell_text_keeps_newlines_and_escapes_html():
    assert cell_text("one\ntwo") == "one<br/>two"
    assert cell_text("a | b") == "a \\| b"
    assert cell_text("a <b> & c") == "a &lt;b&gt; &amp; c"
    assert cell_text("x\r\ny") == "x<br/>y"
