"""Cut lamb.svg's green outline into parts along its red cutting lines.

Each output part is a named SVG path (id + inkscape:label) so it stays editable
in Inkscape. Usage: python tools/split_lamb.py
"""
from __future__ import annotations

import argparse
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from shapely.geometry import LineString, Polygon, Point
from shapely.ops import split, unary_union

SRC = Path("lamb.svg")
OUT = Path("lamb-parts.svg")
LAMB_CUT_NUMBERS = {"LEG": 1, "LOIN": 2, "RIB": 3, "SHOULDER": 4,
                    "NECK": 5, "HEAD": 6, "SHANK": 7, "HOOF": 8}
HOG_CUT_NUMBERS = {"HAMS": 1, "LOIN": 2, "BELLY": 3, "SHOULDER": 4,
                   "NECK": 5, "HEAD": 6, "JOWL": 7, "HOCKS": 8}
SVG = "http://www.w3.org/2000/svg"
INK = "http://www.inkscape.org/namespaces/inkscape"
ET.register_namespace("", SVG)
ET.register_namespace("inkscape", INK)
ET.register_namespace("sodipodi", "http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd")

NUM = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
BEZIER_STEPS = 16
SIZES = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


def flatten(d: str, tx: float = 0.0, ty: float = 0.0) -> list[list[tuple[float, float]]]:
    """SVG path → subpaths, with curves sampled into points. Handles M...V/H."""
    nums = [(m.start(), float(m.group())) for m in NUM.finditer(d)]
    ops = [(m.start(), m.group()) for m in re.finditer(r"[MmLlHhVvCcSsQqTtAaZz]", d)]
    groups: list[tuple[str, list[float]]] = []
    for j, (pos, letter) in enumerate(ops):
        start = next((k for k, (p, _) in enumerate(nums) if p > pos), len(nums))
        end = (next((k for k, (p, _) in enumerate(nums) if p > ops[j + 1][0]), len(nums))
               if j + 1 < len(ops) else len(nums))
        groups.append((letter, [v for _, v in nums[start:end]]))

    out: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []
    x = y = 0.0
    start = (0.0, 0.0)
    for cmd, vals in groups:
        rel, up = cmd.islower(), cmd.upper()
        n = SIZES[up]
        if up == "Z":
            if cur:
                cur.append((start[0] + tx, start[1] + ty))
                out.append(cur)
                cur = []
            x, y = start
            continue
        for k in range(0, len(vals) - n + 1, n):
            v = vals[k:k + n]
            if up == "M" and k > 0:   # extra pairs after a moveto are linetos
                x, y = (x + v[0], y + v[1]) if rel else (v[0], v[1])
                cur.append((x + tx, y + ty))
            elif up == "M":
                nx, ny = (x + v[0], y + v[1]) if rel else (v[0], v[1])
                if cur:
                    out.append(cur)
                cur = [(nx + tx, ny + ty)]
                x, y, start = nx, ny, (nx, ny)
            elif up == "L":
                x, y = (x + v[0], y + v[1]) if rel else (v[0], v[1])
                cur.append((x + tx, y + ty))
            elif up == "H":
                x = x + v[0] if rel else v[0]
                cur.append((x + tx, y + ty))
            elif up == "V":
                y = y + v[0] if rel else v[0]
                cur.append((x + tx, y + ty))
            elif up in ("C", "S", "Q", "T"):
                x0, y0 = x, y
                if up == "C":
                    c1 = (x + v[0], y + v[1]) if rel else (v[0], v[1])
                    c2 = (x + v[2], y + v[3]) if rel else (v[2], v[3])
                    end = (x + v[4], y + v[5]) if rel else (v[4], v[5])
                elif up == "Q":
                    c1 = c2 = (x + v[0], y + v[1]) if rel else (v[0], v[1])
                    end = (x + v[2], y + v[3]) if rel else (v[2], v[3])
                elif up == "T":
                    c1 = c2 = (2 * x - x0, 2 * y - y0)
                    end = (x + v[0], y + v[1]) if rel else (v[0], v[1])
                else:
                    c1 = (2 * x - x0, 2 * y - y0)
                    c2 = (x + v[0], y + v[1]) if rel else (v[0], v[1])
                    end = (x + v[2], y + v[3]) if rel else (v[2], v[3])
                for step in range(1, BEZIER_STEPS + 1):
                    t = step / BEZIER_STEPS
                    u = 1 - t
                    px = u**3 * x0 + 3 * u*u*t * c1[0] + 3 * u*t*t * c2[0] + t**3 * end[0]
                    py = u**3 * y0 + 3 * u*u*t * c1[1] + 3 * u*t*t * c2[1] + t**3 * end[1]
                    cur.append((px + tx, py + ty))
                x, y = end
            elif up == "A":
                x, y = (x + v[5], y + v[6]) if rel else (v[5], v[6])
                cur.append((x + tx, y + ty))
    if cur:
        out.append(cur)
    return out


def path_d(subpaths) -> str:
    parts = []
    for pts in subpaths:
        pts = [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]
        if len(pts) < 2:
            continue
        parts.append("M " + " L ".join(f"{x:.4f},{y:.4f}" for x, y in pts) + " Z")
    return " ".join(parts)


def text_anchor(el, tx, ty):
    """Text position after its rotate() and the layer's translate()."""
    x, y = float(el.get("x", 0)), float(el.get("y", 0))
    m = re.search(r"rotate\(([-\d.]+)(?:[,\s]+([-\d.]+)[,\s]+([-\d.]+))?\)", el.get("transform", ""))
    if m:
        a = math.radians(float(m.group(1)))
        cx, cy = float(m.group(2) or 0), float(m.group(3) or 0)
        dx, dy = x - cx, y - cy
        x = cx + dx * math.cos(a) - dy * math.sin(a)
        y = cy + dx * math.sin(a) + dy * math.cos(a)
    return x + tx, y + ty - 0.18


def main(src=SRC, out=OUT, species="lamb", numbers=LAMB_CUT_NUMBERS):
    root = ET.parse(src).getroot()
    group = root.find(f".//{{{SVG}}}g")
    m = re.search(r"translate\(([-\d.]+),\s*([-\d.]+)\)", group.get("transform", ""))
    tx, ty = (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)

    outline, cuts, labels = [], [], []
    green_path = green_transform = ""
    for el in group:
        tag = el.tag.split("}")[-1]
        style = el.get("style", "")
        if tag == "path" and "#00ff00" in style:
            green_path = el.get("d", "")
            green_transform = group.get("transform", "")
            outline += flatten(green_path, tx, ty)
        elif tag == "path" and "#ff0000" in style:
            cuts += flatten(el.get("d", ""), tx, ty)
        elif tag == "text":
            x, y = text_anchor(el, tx, ty)
            labels.append(("".join(el.itertext()).strip(), x, y))

    print("outline subpaths:", [len(p) for p in outline], "cut subpaths:", [len(p) for p in cuts])
    poly = Polygon(outline[0])
    if not poly.is_valid:
        poly = poly.buffer(0)
    def extend(pts):
        """Push both ends along their tangent, away from the body, so they cross."""
        def outside(p, q):
            vx, vy = p[0] - q[0], p[1] - q[1]
            h = max((vx * vx + vy * vy) ** 0.5, 1e-9)
            best = None
            for sign in (1, -1):
                for t in (0.5, 1, 2, 3, 5, 8, 12, 20):
                    cand = Point(p[0] + sign * vx / h * t, p[1] + sign * vy / h * t)
                    if not poly.contains(cand):
                        if best is None or t < best[0]:
                            best = (t, cand)
                        break
            return (best[1].x, best[1].y) if best else p

        return [outside(pts[0], pts[1]), *pts, outside(pts[-1], pts[-2])]

    def boundary_to_boundary(pts):
        hit = LineString(extend(pts)).intersection(poly.buffer(0.02))
        if hit.geom_type == "LineString":
            return hit
        parts = [g for g in (hit.geoms if hasattr(hit, "geoms") else []) if g.geom_type == "LineString"]
        return max(parts, key=lambda g: g.length) if parts else LineString(pts)

    lines = [boundary_to_boundary(pts) for pts in cuts if len(pts) > 1]
    print("outline bounds:", tuple(round(v, 2) for v in poly.bounds),
          "cut lines:", len(lines))
    pieces = [g for g in split(poly, unary_union(lines)).geoms
              if g.geom_type == "Polygon" and g.area > 0.2]
    pieces.sort(key=lambda p: (-p.centroid.y, p.centroid.x))

    assigned: dict[int, list[str]] = {}
    for name, x, y in labels:
        pt = Point(x, y)
        hit = next((i for i, p in enumerate(pieces) if p.contains(pt)), None)
        if hit is None:
            hit = min(range(len(pieces)), key=lambda i: pieces[i].distance(pt))
        assigned.setdefault(hit, []).append(name)

    print(f"outline area {poly.area:.3f}, {len(pieces)} pieces")
    for i, p in enumerate(pieces):
        print(f"  {i:2d} area={p.area:.3f} center=({p.centroid.x:.2f},{p.centroid.y:.2f}) "
              f"-> {', '.join(assigned.get(i, ['UNLABELLED']))}")

    svg_out = ET.Element(f"{{{SVG}}}svg", {
        "width": root.get("width"), "height": root.get("height"),
        "viewBox": root.get("viewBox"), "version": "1.1", "id": f"{species}-parts",
    })
    ET.SubElement(svg_out, f"{{{SVG}}}title").text = f"{species.capitalize()} cuts — outline and parts"

    def layer(name, label):
        return ET.SubElement(svg_out, f"{{{SVG}}}g", {
            "id": name, f"{{{INK}}}groupmode": "layer", f"{{{INK}}}label": label})

    ol = layer(f"{species}-outline-layer", "Outline")
    ET.SubElement(ol, f"{{{SVG}}}path", {
        "id": f"{species}-outline", f"{{{INK}}}label": "Outline", "d": green_path,
        "transform": green_transform,
        "style": "fill:none;stroke:#00ff00;stroke-width:0.264583"})
    pl = layer(f"{species}-parts-layer", "Parts")
    labelled = {i: v[0] for i, v in assigned.items()}
    seen: dict[str, int] = {}
    for i, p in enumerate(pieces):
        if i in labelled:
            name = labelled[i]
        else:
            nearest = min(labelled, key=lambda j: pieces[j].distance(p))
            name = labelled[nearest]
        seen[name] = seen.get(name, 0) + 1
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        if seen[name] > 1:
            slug += f"-{seen[name]}"
            name = f"{name} {seen[name]}"
        ET.SubElement(pl, f"{{{SVG}}}path", {
            "id": f"{species}-part-{slug}", "class": "part", f"{{{INK}}}label": name,
            "data-part": name, "data-cut": str(numbers.get(name.split()[0], 0)),
            "d": path_d([list(p.exterior.coords)]),
            "style": "fill:none;stroke:#222;stroke-width:0.12"})
    tl = layer(f"{species}-labels-layer", "Labels")
    for name, x, y in labels:
        t = ET.SubElement(tl, f"{{{SVG}}}text", {
            "id": f"{species}-label-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"),
            "class": "part-label", f"{{{INK}}}label": name,
            "data-cut": str(numbers.get(name, 0)),
            "x": f"{x:.4f}", "y": f"{y + 0.18:.4f}",
            "style": "font-size:0.529px;font-family:Arial;font-weight:bold;fill:#000"})
        t.text = name
    ET.ElementTree(svg_out).write(out, encoding="utf-8", xml_declaration=True)
    print(f"wrote {out}")


def retag(path: Path, numbers=LAMB_CUT_NUMBERS) -> None:
    """Re-add cuttr's class/data-cut attributes after an Inkscape save.

    Inkscape strips attributes it doesn't know, so run this on the refined
    SVG before copying it into cuttr/static/. Geometry is left untouched.
    """
    tree = ET.parse(path)
    root = tree.getroot()
    for el in root.iter():
        label = el.get(f"{{{INK}}}label")
        if not label:
            continue
        kind = el.tag.split("}")[-1]
        key = label.split()[0]
        if kind == "path" and key in numbers:
            el.set("class", "part")
            el.set("data-cut", str(numbers[key]))
        elif kind == "text" and label in numbers:
            el.set("class", "part-label")
            el.set("data-cut", str(numbers[label]))
    tree.write(path, encoding="utf-8", xml_declaration=True)
    print(f"re-tagged {path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Split an Inkscape cut chart into named parts.")
    ap.add_argument("source", nargs="?", default=str(SRC))
    ap.add_argument("--out")
    ap.add_argument("--species", help="prefix for ids/layers (default: source stem)")
    ap.add_argument("--map", choices=["lamb", "hog"], help="cut-label numbering")
    ap.add_argument("--retag", help="instead of splitting, re-add attributes to an edited SVG")
    args = ap.parse_args()
    numbers = {"lamb": LAMB_CUT_NUMBERS, "hog": HOG_CUT_NUMBERS}[
        args.map or args.species or Path(args.retag or args.source).stem]
    if args.retag:
        retag(Path(args.retag), numbers)
    else:
        stem = Path(args.source).stem
        species = args.species or ("hog" if stem == "pig" else stem)
        out = Path(args.out or f"{species}-parts.svg")
        main(Path(args.source), out, species, numbers)
