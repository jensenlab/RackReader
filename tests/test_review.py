import pytest

from rackreader import review


def fake_result(orientation="normal"):
    wells = []
    for i in range(8):
        for j in range(12):
            wells.append({"node": [i, j], "code": f"{1000000000 + i * 12 + j}", "status": "ok", "center": [0, 0],
                          "variant": "raw", "tube_type": "thermo", "flags": []})
    wells[5].update(code="", status="unreadable")
    return {"orientation": orientation, "box_code": "TS1", "wells": wells, "warnings": []}


def test_edits_and_blockers():
    r = fake_result()
    rack = review.effective(r, {})
    assert rack["unresolved"] == ["A6"] and review.blockers(rack)
    rack = review.effective(r, {"wells": {"0,5": {"code": "1234567890"}}})
    assert rack["unresolved"] == [] and review.blockers(rack) == []
    rack = review.effective(r, {"wells": {"0,5": {"empty": True}}})
    assert rack["counts"]["empty"] == 1


def test_rotation_renames_wells():
    r = fake_result()
    a = {w["node"][0] * 12 + w["node"][1]: w["well"] for w in review.effective(r, {})["wells"]}
    b = {w["node"][0] * 12 + w["node"][1]: w["well"] for w in review.effective(r, {"orientation": "rotated_180"})["wells"]}
    assert a[0] == "A1" and b[0] == "H12"


def test_duplicate_blocks():
    rack = review.effective(fake_result(), {"wells": {"0,5": {"code": "1000000000"}}})
    assert any("more than one" in b for b in review.blockers(rack))


def test_expected_compare_and_exports():
    rack = review.effective(fake_result(), {"wells": {"0,5": {"empty": True}}})
    exp = review.parse_expected("well,code\nA1,1000000000\nA2,9999999999\nA6,5555555555\nB1,\n")
    c = review.compare(rack, exp)["verdict"]
    assert c["A1"]["result"] == "match" and c["A2"]["result"] == "wrong_tube"
    assert c["A6"]["result"] == "missing" and c["B1"]["result"] == "unexpected"
    with pytest.raises(ValueError):
        review.parse_expected("Z9,1")
    assert review.export_rack("s", rack, 300)["wells"]["A1"]["tube_barcode"] == "1000000000"
    assert review.export_csv("s", rack).splitlines()[0].startswith("rack_barcode,well")
