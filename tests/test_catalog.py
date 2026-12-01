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
    assert cat.counts() == {"stocks": 3, "racks": 1, "in_boxes": 3, "planned": 1}   # Box 09 has no barcode: skipped, reported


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
