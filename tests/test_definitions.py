from cuttr import config, render


def test_shipped_hog_definition():
    species = config.shipped_species()
    assert "hog" in species
    hog = species["hog"]
    names = [c["name"] for c in hog["cuts"]]
    assert names == ["Hams", "Loin", "Belly", "Shoulder", "Neck", "Head", "Jowl",
                     "Hocks", "Fat / Leaf fat", "Trim / Grind", "Other notes"]
    numbers = {c["number"] for c in hog["cuts"]}
    assert numbers == set(range(1, 12))
    assert hog["svg"]["file"] == "hog-parts.svg"
    svg = render.diagram(hog)
    assert not svg.startswith("<?xml")
    assert "cut-diagram" in svg and 'class="part"' in svg
    assert 'data-cut="1"' in svg and 'data-cut="8"' in svg
    assert 'data-cut="9"' not in svg      # fat, trim and notes are table-only


def test_shipped_lamb_definition():
    species = config.shipped_species()
    lamb = species["lamb"]
    assert [c["name"] for c in lamb["cuts"]] == [
        "Leg", "Loin", "Rib", "Shoulder", "Neck", "Head", "Shank",
        "Fat", "Trim / Grind", "Other notes"]
    assert lamb["svg"]["file"] == "lamb-parts.svg"
    svg = render.diagram(lamb)
    assert not svg.startswith("<?xml")
    assert 'class="part"' in svg and 'data-cut="1"' in svg
    assert svg.count('data-cut="7"') >= 2  # two shank parts share a number
    assert 'data-cut="8"' not in svg      # no hooves; fat/trim/notes are table-only


def test_config_overrides(root):
    (root / "cuttr.yaml").write_text(
        "unit: kg\nyield_basis: carcass\nstatuses:\n  draft: Draft\n  done: Done\n"
        "received_status: done\nspecies:\n  hog:\n    cuts:\n      - number: 1\n        name: Leg\n",
        encoding="utf-8")
    cfg = config.load(root)
    assert cfg.unit == "kg"
    assert cfg.yield_basis == "carcass"
    assert cfg.statuses == [("draft", "Draft"), ("done", "Done")]
    assert cfg.status_label("done") == "Done"
    assert cfg.received_status == "done"
    assert cfg.species["hog"]["cuts"][0]["name"] == "Leg"
    assert cfg.species["hog"]["svg"]["file"]  # shipped part survives a partial override
