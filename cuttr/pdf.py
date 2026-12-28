"""Printable PDF output, generated with ReportLab (no browser needed)."""
from __future__ import annotations

import io
import re
from html import escape
from pathlib import Path

from reportlab.graphics.shapes import Circle, Drawing, Ellipse, Rect, SolidShape, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from svglib.svglib import svg2rlg

from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .model import order_totals
from .sheets import fmt_num

_TOK = re.compile(r"[MLCZmlcz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_CELL = ParagraphStyle("cell", fontName="Helvetica", fontSize=7.2, leading=8.8, alignment=TA_LEFT)
_HEAD = ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=7.4, leading=9, textColor=colors.white)


def cell_text(v) -> str:
    """Escape a value for a ReportLab Paragraph, keeping typed line breaks."""
    s = escape(str(v)).replace("\r\n", "\n").replace("\r", "\n")
    return s.replace("|", "\\|").replace("\n", "<br/>")


def _path(d: str, scale: float, height: float) -> object:
    """Absolute SVG M/L/C/Z → a ReportLab path, flipped into PDF coordinates."""
    toks = _TOK.findall(d or "")
    from reportlab.graphics.shapes import Path as RLPath
    p = RLPath()
    i, cmd, cur, start = 0, None, None, None

    def pt(x, y):
        return x * scale, (height - y) * scale

    while i < len(toks):
        t = toks[i]
        if t.upper() in ("M", "L", "C", "Z"):
            cmd = t.upper()
            i += 1
            if cmd == "Z":
                if start:
                    p.closePath(); cur = start
                cmd = None
            continue
        if cmd == "M" and i + 1 < len(toks):
            x, y = float(toks[i]), float(toks[i + 1]); i += 2
            px, py = pt(x, y)
            p.moveTo(px, py); cur = start = (px, py)
        elif cmd == "L" and i + 1 < len(toks):
            x, y = float(toks[i]), float(toks[i + 1]); i += 2
            px, py = pt(x, y)
            p.lineTo(px, py); cur = (px, py)
        elif cmd == "C" and i + 5 < len(toks):
            vals = [float(toks[i + k]) for k in range(6)]; i += 6
            pts = [pt(vals[0], vals[1]), pt(vals[2], vals[3]), pt(vals[4], vals[5])]
            p.curveTo(*pts[0], *pts[1], *pts[2]); cur = pts[2]
        else:
            i += 1
    return p


def drawing(definition: dict, max_width: float = 500) -> Drawing | None:
    svg = definition.get("svg") or {}
    if not svg.get("outline") and not svg.get("regions"):
        return None   # file-based diagrams are handled by the browser print view
    vb = (svg.get("viewBox") or "0 0 1000 540").split()
    if len(vb) < 4:
        return None
    w, h = float(vb[2]), float(vb[3])
    scale = max_width / w
    d = Drawing(w * scale, h * scale)
    try:
        for region in (svg.get("zones") or []) + (svg.get("regions") or []):
            shape = SolidShape(_path(str(region.get("d") or ""), scale, h))
            shape.strokeColor, shape.fillColor, shape.strokeWidth = colors.black, None, 0.5
            shape.strokeDashArray = [3, 2]
            d.add(shape)
        outline = SolidShape(_path(str(svg.get("outline") or ""), scale, h))
        outline.strokeColor, outline.fillColor, outline.strokeWidth = colors.black, None, 1.0
        d.add(outline)
        for s in svg.get("details") or []:
            shape = SolidShape(_path(str(s), scale, h))
            shape.strokeColor, shape.fillColor, shape.strokeWidth = colors.black, None, 0.7
            d.add(shape)
        nose = svg.get("nose") or {}
        if nose:
            d.add(Ellipse(float(nose["cx"]) * scale, (float(nose["cy"]) - float(nose["ry"])) * scale,
                          float(nose["rx"]) * 2 * scale, float(nose["ry"]) * 2 * scale,
                          strokeColor=colors.black, fillColor=None, strokeWidth=0.7))
        for xy in svg.get("nostrils") or []:
            d.add(Circle(float(xy[0]) * scale, float(xy[1]) * scale, 1.2,
                         strokeColor=None, fillColor=colors.black))
        for region in svg.get("regions") or []:
            xy = region.get("label") or [0, 0]
            d.add(String(float(xy[0]) * scale - 12, (h - float(xy[1])) * scale - 2,
                         str(region.get("name") or "")[:14], fontSize=6))
        for leader in svg.get("leaders") or []:
            line = SolidShape(_path(str(leader.get("line") or ""), scale, h))
            line.strokeColor, line.fillColor, line.strokeWidth = colors.HexColor("#777777"), None, 0.4
            line.strokeDashArray = [2, 2]
            d.add(line)
            d.add(String(float(leader.get("x", 0)) * scale,
                         (h - float(leader.get("y", 0))) * scale,
                         str(leader.get("text") or ""), fontSize=5))
        for box in svg.get("boxes") or []:
            x, y = float(box.get("x", 0)), float(box.get("y", 0))
            bw, bh = float(box.get("width", 200)), float(box.get("height", 40))
            d.add(Rect(x * scale, (h - y - bh) * scale, bw * scale, bh * scale,
                       strokeColor=colors.black, fillColor=None, strokeWidth=0.6))
            for i, line in enumerate(box.get("lines") or []):
                d.add(String((x + 8) * scale, (h - y - 20 - i * 12) * scale,
                             str(line)[:34], fontSize=5.5))
    except Exception:
        return None
    return d


def sheet_story(sheet, cfg, definition: dict) -> list:
    u = cfg.unit
    story = [Paragraph(f"<b>{sheet.id}</b> — {sheet.species.capitalize()} cutsheet",
                       ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=15, leading=18)),
             Spacer(1, 6)]
    weights = [f"Live: {fmt_num(sheet.live_weight) or '?'} {u}",
               f"Hanging: {fmt_num(sheet.hanging_weight) or '?'} {u}",
               f"Carcass: {fmt_num(sheet.carcass_weight) or '?'} {u}"]
    story.append(Paragraph("   ".join(weights), ParagraphStyle("w", fontName="Helvetica", fontSize=9)))
    story.append(Spacer(1, 6))

    art = drawing(definition)
    if art is not None:
        story.append(art)
        story.append(Spacer(1, 8))

    has = any(v is not None for v in (sheet.live_weight, sheet.hanging_weight, sheet.carcass_weight))
    head = ["#", "Cut", "Treatment / method", "Packaging / label"]
    if has:
        head += ["Pkgs", f"Wt ({u})", "Yield %"]
    rows = [[Paragraph(cell_text(h), _HEAD) for h in head]]
    for c in sheet.cuts:
        pct = sheet.yield_pct(c, cfg)
        vals = [str(c.number), c.name, c.treatment, c.packaging]
        if has:
            vals += [str(c.packages) if c.packages is not None else "?",
                     fmt_num(c.weight) if c.weight is not None else "?",
                     f"{pct:.1f}" if pct is not None else "?"]
        rows.append([Paragraph(cell_text(v), _CELL) for v in vals])
    widths = [16, 58, 124, 124] + ([34, 48, 44] if has else [])
    t = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#222222")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#888888")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f4f0")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(KeepTogether(t))   # never split a cut table across pages
    return story


def _doc(buf, title):
    return SimpleDocTemplate(buf, pagesize=letter,
                             leftMargin=0.5 * inch, rightMargin=0.5 * inch,
                             topMargin=0.5 * inch, bottomMargin=0.5 * inch,
                             title=title, author="cuttr")


def build(sheet, cfg, definition: dict) -> bytes:
    buf = io.BytesIO()
    _doc(buf, f"{sheet.id} cutsheet").build(sheet_story(sheet, cfg, definition))
    return buf.getvalue()


def _receipt_fonts(font_path=None) -> tuple[str, str]:
    """Use branding's font on receipts if ReportLab can embed it (TrueType)."""
    normal, bold = "Helvetica", "Helvetica-Bold"
    if font_path and Path(font_path).is_file():
        try:
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
            pdfmetrics.registerFont(TTFont("BrandReceipt", font_path))
            pdfmetrics.registerFontFamily("BrandReceipt", normal="BrandReceipt",
                                          bold="BrandReceipt", italic="BrandReceipt",
                                          boldItalic="BrandReceipt")
            normal = bold = "BrandReceipt"
        except Exception:
            pass                       # PostScript/CFF OTFs: fall back to Helvetica
    return normal, bold


def order_receipt_pdf(order, cfg, branding=None, logo_path=None, font_path=None) -> bytes:
    buf = io.BytesIO()
    font, bold = _receipt_fonts(font_path)
    st = lambda name, size, leading, is_bold=False: ParagraphStyle(
        name, fontName=bold if is_bold else font, fontSize=size, leading=leading)
    cell = ParagraphStyle("cell", fontName=font, fontSize=8.5, leading=11, alignment=TA_LEFT)
    head = ParagraphStyle("head", fontName=bold, fontSize=8.5, leading=11,
                          textColor=colors.white)

    story = []
    if branding and branding.enabled:
        if logo_path and Path(logo_path).is_file():
            if logo_path.lower().endswith(".svg"):
                d = svg2rlg(logo_path)
                if d is not None:
                    scale = 150 / d.width
                    d.width, d.height = 150, d.height * scale
                    d.scale(scale, scale)
                    story.append(d)
            else:
                ir = ImageReader(logo_path)
                w, h = ir.getSize()
                story.append(Image(logo_path, width=150, height=150 * h / w))
            story.append(Spacer(1, 6))
        if branding.name:
            story.append(Paragraph(f"<b>{escape(branding.name)}</b>", st("brand", 16, 20, True)))
        if branding.contact:
            story.append(Paragraph(escape(branding.contact), st("contact", 9.5, 13)))
        if branding.tagline:
            story.append(Paragraph(escape(branding.tagline), st("tagline", 9.5, 13)))
        story.append(Spacer(1, 10))
    story.extend([Paragraph("Receipt", st("title", 20, 24, True)),
             Spacer(1, 2)])
    if order.cancelled:
        story.append(Paragraph("<b>CANCELLED</b>",
                               ParagraphStyle("cancelled", fontName=bold, fontSize=14,
                                              leading=18, textColor=colors.HexColor("#b00000"))))
    story.extend([Spacer(1, 4),
             Paragraph(f"<b>{escape(order.description or 'Order')}</b>", st("sub", 13, 17, True)),
             Paragraph(f"To: {escape(order.recipient or '-')} &nbsp;&nbsp; "
                       f"Date: {escape(order.date or '-')} &nbsp;&nbsp; Order: {escape(order.id)}",
                       st("w", 10, 14)),
             Spacer(1, 10)])
    rows = [[Paragraph(cell_text(h), head) for h in
             ("Item", "Size", "Qty", "Unit price", "Total")]]
    for l in order.lines:
        rows.append([Paragraph(cell_text(v), cell) for v in (
            l.name, f"{fmt_num(l.size)} {l.unit}", str(l.count),
            (f"${fmt_num(l.unit_price)}/{l.basis}" if l.unit_price is not None else ""),
            f"${fmt_num(l.line_total)}" if l.line_total is not None else "")])
    t = Table(rows, colWidths=[190, 70, 45, 95, 90], repeatRows=1, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#222222")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#888888")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(KeepTogether(t))
    sub, disc, total = order_totals(order)
    if disc > 0:
        story.append(Spacer(1, 4))
        story.append(Paragraph(
            f"Subtotal: ${sub:,.2f} &nbsp;&nbsp; Discount ({escape(order.discount)}): −${disc:,.2f}",
            st("discount", 9.5, 13)))
    if order.total_override is not None:
        story.append(Spacer(1, 4))
        story.append(Paragraph("Price overridden", st("override", 9.5, 13)))
    story.append(Spacer(1, 8))
    story.append(Paragraph(f"<b>Total: ${total:,.2f}</b>", st("total", 13, 17, True)))
    if branding and branding.payment:
        story.append(Spacer(1, 14))
        story.append(Paragraph(escape(branding.payment), st("payment", 10, 14)))
    _doc(buf, f"Receipt {order.id}").build(story)
    return buf.getvalue()


def inventory_pdf(items, cfg, pricing=None) -> bytes:
    buf = io.BytesIO()
    groups: dict[str, list] = {}
    for item in sorted(items, key=lambda i: (i.name.casefold(), i.size or 0)):
        groups.setdefault(item.name, []).append(item)
    story = [Paragraph("<b>Inventory</b>",
                       ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=16, leading=20)),
             Spacer(1, 8)]
    for name, rows in groups.items():
        total = sum(i.total for i in rows)
        first_price = pricing.resolve(rows[0]) if pricing else None
        price_text = (first_price.label if first_price and first_price.unit > 0
                      else '<font color="#c0392b">price unspecified</font>')
        story.append(Paragraph(f"<b>{escape(name)}</b> — {fmt_num(total)} {cfg.unit} · {price_text}",
                               ParagraphStyle("group", fontName="Helvetica-Bold", fontSize=10, leading=13)))
        story.append(Spacer(1, 3))
        data = [[Paragraph(cell_text(h), _HEAD) for h in
                 ("Size", "Qty", "Total", "Unit price", "Value", "Source", "Notes")]]
        for i in rows:
            price = pricing.resolve(i) if pricing else None
            data.append([Paragraph(cell_text(v), _CELL) for v in (
                f"{fmt_num(i.size)} {i.unit}", str(i.count),
                f"{fmt_num(i.total)} {i.unit}",
                price.label if price else "", price.total_label if price else "",
                i.source, i.notes)])
        t = Table(data, colWidths=[55, 30, 55, 60, 60, 100, 130], repeatRows=1, hAlign="LEFT")
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#222222")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#888888")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(KeepTogether(t))
        story.append(Spacer(1, 10))
    _doc(buf, "Inventory").build(story)
    return buf.getvalue()


def orders_pdf(orders, cfg) -> bytes:
    buf = io.BytesIO()
    story = []
    for i, order in enumerate(orders):
        if i:
            story.append(Spacer(1, 14))
        story.append(Paragraph(
            f"<b>{order.id}</b> — {escape(order.description or 'Order')}"
            f"{' [CANCELLED]' if order.cancelled else ''}",
            ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=14, leading=17)))
        story.append(Paragraph(
            f"To: {escape(order.recipient or '-')} &nbsp;&nbsp; Date: {escape(order.date or '-')}",
            ParagraphStyle("w", fontName="Helvetica", fontSize=9)))
        story.append(Spacer(1, 6))
        rows = [[Paragraph(cell_text(h), _HEAD)
                 for h in ("Item", "Size", "Taken", "Total", "Source")]]
        for line in order.lines:
            rows.append([Paragraph(cell_text(v), _CELL) for v in (
                line.name, f"{fmt_num(line.size)} {line.unit}", str(line.count),
                f"{fmt_num((line.size or 0) * line.count)} {line.unit}", line.source)])
        t = Table(rows, colWidths=[150, 95, 60, 95, 140], repeatRows=1, hAlign="LEFT")
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#222222")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#888888")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(KeepTogether(t))
    _doc(buf, "cuttr orders").build(story)
    return buf.getvalue()


def build_many(pairs, cfg) -> bytes:
    """One PDF with every selected cutsheet on its own page(s)."""
    buf = io.BytesIO()
    story = []
    for i, (sheet, definition) in enumerate(pairs):
        if i:
            story.append(Spacer(1, 14))
        story += sheet_story(sheet, cfg, definition)
    _doc(buf, "cuttr cutsheets").build(story)
    return buf.getvalue()
