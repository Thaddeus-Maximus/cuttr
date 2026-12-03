from cuttr import config, render


def test_shipped_hog_definition():
    species = config.shipped_species()
    assert "hog" in species
    hog = species["hog"]
    names = [c["name"] for c in hog["cuts"]]
    assert names == ["Ham", "Loin", "Side", "Boston Butt", "Picnic", "Neck",
                     "Head / Jowl", "Hocks", "Fat / Leaf fat", "Trim / Grind"]
    numbers = {c["number"] for c in hog["cuts"]}
    assert numbers == set(range(1, 11))
    # Seven cuts are places on the animal; fat, trim and hocks are outside labels.
    assert len(hog["svg"]["regions"]) == 7
    assert {r["cut"] for r in hog["svg"]["regions"]} == {1, 2, 3, 4, 5, 6, 7}
    assert {b["cut"] for b in hog["svg"]["boxes"]} == {8, 9, 10}
    assert [b["lines"] for b in hog["svg"]["boxes"] if b["cut"] == 8] == [["HOCKS"]]
    assert all(str(r["d"]).startswith("M") for r in hog["svg"]["regions"])
    # the hog is drawn entirely with straight edges
    outline = str(hog["svg"]["outline"])
    assert outline.endswith("Z") and "C" not in outline

    svg = render.diagram(hog)
    assert "cut-diagram" in svg and 'data-cut="1"' in svg
    assert 'data-cut="9"' in svg and 'data-cut="10"' in svg
    assert "hatch" in svg


def test_config_overrides(root):
    (root / "cuttr.yaml").write_text(
        "unit: kg\nyield_basis: carcass\nspecies:\n  hog:\n    cuts:\n      - number: 1\n        name: Leg\n",
        encoding="utf-8")
    cfg = config.load(root)
    assert cfg.unit == "kg"
    assert cfg.yield_basis == "carcass"
    assert cfg.species["hog"]["cuts"][0]["name"] == "Leg"
    assert cfg.species["hog"]["svg"]["outline"]  # shipped part survives a partial override
