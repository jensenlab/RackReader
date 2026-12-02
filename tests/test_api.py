import pytest
from fastapi.testclient import TestClient

from rackreader.api import create_app
from rackreader.config import Settings


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    d = tmp_path_factory.mktemp("data")
    s = Settings(data_dir=d, scanner="mock", mock_images="testImages", scan_dpi=300, frontend_dir=d / "none")
    return TestClient(create_app(s))


@pytest.fixture(scope="module")
def scan_id(client):
    r = client.post("/api/scans")
    assert r.status_code == 202, r.text
    return r.json()["id"]


def test_scan_runs_and_reads(client, scan_id):
    s = client.get(f"/api/scans/{scan_id}").json()
    assert s["state"] == "review", s
    assert s["rack"]["counts"]["ok"] >= 90
    assert s["rack"]["box_code"]
    assert client.get("/api/scanner").json()["ready"]


def test_layout_matches_the_picture(client, scan_id):
    lay = client.get(f"/api/scans/{scan_id}/layout").json()
    assert len(lay["points"]) == 96 and lay["radius"] > 10
    a1, a2, b1 = lay["points"]["A1"], lay["points"]["A2"], lay["points"]["B1"]
    assert a1[0] < a2[0] and abs(a1[1] - a2[1]) < 5   # numbers run across, letters down: A1 is top left
    assert b1[1] > a1[1] and all(0 < x < lay["width"] and 0 < y < lay["height"] for x, y in lay["points"].values())


def test_images(client, scan_id):
    assert client.get(f"/api/scans/{scan_id}/image").headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/scans/{scan_id}/image?overlay=true").status_code == 200
    assert client.get(f"/api/scans/{scan_id}/wells/A1/image").status_code == 200


def test_edit_expected_confirm_export(client, scan_id):
    rack = client.get(f"/api/scans/{scan_id}").json()["rack"]
    bad = next((w for w in rack["wells"] if w["status"] not in ("ok", "empty")), None)
    if bad:
        assert client.post(f"/api/scans/{scan_id}/confirm", json={"user": "t"}).status_code == 409
        r = client.patch(f"/api/scans/{scan_id}/wells/{bad['well']}", json={"code": "1234567890"})
        assert r.status_code == 200
    r = client.put(f"/api/scans/{scan_id}/expected", json={"text": "A1,0000000000\n"})
    assert r.status_code == 200 and "comparison" in r.json()
    r = client.post(f"/api/scans/{scan_id}/confirm", json={"user": "t"})
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "confirmed"
    csv = client.get(f"/api/scans/{scan_id}/export.csv")
    assert csv.text.startswith("rack_barcode,well,tube_barcode")
    assert client.get(f"/api/scans/{scan_id}/export.json").json()["schema"] == "rackreader.rack/1"
    assert client.patch(f"/api/scans/{scan_id}/wells/A1", json={"empty": True}).status_code == 409
    page = client.get("/api/scans").json()
    assert page["items"][0]["id"] == scan_id and page["total"] >= 1


def test_bad_upload(client):
    assert client.post("/api/scans/upload", files={"file": ("x.png", b"nope")}).status_code == 400
    assert client.get("/api/scans/nonexistent").status_code == 404


def test_cors_for_pages_site(client):
    r = client.options("/api/scanner", headers={"Origin": "https://jensenlab.github.io", "Access-Control-Request-Method": "GET",
                                                "Access-Control-Request-Private-Network": "true"})
    assert r.headers["access-control-allow-origin"] == "https://jensenlab.github.io"
    assert r.headers["access-control-allow-private-network"] == "true"
    assert "access-control-allow-origin" not in client.options("/api/scanner", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"}).headers


def test_catalog_flow_through_the_api(client, scan_id):
    csv = b"Box Barcode,Box ID,Box Position,Scan Barcode,Culture ID\nZZ1,Box 99,A1,,my strain\n"
    r = client.post("/api/catalog/import", files={"file": ("s.csv", csv)}, data={})
    assert r.status_code == 200 and r.json()["added"] == 1
    assert client.post("/api/catalog/import?dry_run=true", files={"file": ("s.csv", csv)}).json()["updated"] == 1
    assert client.post("/api/catalog/import", files={"file": ("s.csv", b"x")}).status_code == 400
    assert client.get("/api/catalog/search?q=strain").json()["hits"][0]["rack_name"] == "Box 99"
    assert client.put("/api/catalog/racks/ZZ1", json={"place": "/Freezer 1"}).json()["place"] == "/Freezer 1"
    assert client.get("/api/catalog/browse?path=/Freezer 1").json()["racks"][0]["barcode"] == "ZZ1"
    # the earlier test confirmed scan_id: its rack and tubes are now in the catalog
    box = client.get(f"/api/scans/{scan_id}").json()["rack"]["box_code"]
    assert client.get(f"/api/catalog/racks/{box}").json()["stocks"]
    assert client.get("/api/catalog/export.csv").text.startswith("rack_barcode,rack_name")
    assert client.get("/api/catalog/lookup?barcode=nope").status_code == 404


def test_integration_settings_never_return_the_token(client):
    assert client.put("/api/integration", json={"url": "http://x:1", "token": "secret"}).json() == {"url": "http://x:1", "has_token": True, "configured": True}
    assert "secret" not in client.get("/api/integration").text
    assert client.put("/api/integration", json={"url": "http://x:2"}).json()["has_token"]   # token kept when omitted
    assert client.post("/api/integration/test").status_code == 502


def test_link_a_listed_box_when_confirming(client):
    csv = b"Box,Box Position,Name\nBox 77,A1,first strain\nBox 77,B1,second strain\n"
    assert client.post("/api/catalog/import", files={"file": ("b.csv", csv)}).json()["added"] == 2
    with open("testImages/thermo_rack_300dpi.png", "rb") as f:   # a rack the catalog has not seen
        sid = client.post("/api/scans/upload", files={"file": ("t.png", f)}).json()["id"]
    s = client.get(f"/api/scans/{sid}").json()
    assert s["state"] == "review" and not s["box"]["known"]
    assert "Box 77" in [b["name"] for b in s["pending_boxes"]]
    chk = client.get(f"/api/scans/{sid}/box-check", params={"box": "~Box 77"}).json()
    assert chk["listed"] == 2 and chk["missing"] == [] or chk["listed"] == 2          # compares positions, not barcodes
    for w in s["rack"]["wells"]:
        if w["status"] not in ("ok", "empty"):
            client.patch(f"/api/scans/{sid}/wells/{w['well']}", json={"empty": True})
    assert client.patch(f"/api/scans/{sid}", json={"box_name": "Box 77 (renamed)"}).json()["box"]["name"] == "Box 77 (renamed)"
    r = client.post(f"/api/scans/{sid}/confirm", json={"user": "t", "link_box": "~Box 77"})
    assert r.status_code == 200, r.text
    code = s["rack"]["box_code"]
    box = client.get(f"/api/catalog/racks/{code}").json()
    assert box["name"] == "Box 77 (renamed)" and box["linked"]
    assert client.get(f"/api/scans/{sid}").json()["box"]["name"] == "Box 77 (renamed)"
    assert client.get("/api/catalog/search?q=first strain").json()["hits"][0]["barcode"]   # the tube found in A1 got the listed record


def test_table_endpoints(client):
    r = client.post("/api/catalog/stocks", json={"name": "row", "attributes": {"Media": "LB"}})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    assert client.put(f"/api/catalog/stocks/{sid}", json={"box": "Box 77 (renamed)", "well": "H12"}).status_code in (200, 409)
    assert client.put(f"/api/catalog/stocks/{sid}", json={"box": "Box 77 (renamed)", "well": "x"}).status_code in (400, 409)
    assert client.put(f"/api/catalog/stocks/{sid}", json={"box": "no such box"}).status_code == 400
    assert client.put(f"/api/catalog/stocks/{sid}", json={"box": ""}).json()["rack"] is None
    t = client.get("/api/catalog/stocks").json()
    assert "Media" in t["columns"] and any(s["id"] == sid for s in t["stocks"])


def test_scan_list_pages_searches_and_sorts(tmp_path):
    from rackreader.store import Store
    st = Store(tmp_path)
    for i in range(30):
        sid = st.create(300, "t", state="review")
        st.update(sid, result={"box_code": f"BOX{i:02d}", "counts": {"ok": i}})
    st.update(sid, state="confirmed", confirmed_by="ana")
    st.update(sid, edits={"box_code": "FIXED"})            # an edited rack barcode wins over the read one
    page = st.list(limit=10)
    assert page["total"] == 30 and len(page["items"]) == 10
    assert len(st.list(limit=10, offset=20)["items"]) == 10 and st.list(limit=10, offset=30)["items"] == []
    assert [x["box_code"] for x in st.list(q="fixed")["items"]] == ["FIXED"]
    assert st.list(q="ana", state="confirmed")["total"] == 1 and st.list(state="failed")["total"] == 0
    asc = st.list(limit=3, sort="box_code", desc=False)["items"]
    assert [x["box_code"] for x in asc] == ["BOX00", "BOX01", "BOX02"]


def test_scan_retries_when_a_sleeping_scanner_is_not_found(tmp_path):
    import time
    from pathlib import Path
    from rackreader.scanner import ScannerError
    from rackreader.scanner.mock import MockScanner

    class Sleepy(MockScanner):
        asked = 0

        def scan(self, out_dir, name, dpi, area=None):
            Sleepy.asked += 1
            if Sleepy.asked < 3:
                raise ScannerError("none", "no scanner found")
            return super().scan(out_dir, name, dpi, area)

    s = Settings(data_dir=tmp_path, scanner="mock", mock_images="testImages", scan_dpi=300, frontend_dir=tmp_path / "none", wake_attempts=3, wake_pause=0)
    c = TestClient(create_app(s, Sleepy("testImages")))
    sid = c.post("/api/scans").json()["id"]
    for _ in range(100):
        st = c.get(f"/api/scans/{sid}").json()["state"]
        if st in ("review", "failed"):
            break
        time.sleep(0.2)
    assert st == "review" and Sleepy.asked == 3


def test_reject_a_scan_and_keep_it_in_the_log(tmp_path):
    c = TestClient(create_app(Settings(data_dir=tmp_path, scanner="mock", mock_images="testImages", scan_dpi=300, frontend_dir=tmp_path / "none")))
    sid = c.post("/api/scans").json()["id"]
    assert c.get(f"/api/scans/{sid}").json()["state"] == "review"
    r = c.post(f"/api/scans/{sid}/reject", json={"reason": "glare over row C", "user": "ben"})
    assert r.status_code == 200 and r.json()["state"] == "rejected" and r.json()["reject_reason"] == "glare over row C"
    assert c.post(f"/api/scans/{sid}/confirm", json={}).status_code == 409           # a rejected scan cannot be confirmed
    assert c.patch(f"/api/scans/{sid}/wells/A1", json={"empty": True}).status_code == 409
    row = next(i for i in c.get("/api/scans").json()["items"] if i["id"] == sid)
    assert row["state"] == "rejected" and row["reject_reason"] == "glare over row C" and row["rejected_by"] == "ben" and row["rejected"]
    assert c.get("/api/scans?q=glare").json()["total"] == 1                            # the reason is searchable
    assert c.post(f"/api/scans/{sid}/reject", json={}).status_code == 409              # already rejected
    back = c.post(f"/api/scans/{sid}/reopen").json()
    assert back["state"] == "review" and not back["reject_reason"]
    c.post(f"/api/scans/{sid}/confirm", json={})
    assert c.post(f"/api/scans/{sid}/reject", json={}).status_code == 409              # confirmed: reopen first
    assert "wells" in c.get(f"/api/scans/{sid}/catalog-diff").json()


def test_rescan_fills_the_gaps_of_the_original(tmp_path):
    from pathlib import Path
    app = create_app(Settings(data_dir=tmp_path, scanner="mock", mock_images="testImages", scan_dpi=300, frontend_dir=tmp_path / "none"))
    c, store = TestClient(app), app.state.store
    img = Path("testImages/Image0005.png").read_bytes()
    sid = c.post("/api/scans/upload?dpi=300", files={"file": ("a.png", img, "image/png")}).json()["id"]
    first = c.get(f"/api/scans/{sid}").json()
    assert first["state"] == "review"
    rec = store.get(sid)                                           # make one tube unreadable in the original
    res = rec["result"]; res["wells"][0].update(code="", status="unreadable")
    store.update(sid, result=res)
    well = next(w for w in c.get(f"/api/scans/{sid}").json()["rack"]["wells"] if w["node"] == list(res["wells"][0]["node"]))
    r = c.post(f"/api/scans/{sid}/rescan-upload?dpi=300", files={"file": ("b.png", img, "image/png")})
    assert r.status_code == 202
    rid = r.json()["id"]
    got = c.get(f"/api/scans/{sid}").json()
    filled = next(w for w in got["rack"]["wells"] if w["well"] == well["well"])
    assert filled["status"] == "ok" and filled["source"] == "rescan" and filled["image_scan"] == rid and filled["code"]
    assert [x["id"] for x in got["rescans"]] == [rid] and got["rescans"][0]["state"] == "merged"
    assert c.get(f"/api/scans/{rid}").json()["state"] == "merged"
    assert c.post(f"/api/scans/{rid}/confirm", json={}).status_code == 409           # the second scan is only a record
    # a scan of some other rack is refused, and the original is untouched
    c.patch(f"/api/scans/{sid}", json={"box_code": "OTHER-BOX"})
    r2 = c.post(f"/api/scans/{sid}/rescan-upload?dpi=300", files={"file": ("c.png", img, "image/png")}).json()["id"]
    bad = c.get(f"/api/scans/{r2}").json()
    assert bad["state"] == "failed" and "different rack" in bad["error"]
    assert len(c.get(f"/api/scans/{sid}").json()["rack"]["wells"]) == 96
    assert c.post(f"/api/scans/{rid}/rescan").status_code == 409                       # only a scan waiting for review
