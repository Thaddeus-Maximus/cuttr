# Questions asked before the build

These were answered in chat before any code was written; the answers became the
decisions in `DECISIONS.md`.

## Round 1

1. What is a cutsheet? → Per-animal record; a past animal can be used as a
   template; information like weight is often unknown at first.
2. What does "generation" produce? → All of it: printable HTML, a real PDF, and
   a Markdown file.
3. Who reads it? → Mostly the butcher; farm record/inventory later.
4. Tied to an animal or a template? → Per animal by ID (see 1).
5. Fixed species or configurable? → Built-ins plus overrides.
6. Relationship to grazr? → Standalone, but likely the same animal IDs.
7. Data root? → Pure cwd.
8. Where do cut definitions live? → Defaults in a YAML file, overrides in a
   data-root YAML, never hardcoded in Python.
9. What does "treated" capture? → Cure/smoke/age, grind/further processing,
   bone-in vs boneless, packaging/labels.
10. Measurements? → Per-cut weight, package count, hanging + carcass, live, yield %.
11. Graphic? → Monochrome SVG side view with dashed lines between cuts.
12. Linking? → Bidirectional highlight.
13. Table columns? → Name + number, sub-cuts/splits, weight + yield %, treatment,
    bone, packaging/label.
14. Editable? → Yes, inline.
15. Architecture? → Mirror grazr fully.
16. MVP? → One species end-to-end: hogs.

## Round 2

1. PDF method → ReportLab.
2. Markdown's role → Source of truth.
3. Template copy → Choose which fields each time.
4. Animal IDs → No validation.
5. Index → Sheets + cuts + full-text search.
6. Unknown data → Show `?` and a lint warning.
7. SVG geometry → Paths in species YAML.
8. CLI commands → `server` only.
9. Lamb and cow → Hog only for now.
