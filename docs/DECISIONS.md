# Decisions

Recorded from the design Q&A, 2026-12-02.

- **D-1** A cutsheet is a per-animal record, but a past animal can be used as a
  template; often weights aren't known when the sheet is first made.
- **D-2** Generation produces all three: printable HTML, a real PDF (ReportLab)
  and the source Markdown file.
- **D-3** The butcher is the main reader; a farm record / inventory use may come
  later.
- **D-4** A sheet belongs to an animal ID; the ID is free-form and not validated
  (grazr IDs are simply reused by convention).
- **D-5** Species are built-ins plus overrides. Shipped definitions live in a
  YAML file (`cuttr/defaults.yaml`), never hardcoded in Python.
- **D-6** cuttr is standalone from grazr — no shared data root or writes.
- **D-7** The data root is wherever you `cd` (with `--root` as an override).
- **D-8** The shipped defaults are YAML; a data-root `cuttr.yaml` merges overrides.
- **D-9** "Treated" covers cure/smoke/age, grind/further processing, bone-in vs
  boneless, and packaging/labels.
- **D-10** Track live, hanging and carcass weights, per-cut weights, yield % and
  package counts.
- **D-11** The drawing is a monochrome SVG line drawing: solid outline, dashed
  cut regions, no color.
- **D-12** The drawing and the table highlight each other both ways.
- **D-13** Table columns: cut name + number, sub-cuts/split points, weight +
  yield %, treatment/method, bone, packaging/label, packages.
- **D-14** The table is edited inline in the browser and saved back to files.
- **D-15** Mirror grazr's architecture fully (CLI, api, stdlib server, Jinja2,
  files-as-truth, disposable SQLite index, docs).
- **D-16** The MVP is hogs end-to-end. Lamb and cow definitions can come later
  through YAML.
- **D-17** The Markdown file is the source of truth; HTML and PDF are exports.
- **D-18** Copying a template copies whichever fields you tick each time.
- **D-19** The index holds sheets, cuts and full-text search.
- **D-20** Unknown numbers are shown as `?` and produce a lint warning; they
  never block generation.
- **D-21** SVG geometry lives in the species YAML as paths, one per cut region.
- **D-22** The MVP CLI has only `server`.
- **D-23** (revision) Ribs and belly are one **Side** cut; add **Neck**, **Hocks**,
  **Fat / Leaf fat** and **Trim / Grind** — ten cuts total for a hog.
- **D-24** (revision) The drawing labels parts by name, not number. Redraw the hog
  with an angular body, a boxy head, no ears or snout, and cut lines that meet cleanly.
- **D-25** (revision) Fat, trim and hocks are labelled boxes outside the animal
  with no leader lines; the hocks box says only "HOCKS".
- **D-26** (2026-12-02) Replace the hand-authored hog geometry with a vector trace
  of the supplied cut chart: keep the silhouette and hatching, wipe the old
  labels/cut lines, and redraw dashed segmentation with our own cut names.
