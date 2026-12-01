import io

import openpyxl
import pytest

from rackreader.catalog import Catalog, read_table

CSV = """Box Barcode,Box ID,Box Position,Scan Barcode,Strain ID,Organism,Growth Media,Notes:,Label1
RACK-1,Box 01,A1,,10798,Escherichia coli,LB,first,0
RACK-1,Box 01,B1,TUBE-B1,13032,Corynebacterium glutamicum,TSA,,0
,Box 01,C1,TUBE-C1,47054,Pseudomonas putida,LB,,0
,Box 09,A1,,1,nowhere,LB,,0
"""


@pytest.fixture
def cat(tmp_path):
    c = Catalog(tmp_path / "c.db")
    h, rows, *_ = read_table(CSV.encode(), "stocks.csv")
    c.import_table(h, rows)
    return c


def test_import_maps_columns_and_resolves_box_names(cat):
    s = cat.by_barcode("TUBE-C1")
    assert s["rack"] == "RACK-1" and s["well"] == "C1"           # box resolved from its name
    assert s["attributes"] == {"Strain ID": "47054", "Organism": "Pseudomonas putida", "Growth Media": "LB"}  # junk column dropped
    assert cat.rack("RACK-1")["name"] == "Box 01"
    assert cat.counts() == {"stocks": 4, "racks": 2, "in_boxes": 4, "planned": 2}   # Box 09 is only a name: kept as a listed box


def test_reimport_updates_and_never_blanks(cat):
    h, rows, *_ = read_table(b"Box Barcode,Scan Barcode,Box Position,Organism\nRACK-1,TUBE-B1,B1,\n", "x.csv")
    r = cat.import_table(h, rows)
    assert r["updated"] == 1 and cat.by_barcode("TUBE-B1")["attributes"].get("Strain ID") == "13032"


def test_search_finds_box_and_well(cat):
    hit = cat.search("pseudomonas")["hits"][0]
    assert (hit["rack_name"], hit["well"]) == ("Box 01", "C1")
    assert cat.search("coli box 01")["count"] == 1
    assert cat.search("zzz")["count"] == 0


def test_scan_attaches_barcode_to_planned_slot_and_moves_tubes(cat):
    res = cat.place_rack("RACK-1", {"A1": "NEW-1", "B1": "TUBE-B1", "D1": "STRAY"}, "scan1")
    assert res["attached"] == 1 and res["created"] == 1 and res["removed"] == 2   # TUBE-C1 and TUBE-B1 cleared then B1 re-placed
    assert cat.by_barcode("NEW-1")["attributes"]["Organism"] == "Escherichia coli"  # the planned A1 record now has its barcode
    assert cat.by_barcode("TUBE-C1")["rack"] is None                                # not in the box any more; record kept
    cat.place_rack("RACK-2", {"A1": "TUBE-B1"})
    assert cat.by_barcode("TUBE-B1")["rack"] == "RACK-2" and cat.rack("RACK-1")["stocks"][0]["barcode"] == "NEW-1"


def test_browse_by_place(cat):
    cat.set_rack("RACK-1", place="Freezer 2 / Shelf 3")
    cat.set_rack("RACK-X", name="Box 07", place="/Freezer 2")
    assert cat.browse("/")["folders"] == [{"name": "Freezer 2", "racks": 2}]
    top = cat.browse("/Freezer 2")
    assert [r["barcode"] for r in top["racks"]] == ["RACK-X"] and top["folders"] == [{"name": "Shelf 3", "racks": 1}]


def test_xlsx_import_and_roundtrip(cat, tmp_path):
    wb = openpyxl.Workbook()
    wb.active.title = "Notes"
    ws = wb.create_sheet("StockList")
    ws.append(["Box Barcode", "Box ID", "Box Position", "Scan Barcode", "Culture ID", "OD", "#N/A col"])
    ws.append(["R9", "Box 09", "A1", "T9", "strain-9", 0.5, "#N/A"])
    buf = io.BytesIO()
    wb.save(buf)
    h, rows, sheet, names = read_table(buf.getvalue(), "list.xlsx")
    assert sheet == "StockList" and names == ["Notes", "StockList"]
    cat.import_table(h, rows)
    assert cat.by_barcode("T9")["name"] == "strain-9"
    h2, rows2, *_ = read_table(cat.export_csv().encode(), "out.csv")
    other = Catalog(tmp_path / "other.db")
    other.import_table(h2, rows2)
    assert other.counts()["stocks"] == cat.counts()["stocks"]


def test_bad_files():
    with pytest.raises(ValueError):
        read_table(b"just one line", "a.csv")
    with pytest.raises(ValueError):
        read_table(b"a,b\n1,2\n", "a.csv")


GRID = b"Box 03,1,2,3,4,5,6,7,8,9,10,11,12\nA,strain one,strain two,---,,,,,,,,,\nB,strain three,,,,,,,,,,,\n"


def test_listed_box_without_barcode_is_linked_when_scanned(cat):
    assert [b["name"] for b in cat.pending()] == ["Box 09"]
    cat.link_rack("~Box 09", "REALCODE")
    assert cat.pending() == [] and cat.rack("REALCODE")["name"] == "Box 09" and cat.rack("REALCODE")["linked"]
    assert list(cat.occupancy("REALCODE")) == ["A1"]
    res = cat.place_rack("REALCODE", {"A1": "SCANNED"})            # the listed slot takes the tube's barcode
    assert res["attached"] == 1 and cat.by_barcode("SCANNED")["name"] == "" and cat.by_barcode("SCANNED")["attributes"]["Organism"] == "nowhere"
    with pytest.raises(ValueError):
        cat.link_rack("~nothing", "X")
    with pytest.raises(ValueError):
        cat.link_rack("RACK-1", "Y")                                # only listed boxes can be linked


def test_cannot_link_over_a_box_with_tubes(cat):
    cat.import_table(*read_table(b"Box,Box Position,Name\nBox 20,A1,x\n", "b.csv")[:2])
    with pytest.raises(ValueError, match="already has tubes"):
        cat.link_rack("~Box 20", "RACK-1")


def test_plate_map_grid_import(tmp_path):
    c = Catalog(tmp_path / "g.db")
    h, rows, *_ = read_table(GRID, "box3.csv")
    assert rows == [["box3", "A1", "strain one"], ["box3", "A2", "strain two"], ["box3", "B1", "strain three"]]   # '---' is an empty position
    r = c.import_table(h, rows)
    assert r["added"] == 3 and c.pending()[0]["name"] == "box3" and c.search("strain two")["hits"][0]["well"] == "A2"
    h, rows, *_ = read_table(GRID, "box3.csv", box="Box 03")
    assert rows[0][0] == "Box 03"


def test_xlsx_picks_the_box_list_and_reads_grid_sheets():
    wb = openpyxl.Workbook()
    wb.active.title = "Notes"
    wb.active.append(["nothing useful"])
    g = wb.create_sheet("Matrix Box template")
    g.append([None, 1, 2, 3, 4, 5, 6, 7, 8])
    g.append(["A", "s1", "---", "s3"])
    buf = io.BytesIO()
    wb.save(buf)
    h, rows, sheet, _ = read_table(buf.getvalue(), "m.xlsx", box="Matrix 1")
    assert sheet == "Matrix Box template" and rows == [["Matrix 1", "A1", "s1"], ["Matrix 1", "A3", "s3"]]


def test_diff_shows_what_a_scan_would_change(cat):
    cat.place_rack("RACK-1", {"A1": "TUBE-A1", "B1": "TUBE-B1", "C1": "TUBE-C1"})
    cat.place_rack("RACK-2", {"A1": "TUBE-Z"})
    # B1 and C1 swapped places, A1 left the box, Z came over from RACK-2, and Q is unknown
    d = cat.diff_rack("RACK-1", {"B1": "TUBE-C1", "C1": "TUBE-B1", "D1": "TUBE-Z", "E1": "TUBE-Q"})
    assert {(m["code"], m["from"], m["to"]) for m in d["moved_within"]} == {("TUBE-C1", "C1", "B1"), ("TUBE-B1", "B1", "C1")}
    assert d["moved_in"][0]["from_box"] == "RACK-2" and [r["code"] for r in d["removed"]] == ["TUBE-A1"]
    assert [n["code"] for n in d["new"]] == ["TUBE-Q"] and d["changes"] == 5
    assert cat.by_barcode("TUBE-B1")["well"] == "B1"                       # diff wrote nothing
    cat.place_rack("RACK-1", {"B1": "TUBE-C1", "C1": "TUBE-B1", "D1": "TUBE-Z", "E1": "TUBE-Q"})
    assert cat.by_barcode("TUBE-C1")["well"] == "B1" and cat.by_barcode("TUBE-Z")["rack"] == "RACK-1"
    assert cat.by_barcode("TUBE-A1")["rack"] is None and cat.by_barcode("TUBE-A1")["name"] is not None   # record kept
    assert cat.diff_rack("RACK-1", {"B1": "TUBE-C1"})["unchanged"] == 1


def test_table_edits_move_stocks_and_refuse_collisions(cat):
    a = cat.by_barcode("TUBE-B1")
    assert cat.update(a["id"], name="renamed", well="F6")["well"] == "F6"
    with pytest.raises(ValueError, match="already belongs"):
        cat.update(a["id"], well="C1")                                   # TUBE-C1 sits there
    with pytest.raises(ValueError, match="needs both"):
        cat.update(a["id"], rack="")
    assert cat.update(a["id"], rack="", well="")["rack"] is None
    s = cat.create("fresh", rack="RACK-1", well="H12", attributes={"Media": "LB"})
    assert cat.resolve_rack("box 01") == "RACK-1" and cat.resolve_rack("nope") is None
    assert s["planned"] and len(cat.all()) == 5


def test_boxes_folders_and_tubes_without_a_scan(cat):
    box = cat.create_box("Freezer box 9", "/-80/Shelf 2", rows=9, cols=9)
    assert (box["rows"], box["cols"]) == (9, 9) and not box["linked"]
    with pytest.raises(ValueError, match="already exists"):
        cat.create_box("freezer BOX 9")
    assert cat.put_tube(box["barcode"], "I9", "HAND-1")["action"] == "created"
    with pytest.raises(ValueError, match="outside"):
        cat.put_tube(box["barcode"], "A10", "HAND-2")
    with pytest.raises(ValueError, match="already holds"):
        cat.put_tube(box["barcode"], "I9", "HAND-3")
    other = cat.create_box("Other box")
    cat.put_tube(other["barcode"], "C3", "TUBE-A1")
    assert cat.put_tube(box["barcode"], "A1", "TUBE-A1")["action"].startswith("moved from")
    assert cat.by_barcode("TUBE-A1")["rack"] == box["barcode"]
    assert cat.put_tube(box["barcode"], "A1", "TUBE-A1")["action"] == "unchanged"
    # a listed position takes the barcode
    cat.import_table(["Box", "Box Position", "Name"], [["Freezer box 9", "B2", "listed strain"]])
    assert cat.put_tube(box["barcode"], "B2", "HAND-4")["action"] == "attached"
    assert cat.by_barcode("HAND-4")["name"] == "listed strain"
    # folders
    cat.create_folder("/-80/Shelf 3")
    assert "/-80/Shelf 3" in cat.folders() and "/-80" in cat.folders()
    assert [f["name"] for f in cat.browse("/-80")["folders"]] == ["Shelf 2", "Shelf 3"]
    with pytest.raises(ValueError, match="still has boxes"):
        cat.delete_folder("/-80/Shelf 2")
    cat.rename_folder("/-80", "/Freezer A")
    assert cat.rack(box["barcode"])["place"] == "/Freezer A/Shelf 2" and "/Freezer A/Shelf 3" in cat.folders()
    cat.delete_folder("/Freezer A/Shelf 3")
    assert "/Freezer A/Shelf 3" not in cat.folders()
    assert box["barcode"] in [r["barcode"] for r in cat.browse("/Freezer A/Shelf 2")["racks"]]


def test_label_prefers_name_then_organism_and_strain(cat):
    t = cat.create(attributes={"Organism": "E. coli", "Strain": "MG1655"}, barcode="LBL-1")
    assert t["label"] == "E. coli MG1655" and cat.names(["LBL-1"]) == {"LBL-1": "E. coli MG1655"}
    named = cat.create(name="old name", attributes={"Organism": "x"}, barcode="LBL-2")
    assert named["label"] == "old name"
    cat.import_table(["Box", "Box Position", "Organism", "Notes"], [["Notes box", "A1", "B. subtilis", "kanR"]])
    got = [s for s in cat.all() if s["rack_name"] == "Notes box"][0]
    assert got["description"] == "kanR" and got["label"] == "B. subtilis"


def test_agreement_with_the_inventory(cat):
    cat.place_rack("RACK-1", {"A1": "TUBE-A1", "B1": "TUBE-B1", "C1": "TUBE-C1"})
    cat.place_rack("RACK-2", {"A1": "TUBE-Z"})
    a = cat.agreement("RACK-1", {"A1": "TUBE-A1",      # where the inventory says it is
                                 "B1": "TUBE-C1",      # another tube is on record here (and this one is at C1)
                                 "D1": "TUBE-Z",       # known, but in another box
                                 "E1": "TUBE-Q",       # unknown tube, nothing listed here: no entry to disagree with
                                 "C1": "",             # the inventory has a tube here and none was found
                                 "F1": ""})            # nothing listed, nothing found
    assert a == {"A1": "agree", "B1": "differ", "D1": "differ", "E1": "none", "C1": "differ", "F1": "none"}


def test_recorded_lists_the_tube_codes_on_file_for_a_rack(tmp_path):
    from rackreader.catalog import Catalog
    cat = Catalog(tmp_path / "c.db")
    cat.create_box("Box", rows=8, cols=12, barcode="TS1")
    cat.put_tube("TS1", "B3", "1000000001")
    assert cat.recorded("TS1") == {"B3": "1000000001"}
