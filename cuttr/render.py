"""Small rendering helpers: the monochrome cut diagram and note prose."""
from __future__ import annotations

import re
from html import escape
from importlib import resources

from markupsafe import Markup


_INLINE = re.compile(r"(?P<code>`[^`\n]+`)|(?P<bold>\*\*[^*\n]+\*\*)|(?P<url>\bhttps?://[^\s<>]+)")


def inline(text: str) -> Markup:
    out, pos = [], 0
    for m in _INLINE.finditer(text or ""):
        out.append(escape(text[pos:m.start()]))
        pos = m.end()
        if m.group("code"):
            out.append(f"<code>{escape(m.group('code')[1:-1])}</code>")
        elif m.group("bold"):
            out.append(f"<strong>{escape(m.group('bold')[2:-2])}</strong>")
        else:
            u = m.group("url")
            out.append(f'<a href="{escape(u)}">{escape(u)}</a>')
    out.append(escape(text[pos:] if text else ""))
    return Markup("".join(out))


def document(text: str) -> Markup:
    return Markup("\n".join(f"<p>{inline(line.strip())}</p>" for line in (text or "").split("\n")
                            if line.strip()))


def _n(v) -> str:
    return f"{float(v):g}"


def diagram(definition: dict) -> Markup:
    """Monochrome line drawing: solid outline, dashed cut borders, named parts.

    Every clickable element carries data-cut, the number of its row in the table.
    Parts that aren't a single place on the animal (fat, trim, hocks) get their
    own labelled boxes outside the drawing.
    """
    svg = definition.get("svg") or {}
    if svg.get("file"):
        # A traced/annotated SVG drawn from the supplied artwork. Returned whole
        # so the browser can style and highlight its elements from app.css.
        text = resources.files("cuttr").joinpath("static", svg["file"]).read_text(encoding="utf-8")
        text = re.sub(r"^<\?xml[^>]*\?>\s*", "", text)
        if 'class="cut-diagram"' not in text[:200]:
            text = text.replace("<svg", '<svg class="cut-diagram"', 1)
        return Markup(text)
    view = escape(str(svg.get("viewBox") or "0 0 1000 540"), quote=True)
    parts = [f'<svg class="cut-diagram" viewBox="{view}" role="img" '
             f'aria-label="Cut diagram" xmlns="http://www.w3.org/2000/svg">']

    parts.append(f'<path class="outline" d="{escape(str(svg.get("outline") or ""), quote=True)}"/>')
    for d in svg.get("details") or []:
        parts.append(f'<path class="detail" d="{escape(str(d), quote=True)}"/>')

    nose = svg.get("nose") or {}
    if nose:
        parts.append(f'<ellipse class="detail" cx="{_n(nose["cx"])}" cy="{_n(nose["cy"])}" '
                     f'rx="{_n(nose["rx"])}" ry="{_n(nose["ry"])}"/>')
    for xy in svg.get("nostrils") or []:
        parts.append(f'<circle class="nostril" cx="{_n(xy[0])}" cy="{_n(xy[1])}" r="2"/>')

    for zone in svg.get("zones") or []:
        n = int(zone.get("cut") or 0)
        parts.append(f'<path class="cut zone" data-cut="{n}" '
                     f'd="{escape(str(zone.get("d") or ""), quote=True)}"><title>Hocks</title></path>')

    for region in svg.get("regions") or []:
        n = int(region.get("cut") or 0)
        name = escape(str(region.get("name") or f"Cut {n}"))
        parts.append(f'<path class="cut" data-cut="{n}" '
                     f'd="{escape(str(region.get("d") or ""), quote=True)}"><title>{name}</title></path>')

    for region in svg.get("regions") or []:
        n = int(region.get("cut") or 0)
        xy = region.get("label") or [0, 0]
        name = escape(str(region.get("name") or ""))
        parts.append(f'<text class="cut-name" data-cut="{n}" x="{_n(xy[0])}" y="{_n(xy[1])}" '
                     f'text-anchor="middle">{name}</text>')

    for leader in svg.get("leaders") or []:
        n = int(leader.get("cut") or 0)
        text = escape(str(leader.get("text") or ""))
        line = escape(str(leader.get("line") or ""), quote=True)
        parts.append(f'<path class="leader" data-cut="{n}" d="{line}"/>')
        parts.append(f'<text class="leader-text" data-cut="{n}" x="{_n(leader.get("x", 0))}" '
                     f'y="{_n(leader.get("y", 0))}">{text}</text>')

    for box in svg.get("boxes") or []:
        n = int(box.get("cut") or 0)
        x, y = float(box.get("x", 0)), float(box.get("y", 0))
        w, h = float(box.get("width", 200)), float(box.get("height", 40))
        parts.append(f'<rect class="box" data-cut="{n}" x="{_n(x)}" y="{_n(y)}" '
                     f'width="{_n(w)}" height="{_n(h)}" rx="3"/>')
        for i, line in enumerate(box.get("lines") or []):
            parts.append(f'<text class="box-text" data-cut="{n}" x="{_n(x + 10)}" '
                         f'y="{_n(y + 21 + i * 14)}">{escape(str(line))}</text>')

    parts.append("</svg>")
    return Markup("\n".join(parts))
