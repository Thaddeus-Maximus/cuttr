from cuttr import frontmatter, sheets
from cuttr.model import build


def test_create_blank_sheet(farm, root):
    eid = farm.create({"id": "hog-001", "species": "hog"})
    path = root / "sheets" / "hog-001.md"
    assert path.is_file()
    assert eid == "hog-001"
    data, body = frontmatter.read(path)
    assert data["id"] == "hog-001"
    assert data["species"] == "hog"
    assert len(data["cuts"]) == 11
    assert sheets.BEGIN in body and sheets.END in body
    assert "| Weight (lb) |" not in body   # no weights yet: numeric columns hidden


def test_leading_decimal_weights(farm, root):
    from cuttr.model import number
    from cuttr.sheets import num_or_text
    assert number(".76") == 0.76
    assert num_or_text(".76") == 0.76

    farm.create({"id": "hog-dec", "species": "hog"})
    farm.save("hog-dec", {"hanging_weight": "175", "c_1_weight": ".76",
                          "c_2_packages": ".5"})
    s = farm.sheet("hog-dec")
    assert s.cuts[0].weight == 0.76
    assert abs(s.yield_pct(s.cuts[0], farm.config) - 0.76 / 175 * 100) < 1e-9
    data, _ = frontmatter.read(root / "sheets" / "hog-dec.md")
    assert data["cuts"][0]["weight"] == 0.76


def test_blank_sheet_has_no_prefilled_text(farm, root):
    farm.create({"id": "hog-blank", "species": "hog"})
    s = farm.sheet("hog-blank")
    assert all(c.name and not (c.subs or c.treatment or c.packaging) for c in s.cuts)
    assert all(c.weight is None and c.packages is None for c in s.cuts)


def test_inline_edit_writes_back(farm, root):
    farm.create({"id": "hog-002", "species": "hog"})
    form = {
        "live_weight": "250", "hanging_weight": "175", "carcass_weight": "160",
        "c_1_weight": "32", "c_1_packages": "3",
    }
    farm.save("hog-002", form)
    s = farm.sheet("hog-002")
    assert s.live_weight == 250
    assert s.hanging_weight == 175
    assert s.cuts[0].weight == 32
    assert s.cuts[0].packages == 3
    pct = s.yield_pct(s.cuts[0], farm.config)
    assert abs(pct - 32 / 175 * 100) < 1e-6
    text = (root / "sheets" / "hog-002.md").read_text(encoding="utf-8")
    assert "| 32 |" in text
    saved, _ = frontmatter.read(root / "sheets" / "hog-002.md")
    assert saved["hanging_weight"] == 175        # a number, not the string '175'
    assert saved["cuts"][0]["weight"] == 32


def test_notes_survive_a_save(farm, root):
    farm.create({"id": "hog-003", "species": "hog"})
    path = root / "sheets" / "hog-003.md"
    text = path.read_text(encoding="utf-8")
    path.write_text(text + "\n\n## Notes\n\nKeep the rind.\n", encoding="utf-8")
    farm.index.refresh(force=True)
    farm.save("hog-003", {"c_1_weight": "30"})
    assert "Keep the rind." in path.read_text(encoding="utf-8")


def test_template_copies_selected_fields(farm, root):
    farm.create({"id": "source", "species": "hog"})
    farm.save("source", {"hanging_weight": "180", "c_1_weight": "34",
                          "c_1_treatment": "Cure and smoke", "c_1_subs": "Special split"})
    farm.create({"id": "copy", "species": "hog", "template": "source",
                 "copy_treatment": "1", "copy_subs": "1", "copy_notes": "1"})
    s = farm.sheet("copy")
    assert s.cuts[0].treatment == "Cure and smoke"
    assert s.cuts[0].subs == "Special split"
    assert s.cuts[0].weight is None          # weights not selected
    assert s.hanging_weight is None          # carcass weights not selected
