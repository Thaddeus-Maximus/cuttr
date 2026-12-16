# cuttr — specification

Cutsheets for animals processed for meat: a drawing of the animal divided into
cuts, and a table saying how each cut is split, treated and packed. The source
of truth is a Markdown file per animal; the SQLite index is derived, disposable
and rebuilt from the files (as in grazr).

## 1. Principles

- **Files are the truth.** One `sheets/<id>.md` per animal. Frontmatter holds
  the data; the Markdown table in the body is a rendering regenerated on save.
- **`cd` is the interface.** `cd D:/farm/docs/cuttr && cuttr server`. `--root`
  overrides it.
- **Warn, don't refuse.** Unknown numbers are allowed: they show as `?` and get
  a lint warning. A missing weight never blocks a sheet.
- **Mirror grazr's architecture.** Python 3.11+, setuptools, argparse CLI,
  `api.py` shared with a stdlib `ThreadingHTTPServer`, Jinja2 templates,
  ruamel.yaml round-tripping, a disposable SQLite index in `.cuttr/`, and
  bundled static assets. No CDN, no login, no commits.
- **Standalone, familiar IDs.** cuttr does not read grazr's files, but animal
  IDs are free-form so the same IDs (`hog-001`, `orange-010`) can be reused.
  IDs are not validated.

## 2. Data root layout

```
cuttr.yaml                 optional overrides (settings and species definitions)
sheets/<id>.md             one cutsheet per animal
notes/                     free notes (not indexed)
.cuttr/index.sqlite        disposable index, with its own .gitignore of "*"
```

Every `*.md` in `sheets/` is a cutsheet. The index stores sheets, cuts, warnings
and full-text search over cut names, splits, treatments and notes; it is
rebuilt when any sheet's mtime changes.

## 3. Sheet file

```yaml
---
id: hog-001
species: hog
live_weight: 250
hanging_weight: 175
carcass_weight: 160
cuts:
  - number: 1
    name: Ham
    subs: Divide into rump, knuckle/shank and hock.
    weight: 32
    treatment: Bone-in roast, or cure and smoke.
    bone: Bone-in or boneless
    packaging: Vacuum seal; label cut and weight.
    packages: 3
  # ... one entry per cut
---
# hog-001 — Hog cutsheet

<!-- cuttr:table -->
| # | Cut | Sub-cuts / split points | Weight (lb) | Yield % | ... |
<!-- /cuttr:table -->

## Notes

Free prose.
```

The table between the markers is generated from frontmatter on save; notes
outside it are preserved verbatim. The `number` of a cut ties it to the matching
part name on the drawing. Blank sheets get only names and numbers: sub-cuts,
treatment and packaging stay empty unless copied from a template. Cut names are
read-only in the web table, there is no Bone column, and focusing a field selects
its whole value.

## 4. Species definitions

`cuttr/defaults.yaml` (packaged with the code) holds each species' label, cut
list and SVG geometry: a `viewBox`, an `outline` path, and one `regions` entry
per cut (`d` path plus a `label` position). Paths use absolute SVG M/L/C/Z
commands. The MVP ships hog only; lamb and cow are added through `cuttr.yaml`:

```yaml
species:
  hog:
    cuts:
      - number: 1
        name: Ham
        subs: ...
  lamb:
    label: Lamb
    svg: {viewBox: ..., outline: ..., regions: [...]}
    cuts: [...]
```

Overrides merge with the defaults per species; a whole `svg` or `cuts` key
replaces the shipped one. The hog drawing is a traced SVG (`static/hog-diagram.svg`)
built from the supplied cut chart: it keeps the silhouette and hatching, drops the
old lettering and solid cut lines, and adds dashed segmentation, part names and
boxes. Every clickable piece carries `data-cut`. The small vector paths in the
YAML remain as the PDF fallback. The hog ships ten
cuts — Ham, Loin, Side (ribs + belly), Boston Butt, Picnic, Neck, Head/Jowl,
Hocks, Fat/Leaf fat, and Trim/Grind. The hog is drawn with straight edges only;
fat, trim and hocks get their own labelled boxes outside the animal, since they
aren't one tidy region.

Lamb ships a second definition traced from `lamb.svg`. The green outline is
preserved; only the red cut lines are extended to meet it, then the outline is
split into named part paths (Leg, Loin, Rib, Shoulder, Neck, Head, Shank ×2).
Fat, Trim/Grind and Other notes are table-only rows with no part in the drawing.

## 5. Web UI

| URL | Content |
|---|---|
| `/` | List of cutsheets with weights and warning counts |
| `/create` | New sheet: ID, species, and a past animal to copy from with per-field checkboxes |
| `/s/<id>` | The hybrid view: drawing above the inline-editable cut table |
| `/s/<id>/print` | Print-ready HTML (Save as PDF in the browser) |
| `/s/<id>.md` | Download the source Markdown file |
| `/s/<id>.pdf` | Download a ReportLab-generated PDF |
| `/lint` | Warnings grouped by file |

Clicking a part name in the drawing highlights its table row, and clicking a
row highlights the part. Yield % = cut weight ÷ hanging weight (or carcass weight
when `yield_basis: carcass` or hanging is unknown), shown as `?` if either is
unknown.

## 6. CLI

Only `cuttr server` in the MVP. It indexes, prints a summary and serves the UI.
Future commands (`index`, `lint`, `render`) are deliberately not built yet.

## 7. Out of scope for the MVP

Lamb and cow definitions (the mechanism exists, the data doesn't), note parsing,
photos, users/login, hosting on a public interface, and CLI commands other than
`server`.
