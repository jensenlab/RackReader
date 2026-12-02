import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from rackreader.api import create_app
from rackreader.calibration import analyze
from rackreader.config import Settings
from rackreader.vision.locate import holder_geometry
from rackreader.scanner.base import Scanner, ScannerStatus

from test_vision import _on_glass, gray


def glass(ang=0, pad=300):
    return _on_glass(gray("thermo_rack_300dpi.png"), ang, pad)


def test_analyze_finds_the_holder_wherever_it_sits():
    for pad in (100, 400):
        g = glass(0, pad)
        r = analyze(g, 300)
        assert r["found"] and r["tilt_deg"] == 0 and not r.get("warning")
        x, y, w, h = (v * 300 for v in r["area"])
        bx0, by0, bx1, by1 = holder_geometry(g, 300, outer=True)["bounds"]
        assert x >= 0 and y >= 0 and x + w <= g.shape[1] and y + h <= g.shape[0]
        # the holder's opening lies inside the proposed area, with about half an inch to spare each side
        assert x <= bx0 and y <= by0 and x + w >= bx1 and y + h >= by1
        assert bx0 - x < 200 and by0 - y < 200 and x + w - bx1 < 200 and y + h - by1 < 200
        assert not r.get('warning')


def test_empty_holder_is_found_too():
    """With no rack in it the holder's opening is as dark as its frame; the frame alone must be enough."""
    g = glass(0, 200).copy()
    x0, y0, x1, y1 = (int(v) for v in holder_geometry(g, 300)["bounds"])
    full = analyze(g, 300)
    g[y0:y1, x0:x1] = 8
    empty = analyze(g, 300)
    assert empty["found"] and empty["area"] == full["area"]


def test_analyze_reports_tilt_and_missing_holder():
    assert analyze(glass(10), 300)["tilt_deg"] == pytest.approx(-10, abs=1)
    assert analyze(np.full((600, 800), 200, np.uint8), 100)["found"] is False


class Recorder(Scanner):
    def __init__(self, image):
        self.image, self.areas = image, []

    def status(self):
        return ScannerStatus(True, name="rec")

    def scan(self, out_dir, name, dpi, area=None):
        self.areas.append(area)
        out_dir.mkdir(parents=True, exist_ok=True)
        p = out_dir / f"{name}.png"
        cv2.imwrite(str(p), self.image)
        return p


def test_calibration_is_stored_and_used_by_later_scans(tmp_path):
    rec = Recorder(glass(0, 200))
    app = create_app(Settings(data_dir=tmp_path, scanner="mock", mock_images="testImages", scan_dpi=300, frontend_dir=tmp_path / "none"), scanner=rec)
    c = TestClient(app)
    ok, png = cv2.imencode(".png", glass(0, 200))
    r = c.post("/api/calibration/upload?dpi=300", files={"file": ("g.png", png.tobytes(), "image/png")}).json()
    area = r["proposal"]["area"]
    assert r["proposal"]["found"] and r["saved"] is None
    assert c.get("/api/calibration/image").status_code == 200
    saved = c.put("/api/calibration", json={"area": area}).json()["saved"]
    assert saved["area"] == area
    c.post("/api/scans")
    for _ in range(100):
        if c.get("/api/scans").json()["items"] and c.get("/api/scans").json()["items"][0]["state"] != "scanning":
            break
        import time; time.sleep(0.2)
    assert rec.areas and tuple(rec.areas[-1]) == tuple(area)
    assert c.delete("/api/calibration").json()["saved"] is None
    assert c.put("/api/calibration", json={"area": [1, 1, 0, 3]}).status_code == 400


def test_dim_cover_around_the_holder_is_not_mistaken_for_it():
    """A dark sheet over the rest of the glass (about gray 40) sits near the holder's own level; the frame is darker still."""
    g = np.full((1170, 850), 40, np.uint8)
    g[600:1100, 120:850] = 18                    # the holder's frame, running off the right edge of the glass
    g[650:1000, 215:630] = 3                     # and its empty opening
    r = analyze(g, 100)
    assert r["found"] and not r.get("warning")
    x, y, w, h = r["area"]
    assert 0.6 < x < 0.8 and 5.4 < y < 5.6 and abs(x + w - 8.5) < 0.01 and r["portrait"] is False
