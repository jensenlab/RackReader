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
