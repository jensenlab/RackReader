"""HTTP API and the web app. One scan at a time; everything else is read/edit of stored scans."""
import io
import threading
from pathlib import Path

import cv2
import numpy as np
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import review
from .config import Settings
from .inventory import InventoryError, lookup
from .scanner import ScannerError, get_scanner
from .store import Store, now
from .vision import draw_overlay, read_rack
from .vision.pipeline import normalize

MAX_UPLOAD = 60 * 1024 * 1024


class WellEdit(BaseModel):
    code: str | None = None
    empty: bool = False
    clear: bool = False


class RackEdit(BaseModel):
    box_code: str | None = None
    orientation: str | None = None


class Confirm(BaseModel):
    user: str = ""


class Expected(BaseModel):
    text: str


def create_app(settings: Settings | None = None, scanner=None) -> FastAPI:
    settings = settings or Settings()
    store = Store(settings.data_dir)
    scanner = scanner or get_scanner(settings)
    scan_lock = threading.Lock()
    app = FastAPI(title="RackReader")
    app.state.settings, app.state.store, app.state.scanner = settings, store, scanner

    app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.origins.split(",") if o.strip()],
                       allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?", allow_methods=["*"], allow_headers=["*"])

    @app.middleware("http")
    async def private_network(request: Request, call_next):
        # Chrome asks permission before a public https page may reach a service on this computer
        resp = await call_next(request)
        if request.headers.get("access-control-request-private-network"):
            resp.headers["Access-Control-Allow-Private-Network"] = "true"
        return resp

    # ---- helpers
    def record(sid):
        rec = store.get(sid)
        if rec is None:
            raise HTTPException(404, f"no scan {sid}")
        return rec

    def rack_of(rec):
        if not rec["result"]:
            raise HTTPException(409, f"scan is {rec['state']}, not ready for review")
        return review.effective(rec["result"], rec["edits"])

    def view(rec):
        out = {k: rec[k] for k in ("id", "created", "state", "dpi", "source", "error", "confirmed", "confirmed_by", "pushed")}
        if rec["result"]:
            rack = review.effective(rec["result"], rec["edits"])
            out.update(rack=rack, blockers=review.blockers(rack), warnings=rec["result"]["warnings"],
                       lattice=rec["result"]["lattice"])
            if rec["expected"]:
                out["expected"] = rec["expected"]
                out["comparison"] = review.compare(rack, rec["expected"])
        return out

    def process(sid, image_path: Path, dpi):
        try:
            g = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
            if g is None:
                raise ValueError("the image could not be read")
            store.update(sid, state="processing")
            result = read_rack(g, dpi).to_dict()
            store.update(sid, state="review", result=result, image=str(image_path))
        except Exception as e:  # keep the failure with the scan so the operator sees it
            store.update(sid, state="failed", error=f"{type(e).__name__}: {e}")

    def run_scan(sid, dpi):
        try:
            with scan_lock:
                area = tuple(float(v) for v in settings.scan_area.split(",")) if settings.scan_area else None
                path = scanner.scan(store.images, sid, dpi, area)
        except ScannerError as e:
            store.update(sid, state="failed", error=f"{e.kind}: {e.message}")
            return
        except Exception as e:
            store.update(sid, state="failed", error=f"{type(e).__name__}: {e}")
            return
        process(sid, path, dpi)

    # ---- scanner and scans
    @app.get("/api/scanner")
    def scanner_status():
        if scan_lock.locked():
            return {"ready": False, "kind": "scanning", "name": "", "detail": "a scan is in progress"}
        s = scanner.status()
        return {"ready": s.ready, "name": s.name, "kind": s.kind, "detail": s.detail}

    @app.post("/api/scans", status_code=202)
    def start_scan(bg: BackgroundTasks, dpi: int | None = None):
        if scan_lock.locked():
            raise HTTPException(409, "a scan is already running")
        dpi = dpi or settings.scan_dpi
        sid = store.create(dpi, "scanner")
        bg.add_task(run_scan, sid, dpi)
        return {"id": sid, "state": "scanning"}

    @app.post("/api/scans/upload", status_code=202)
    async def upload(file: UploadFile, bg: BackgroundTasks, dpi: int | None = None):
        data = await file.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "image too large")
        arr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
        if arr is None:
            raise HTTPException(400, "not an image file")
        dpi = dpi or settings.scan_dpi
        sid = store.create(dpi, f"upload:{Path(file.filename or 'image').name}", state="processing")
        path = store.image_path(sid)
        cv2.imwrite(str(path), arr)
        bg.add_task(process, sid, path, dpi)
        return {"id": sid, "state": "processing"}

    @app.get("/api/scans")
    def list_scans(limit: int = 50, state: str | None = None):
        return store.list(min(limit, 200), state)

    @app.get("/api/scans/{sid}")
    def get_scan(sid: str):
        return view(record(sid))

    @app.get("/api/scans/{sid}/image")
    def scan_image(sid: str, overlay: bool = False, width: int = 1200):
        rec = record(sid)
        if not rec["image"] or not Path(rec["image"]).exists():
            raise HTTPException(404, "no image yet")
        g = cv2.imread(rec["image"], cv2.IMREAD_GRAYSCALE)
        if overlay and rec["result"]:
            from .vision.pipeline import RackScan, WellResult
            r = rec["result"]
            rack = review.effective(r, rec["edits"])
            scan = RackScan(rack["box_code"], rack["orientation"], r["dpi"], r["work_scale"], r["lattice"],
                            [WellResult(w["well"], w["status"], w["code"], tuple(w["center"])) for w in rack["wells"]])
            img = draw_overlay(g, scan)
        else:
            img = normalize(g, rec["dpi"])
        if img.shape[1] > width:
            img = cv2.resize(img, None, fx=width / img.shape[1], fy=width / img.shape[1], interpolation=cv2.INTER_AREA)
        ok, png = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return Response(png.tobytes(), media_type="image/jpeg")

    @app.get("/api/scans/{sid}/wells/{well}/image")
    def well_image(sid: str, well: str, size: int = 360):
        rec = record(sid)
        rack = rack_of(rec)
        w = next((w for w in rack["wells"] if w["well"] == well.upper()), None)
        if w is None or not rec["image"]:
            raise HTTPException(404, "no such well")
        g = normalize(cv2.imread(rec["image"], cv2.IMREAD_GRAYSCALE), rec["dpi"])
        h = int(0.62 * rec["result"]["lattice"]["pitch"])
        cx, cy = (int(round(v)) for v in w["center"])
        crop = g[max(cy - h, 0):cy + h, max(cx - h, 0):cx + h]
        crop = cv2.resize(crop, (size, size), interpolation=cv2.INTER_CUBIC)
        ok, png = cv2.imencode(".png", crop)
        return Response(png.tobytes(), media_type="image/png")

    # ---- review
    @app.patch("/api/scans/{sid}/wells/{well}")
    def edit_well(sid: str, well: str, body: WellEdit):
        rec = record(sid)
        if rec["state"] == "confirmed":
            raise HTTPException(409, "this rack is already confirmed")
        rack = rack_of(rec)
        w = next((w for w in rack["wells"] if w["well"] == well.upper()), None)
        if w is None:
            raise HTTPException(404, "no such well")
        edits = rec["edits"]
        wells = edits.setdefault("wells", {})
        key = review.node_key(*w["node"])
        if body.clear:
            wells.pop(key, None)
        elif body.empty:
            wells[key] = {"empty": True}
        elif body.code is not None and body.code.strip():
            wells[key] = {"code": body.code.strip()}
        else:
            raise HTTPException(400, "give a code, empty=true, or clear=true")
        store.update(sid, edits=edits)
        return view(record(sid))

    @app.patch("/api/scans/{sid}")
    def edit_rack(sid: str, body: RackEdit):
        rec = record(sid)
        if rec["state"] == "confirmed":
            raise HTTPException(409, "this rack is already confirmed")
        rack_of(rec)
        edits = rec["edits"]
        if body.orientation is not None:
            if body.orientation not in ("normal", "rotated_180"):
                raise HTTPException(400, "orientation must be 'normal' or 'rotated_180'")
            edits["orientation"] = body.orientation
        if body.box_code is not None:
            edits["box_code"] = body.box_code.strip()
        store.update(sid, edits=edits)
        return view(record(sid))

    @app.put("/api/scans/{sid}/expected")
    def set_expected(sid: str, body: Expected):
        rec = record(sid)
        try:
            expected = review.parse_expected(body.text)
        except ValueError as e:
            raise HTTPException(400, f"expected layout: {e}")
        store.update(sid, expected=expected)
        return view(record(sid))

    @app.post("/api/scans/{sid}/confirm")
    def confirm(sid: str, body: Confirm):
        rec = record(sid)
        rack = rack_of(rec)
        problems = review.blockers(rack)
        if problems:
            raise HTTPException(409, {"message": "not ready to confirm", "blockers": problems})
        store.update(sid, state="confirmed", confirmed=now(), confirmed_by=body.user.strip())
        return view(record(sid))

    @app.post("/api/scans/{sid}/reopen")
    def reopen(sid: str):
        rec = record(sid)
        if rec["state"] != "confirmed":
            raise HTTPException(409, "only a confirmed rack can be reopened")
        store.update(sid, state="review", confirmed=None, confirmed_by=None)
        return view(record(sid))

    # ---- export and Inventory
    @app.get("/api/scans/{sid}/export.json")
    def export_json(sid: str):
        rec = record(sid)
        return JSONResponse(review.export_rack(sid, rack_of(rec), rec["dpi"], rec["confirmed"] or "", rec["created"]),
                            headers={"Content-Disposition": f'attachment; filename="rack_{sid}.json"'})

    @app.get("/api/scans/{sid}/export.csv")
    def export_csv(sid: str):
        rec = record(sid)
        text = review.export_csv(sid, rack_of(rec), rec["confirmed"] or "")
        name = (rack_of(rec)["box_code"] or sid).replace("/", "_")
        return Response(text, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="rack_{name}.csv"'})

    @app.get("/api/scans/{sid}/inventory")
    def inventory_lookup(sid: str):
        rack = rack_of(record(sid))
        codes = sorted({w["code"] for w in rack["wells"] if w["code"]} | ({rack["box_code"]} if rack["box_code"] else set()))
        try:
            found = lookup(settings.inventory_url, codes)
        except InventoryError as e:
            raise HTTPException(502, str(e))
        return {"url": settings.inventory_url, "codes": found,
                "unknown": [c for c, v in found.items() if not v["known"]]}

    @app.get("/api/config")
    def config():
        return {"dpi": settings.scan_dpi, "inventory_configured": bool(settings.inventory_url),
                "labware": {"letters": 8, "numbers": 12}}

    # ---- the web app
    if settings.frontend_dir.exists():
        app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="web")
    return app
