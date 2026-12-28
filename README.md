# cuttr

Cutsheets for lambs, hogs and cows, kept as plain Markdown files you can read and
edit in Obsidian. Each sheet pairs a monochrome line drawing of the animal —
dashed cut regions labelled by part name — with an editable table saying how
each cut is split, treated and packed. The SQLite index is derived and disposable; the files
are the truth.

## Use

```
pip install -e .
cd D:/farm/docs/cuttr          # the data root
cuttr server                   # http://127.0.0.1:8715
```

| Command | Does |
|---|---|
| `cuttr server [--port] [--host] [--root]` | Index, print a summary, run the web UI

`/` (and `/browse`) is **Browse**: on-hand stock with search, cart steppers and
exports. `/inventory` (admin) is **Inventory**: the baseline ledger showing
what we ever had, the patched baseline, and on hand, with inline **Store +**,
**Subtract −** and **Overwrite** controls. Each adjustment writes its own
Markdown record in `patches/`. Cutsheets live at `/cutsheets`, where the New
cutsheet button lives. Each cutsheet page can attach a PDF scan of the
butcher's actual cut sheet (`attachments/` in the data root).

## Pricing

`/prices` (admin) shows the parsed rules and lets you edit the raw
`pricing.yaml`. Rules match item names case-insensitively in file order (reorder
with ↑ / ↓ on `/prices`); the first match wins. `pork & sausage` catches both
"Pork Italian Sausage" and "Pork Chorizo Sausage". `|` is OR, `regex:` is an
escape hatch, and `*` is the catch-all. Prices use `Decimal`, with
`basis: lb | pack | each`. Resolved prices show on inventory lines, the cart
(with line values and checkout total), orders and the HTML/PDF exports. Checkout
snapshots unit price, rule and line total into the order so later rule changes
don't alter old orders.

## Login

`admin` / `admin` (overridable with `admin_user` / `admin_password` in
`cuttr.yaml`) unlocks editing, cutsheets and bulk actions. Everyone else can
browse inventory, add to cart, check out and view orders. Sessions are a cookie; "Stay signed in" stores a 30-day signed token backed by
`.cuttr-session-secret` in the data root, so it survives restarts. Logout
rotates that secret.

Orders get sequential IDs (`order-00001`, `order-00002`, …) and each has
printable HTML and PDF receipts at `/orders/<id>/receipt` and
`/orders/<id>/receipt.pdf`.

## Branding

Branding is optional and lives outside git in the data root: `branding.yaml`
(ignored) with `name`, `address`, `phone`, `payment`, `logo`, `font`, `primary`
and `accent`, plus files under `branding/` (also ignored). `logo` is shown in
the header and exports; `font` (TrueType for PDF embedding) is used **only on
receipts**, in both the standalone HTML and the generated PDF.

## Taking stock (cart + orders)

`/inventory` opens in browse mode: search, nested groups and a cart stepper on
each line. Inventory is the permanent record of what was ever had; it is never
reduced by a take. `/cart` holds the pending takes (`cart.yaml`); Checkout
records them in `orders/<order-id>.md` with a description and who it's for, and
clears the cart (`orders/order-00001.md`, etc.). Description and recipient are
optional. Remaining = inventory count − quantities in orders. Admins can apply
an order-level discount (`10%` or `$5`) or override the final total on each order
page; both are saved in the order frontmatter and reflected in totals and
receipts.
Editing/deleting inventory is done in the separate `?mode=edit` view and is a
correction, not a take.

Admins can download the whole inventory as a standalone HTML or PDF export
(`/inventory/export/html`, `/inventory/export/pdf`) to share outside the VPN.

`/orders` has checkboxes for bulk PDF (public) and, for admins, bulk cancel,
restore, edit and delete (deleted order files move to `.trash/`). Cancelling an
order sets `cancelled: true` in its Markdown file instead of deleting it: its
stock returns to inventory, the order stays in history with a Cancelled badge,
and its receipt is marked CANCELLED. It can be restored individually or in bulk.
Bulk edit changes descriptions, recipients, dates and order lines.

## Inventory

`/inventory` tracks packed meat as type + size + quantity (e.g. a 4.2 lb pork
shoulder roast, or 20 × 1 lb sausage packs), stored in `inventory.yaml` in the
data root. Each row can record an optional source cutsheet, cut number and date.
The "+ button" on a cutsheet row adds that cut straight to inventory. The list
has an add form and a Save all / Delete per row.

The cutsheet list has checkboxes for bulk Delete (to `.trash/`), Print selected
(one printable HTML page per sheet), PDF selected (one flowing PDF; cut tables
are never split across pages) and Edit selected (edit several same-species
sheets in one form and save them together).
The New cutsheet page suggests the next species-based ID (`hog-004`) when you
pick a species; you can still type your own. |

`cuttr` listens on 127.0.0.1 only and needs no login. `--root` overrides the
data root (the default is the directory you're standing in), as in grazr.

## What a sheet is

`sheets/<animal-id>.md` — one file per animal. The ID is free-form; you'll
usually reuse the same IDs as grazr (`hog-001`, `orange-010`, ...). Frontmatter
holds the weights and the cuts; the body holds a generated Markdown table and
your notes. Frontmatter is the truth — editing the table in Obsidian won't
change the data, so use the web form or the Properties panel.

When a sheet has no weights yet, the Packages, Weight and Yield columns are
hidden; enter a live/hanging/carcass weight and they reappear on save.

New sheets start with just the cut names — sub-cuts, treatment and packaging are
empty until you fill them in. Or copy a chosen set of fields from a past animal
(weights, sub-cuts, treatment, bone, packaging, package counts, notes) — you
pick which fields each time. Cut names are read-only, and there is no Bone
column; focusing a field selects its whole value. Unknown weights stay blank, show as `?`, and are
listed on the Lint page.

The hog drawing is split from `pig.svg` into `cuttr/static/hog-parts.svg` with
`python tools/split_lamb.py pig.svg --species hog --map hog --out hog-parts.svg`.
As with lamb, the outline is kept, the red cut lines divide it, and the named
parts are tagged for Inkscape and highlighting.

The shipped definitions cover hog and lamb. Lamb's drawing comes from
`lamb.svg` via `tools/split_lamb.py`: the green outline is kept untouched, the
red cut lines are extended to meet it, and the resulting parts are named SVG
paths with `id` and `inkscape:label` (Inkscape layers: Outline, Parts, Labels;
the cut-lines layer is hidden and unused). After saving edits in Inkscape, run
`python tools/split_lamb.py --retag lamb-parts.svg` — Inkscape strips the
`data-cut`/`class` attributes the web UI needs. Fat and Trim/Grind are table-only
rows with no part in the drawing.

Cut definitions live in the shipped `cuttr/defaults.yaml`. Put a `cuttr.yaml`
in the data root to override them (`species: ...`) or set `sheets_dir`, `unit`,
`yield_basis`, `default_species`, `statuses` and `received_status`. Statuses are
a mapping of key → label (e.g. `drafted: Drafted`, `sent: Sent to butcher`,
`received: Received meat back`); the sheet page has a dropdown and the list
shows the current stage. Cow can be added through that file.

Unknown weights show as `?` and are **not** lint errors — that's the normal
state for a draft. Once a sheet reaches `received_status`, missing weights are
listed on the Lint page as informational notes only, and the lint counter in the
nav counts only real warnings/errors.

## Outputs

Each sheet page offers: an inline-editable web view, a one-click Print (it prints
the current page directly), the source Markdown (`...md`), a generated PDF
(`...pdf`, ReportLab), Rename and Delete. Bulk Print also opens the browser's
print dialog directly. Printing and the generated PDF use portrait pages with
0.5″ margins; the diagram and table scale to fit the page width. The Delete button moves the file into `.trash/` so a deletion can be
undone by hand. The table shows Treatment, Packaging, Packages, Weight and
Yield % (Cut names are read-only); sub-cut notes stay in the file's frontmatter.

See `docs/SPEC.md` for the rules and `docs/DECISIONS.md` for why.

## Develop

```
pip install -e ".[dev]"
pytest
```
