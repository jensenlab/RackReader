import pytest
from fastapi.testclient import TestClient

from rackreader.api import create_app
from rackreader.config import Settings


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    d = tmp_path_factory.mktemp("data")
    s = Settings(data_dir=d, scanner="mock", mock_images="testImages", frontend_dir=d / "none")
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
    assert client.get("/api/scans").json()[0]["id"] == scan_id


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
