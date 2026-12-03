"""Rebuild cuttr/static/hog-diagram.svg from the supplied hog-cuts.png.

Pipeline: wipe the old labels and cut lines, keep the traced silhouette/hatching
(vtracer), then draw our own dashed segmentation, labels and boxes on top.

    pip install vtracer pillow
    python tools/vectorize_hog.py hog-cuts.png
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from vtracer import Config, convert_file


def wipe_interior(src: Path, work: Path) -> None:
    im = Image.open(src).convert("RGB")
    d = ImageDraw.Draw(im)
    interior = [
        (405, 205), (600, 100), (800, 45), (1000, 45), (1200, 80), (1350, 150),
        (1450, 220), (1470, 300), (1470, 500), (1390, 575), (1240, 585),
        (900, 590), (600, 580), (405, 575),
    ]
    d.polygon(interior, fill="white")
    d.rectangle((430, 575, 540, 615), fill="white")   # tail of the old SHOULDER label
    d.rectangle((535, 720, 915, 815), fill="white")
    im.save(work)


def trace(png: Path, svg: Path) -> None:
    cfg = Config(mode="spline", filter_speckle=3, color_precision=4,
                 path_precision=2, corner_threshold=50, length_threshold=3.0)
    convert_file(str(png), str(svg), config=cfg)


def art_inner(svg: Path) -> str:
    text = svg.read_text(encoding="utf-8")
    text = re.sub(r"^.*?<svg[^>]*>", "", text, count=1, flags=re.S)
    text = text.rsplit("</svg>", 1)[0]
    # the traced white page background isn't needed inside the sheet page
    return re.sub(r'<path d="M0,0C[^"]+" fill="#FEFEFE"/>', "", text, count=1)


FONT = "font-family:'Courier New',monospace;font-weight:800;letter-spacing:.04em"


def label(n: int, text: str, x: int, y: int, size: int = 46, rotate: str = "") -> str:
    tr = f' transform="rotate({rotate})"' if rotate else ""
    return (f'<text class="cut-name" data-cut="{n}" x="{x}" y="{y}"{tr} '
            f'text-anchor="middle" style="font-size:{size}px;{FONT}">{text}</text>')


def tag(n: int, text: str, x: int, y: int, w: int, h: int, size: int = 28) -> str:
    return (f'<g data-cut="{n}"><rect class="tagbox" data-cut="{n}" x="{x}" y="{y}" '
            f'width="{w}" height="{h}" rx="4"/>'
            f'<text class="box-text" data-cut="{n}" x="{x + w / 2:g}" y="{y + h / 2 + size / 3:g}" '
            f'text-anchor="middle" style="font-size:{size}px;{FONT}">{text}</text></g>')


def region(n: int, points: str) -> str:
    return f'<polygon class="region" data-cut="{n}" points="{points}"/>'


def build(src: Path, out: Path) -> None:
    work, traced = src.with_name("hog-clean.png"), src.with_name("hog-art.svg")
    wipe_interior(src, work)
    trace(work, traced)
    art = art_inner(traced)

    band = ("M 390 200 L 600 120 L 800 45 L 1000 45 L 1200 80 L 1350 150 L 1450 210 "
            "L 1290 160 L 1150 150 L 900 140 L 600 180 Z")
    lines = "M 600 180 L 600 600 M 390 420 L 600 420 M 600 310 L 1150 330 M 1150 330 L 1250 600"

    parts = [
        '<svg class="cut-diagram" viewBox="0 0 1609 897" role="img" aria-label="Hog cut diagram" '
        'xmlns="http://www.w3.org/2000/svg">',
        '<defs><pattern id="hog-hatch" width="18" height="18" patternUnits="userSpaceOnUse" '
        'patternTransform="rotate(45)"><rect width="18" height="18" fill="#fff"/>'
        '<line x1="0" y1="0" x2="0" y2="18" stroke="#111" stroke-width="2"/></pattern></defs>',
        art,
        f'<path class="band" data-cut="9" d="{band}" fill="url(#hog-hatch)" '
        'stroke="#111" stroke-width="3"/>',
        f'<path class="cutline" d="{lines}"/>',
        region(1, "1150,180 1290,160 1450,220 1490,300 1490,500 1390,575 1250,600"),
        region(2, "600,135 1200,95 1290,160 1150,330 600,310"),
        region(3, "600,310 1150,330 1250,600 600,600"),
        region(4, "390,200 600,180 600,420 390,420"),
        region(5, "390,420 600,420 600,600 400,610"),
        region(8, "450,650 550,650 550,860 440,860"),
        region(8, "1160,620 1400,620 1400,870 1310,870"),
        label(1, "HAM", 1310, 420),
        label(2, "LOIN", 850, 260),
        label(3, "SIDE", 880, 480),
        label(4, "BUTT", 490, 300, 42, "-90 490 300"),
        label(5, "PICNIC", 490, 520, 40, "-90 490 520"),
        label(9, "FAT", 900, 130, 42),
        tag(7, "HEAD", 110, 400, 170, 66),
        tag(6, "NECK", 275, 225, 140, 62, 26),
        tag(8, "HOCKS", 40, 735, 180, 60, 28),
        tag(10, "TRIM / GRIND", 1230, 735, 340, 60, 28),
        "</svg>",
    ]
    out.write_text("\n".join(parts) + "\n", encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    src = Path(sys.argv[1] if len(sys.argv) > 1 else "hog-cuts.png")
    build(src, Path(__file__).parent.parent / "cuttr" / "static" / "hog-diagram.svg")
