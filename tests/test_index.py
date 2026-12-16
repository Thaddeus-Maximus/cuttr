def test_reopen_existing_index(farm, root):
    from cuttr.api import Cuttr
    assert Cuttr(root).summary()["sheets"] == 0
    farm.create({"id": "hog-001", "species": "hog"})
    assert Cuttr(root).summary()["sheets"] == 1


def test_index_and_warnings(farm):
    assert farm.refresh() is False
    farm.create({"id": "hog-001", "species": "hog"})
    assert farm.refresh() is False  # create() already refreshed
    s = farm.summary()
    assert s["sheets"] == 1
    assert s["cuts"] == 11
    codes = [w["code"] for w in farm.warnings()]
    assert "missing-cut-weight" not in codes   # '?' is a normal draft state
    assert "missing-carcass-weight" not in codes

    farm.set_status("hog-001", "received")
    info = [w["code"] for w in farm.warnings() if w["severity"] == "info"]
    assert info.count("missing-cut-weight") == 11
    assert "missing-carcass-weight" in info
    assert "missing-live-weight" in info
    assert not [w for w in farm.warnings() if w["severity"] == "warning"]


def test_full_text_search(farm):
    farm.create({"id": "hog-001", "species": "hog"})
    farm.save("hog-001", {"c_4_treatment": "Cure and smoke for bacon"})
    assert any(r["id"] == "hog-001" for r in farm.index.search("bacon"))
    assert farm.index.search("") == []
