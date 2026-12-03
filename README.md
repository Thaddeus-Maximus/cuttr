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
| `cuttr server [--port] [--host] [--root]` | Index, print a summary, run the web UI |

`cuttr` listens on 127.0.0.1 only and needs no login. `--root` overrides the
data root (the default is the directory you're standing in), as in grazr.

## What a sheet is

`sheets/<animal-id>.md` — one file per animal. The ID is free-form; you'll
usually reuse the same IDs as grazr (`hog-001`, `orange-010`, ...). Frontmatter
holds the weights and the cuts; the body holds a generated Markdown table and
your notes. Frontmatter is the truth — editing the table in Obsidian won't
change the data, so use the web form or the Properties panel.

New sheets can start blank or copy a chosen set of fields from a past animal
(weights, sub-cuts, treatment, bone, packaging, package counts, notes) — you
pick which fields each time. Unknown weights stay blank, show as `?`, and are
listed on the Lint page.

The hog drawing is traced from `hog-cuts.png` into `cuttr/static/hog-diagram.svg`;
`python tools/vectorize_hog.py` rebuilds it after wiping the old labels and drawing
fresh dashed cut lines, part names and boxes. line art, labels and highlight targets
all sit in that one SVG.

Cut definitions live in the shipped `cuttr/defaults.yaml`. Put a `cuttr.yaml`
in the data root to override them (`species: ...`) or set `sheets_dir`,
`unit`, `yield_basis` and `default_species`. The MVP ships a hog definition;
lamb and cow can be added through that file.

## Outputs

Each sheet page offers: an inline-editable web view, a printable HTML page
(`.../print`), the source Markdown (`...md`) and a generated PDF (`...pdf`,
ReportLab).

See `docs/SPEC.md` for the rules and `docs/DECISIONS.md` for why.

## Develop

```
pip install -e ".[dev]"
pytest
```
