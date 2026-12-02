"""HTTP API and the web app. One scan at a time; everything else is read/edit of stored scans."""
import time
import json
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
from .calibration import CalibrationFile, DPI as CAL_DPI, analyze
from .config import Settings
from . import inventory
from .catalog import Catalog, read_table
from .inventory import InventoryError
from .scanner import ScannerError, get_scanner
from .store import Store, now
from .vision import draw_overlay, read_rack
from .vision.pipeline import canvas, layout, normalize, render

MAX_UPLOAD = 60 * 1024 * 1024


class WellEdit(BaseModel):
    code: str | None = None
    empty: bool = False
    clear: bool = False


class RackEdit(BaseModel):
    box_code: str | None = None
    orientation: str | None = None
    box_name: str | None = None


class Reject(BaseModel):
    reason: str = ""
    user: str = ""


class Confirm(BaseModel):
    user: str = ""
    link_box: str | None = None  # a box listed in a spreadsheet (its ~key) that this rack is


class Expected(BaseModel):
    text: str


def create_app(settings: Settings | None = None, scanner=None) -> FastAPI:
    settings = settings or Settings()
    store = Store(settings.data_dir)
    catalog = Catalog(store.db)
    scanner = scanner or get_scanner(settings)
    scan_lock = threading.Lock()
    probe_lock, probed = threading.Lock(), [-1e9, None]
    calib_file = CalibrationFile(settings.data_dir / "calibration.json")
    cal = {"state": "idle", "proposal": None, "error": ""}      # the latest calibration scan, not yet accepted
    cal_dir = settings.data_dir / "calibration"
    waking = [False]  # a scan is waiting for a sleeping scanner to answer
    app = FastAPI(title="RackReader")
    app.state.settings, app.state.store, app.state.scanner, app.state.catalog = settings, store, scanner, catalog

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
        out = {k: rec[k] for k in ("id", "created", "state", "dpi", "source", "error", "confirmed", "confirmed_by", "pushed", "rejected", "rejected_by", "reject_reason", "rescan_of")}
        out["rescans"] = store.rescans_of(rec["id"])
        if rec["result"]:
            rack = review.effective(rec["result"], rec["edits"])
            out.update(rack=rack, blockers=review.blockers(rack), warnings=rec["result"]["warnings"],
                       lattice=rec["result"]["lattice"], names=catalog.names(w["code"] for w in rack["wells"] if w["code"]))
            known = catalog.rack(rack["box_code"]) if rack["box_code"] else None
            name = rec["edits"].get("box_name")
            out["box"] = {"known": known is not None, "name": name if name is not None else (known["name"] if known else ""), "listed": len(known["stocks"]) if known else 0}
            if known is None and rec["state"] != "confirmed":
                out["pending_boxes"] = catalog.pending()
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
            merge_into_original(sid, result)
        except Exception as e:  # keep the failure with the scan so the operator sees it
            store.update(sid, state="failed", error=f"{type(e).__name__}: {e}")

    def merge_into_original(sid, result):
        """A rescan fills the unreadable tubes of the scan it was taken for, then is kept only as a record."""
        original_id = store.get(sid)["rescan_of"]
        if not original_id:
            return
        original = store.get(original_id)
        try:
            if original is None or original["state"] != "review" or not original["result"]:
                raise ValueError("the original scan is no longer waiting for review")
            store.update(original_id, edits=review.merge_rescan(original["result"], original["edits"], result, sid))
            store.update(sid, state="merged")
        except ValueError as e:
            store.update(sid, state="failed", error=f"not merged: {e}")

    def scan_waking(area, sid, dpi, out_dir=None):
        """A scanner that went to sleep often does not show up until it has been asked a few times, so when none is found
        try again (each try waits for the device to appear) before giving up."""
        for attempt in range(settings.wake_attempts):
            try:
                return scanner.scan(out_dir or store.images, sid, dpi, area)
            except ScannerError as e:
                retry = e.kind in ("none", "busy") or "could not open" in str(e)  # just-finished or sleeping scanners often refuse a first request
                if not retry or attempt == settings.wake_attempts - 1:
                    raise
                waking[0] = True
                time.sleep(settings.wake_pause)

    def effective_area():
        """What part of the glass to scan: the calibrated area if there is one, else RACKREADER_SCAN_AREA, else all of it."""
        saved = calib_file.load()
        if saved:
            return tuple(saved["area"])
        return tuple(float(v) for v in settings.scan_area.split(",")) if settings.scan_area else None

    def run_scan(sid, dpi):
        try:
            with scan_lock:
                probed[0] = -1e9  # the scanner state changes with a scan
                area = effective_area()
                try:
                    path = scan_waking(area, sid, dpi)
                finally:
                    waking[0] = False
        except ScannerError as e:
            store.update(sid, state="failed", error=f"{e.kind}: {e.message}")
            return
        except Exception as e:
            store.update(sid, state="failed", error=f"{type(e).__name__}: {e}")
            return
        process(sid, path, dpi)

    # ---- calibration: where the holder sits on the glass
    def analyze_image(path, dpi):
        gray = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if gray is None:
            raise ValueError("not an image file")
        cal["proposal"] = analyze(gray, dpi)
        s = 700 / gray.shape[1]
        cv2.imwrite(str(cal_dir / "preview.jpg"), cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_AREA))

    def run_calibration():
        try:
            with scan_lock:
                probed[0] = -1e9
                try:
                    path = scan_waking(None, "calibration", CAL_DPI, cal_dir)
                finally:
                    waking[0] = False
            analyze_image(path, CAL_DPI)
            cal.update(state="done", error="")
        except ScannerError as e:
            cal.update(state="failed", error=f"{e.kind}: {e.message}")
        except Exception as e:
            cal.update(state="failed", error=f"{type(e).__name__}: {e}")

    def calibration_view():
        return {"state": cal["state"], "error": cal["error"], "proposal": cal["proposal"], "saved": calib_file.load(),
                "env_area": settings.scan_area or None, "image": (cal_dir / "preview.jpg").exists()}

    @app.get("/api/calibration")
    def calibration_get():
        return calibration_view()

    @app.get("/api/calibration/image")
    def calibration_image():
        f = cal_dir / "preview.jpg"
        if not f.exists():
            raise HTTPException(404, "no calibration scan yet")
        return FileResponse(f, headers={"Cache-Control": "no-store"})

    @app.post("/api/calibration/scan", status_code=202)
    def calibration_scan(bg: BackgroundTasks):
        if scan_lock.locked() or cal["state"] == "scanning":
            raise HTTPException(409, "the scanner is busy")
        cal_dir.mkdir(parents=True, exist_ok=True)
        cal.update(state="scanning", error="", proposal=None)
        bg.add_task(run_calibration)
        return calibration_view()

    @app.post("/api/calibration/upload")
    async def calibration_upload(file: UploadFile, dpi: int = 100):
        data = await file.read(MAX_UPLOAD + 1)
        arr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE) if len(data) <= MAX_UPLOAD else None
        if arr is None:
            raise HTTPException(400, "not an image file")
        cal_dir.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(cal_dir / "upload.png"), arr)
        analyze_image(cal_dir / "upload.png", max(dpi, 1))
        cal.update(state="done", error="")
        return calibration_view()

    class CalArea(BaseModel):
        area: list[float]

    @app.put("/api/calibration")
    def calibration_set(body: CalArea):
        a = body.area
        p = cal["proposal"] or {}
        if len(a) != 4 or min(a[2], a[3]) <= 0 or min(a[0], a[1]) < 0:
            raise HTTPException(400, "give the area as x, y, width, height in inches")
        calib_file.save({"area": [round(v, 2) for v in a], "tilt_deg": p.get("tilt_deg"), "portrait": p.get("portrait"), "bed": p.get("bed"), "saved": now()})
        return calibration_view()

    @app.delete("/api/calibration")
    def calibration_clear():
        calib_file.clear()
        return calibration_view()

    # ---- scanner and scans
    @app.get("/api/scanner")
    def scanner_status():
        if scan_lock.locked():
            return {"ready": False, "kind": "waking" if waking[0] else "scanning", "name": "", "detail": ""}
        with probe_lock:  # one probe at a time; callers arriving meanwhile reuse its answer
            if time.monotonic() - probed[0] > 5:
                probed[1] = scanner.status()
                probed[0] = time.monotonic()
            s = probed[1]
        return {"ready": s.ready, "name": s.name, "kind": s.kind, "detail": s.detail}

    @app.post("/api/scans", status_code=202)
    def start_scan(bg: BackgroundTasks, dpi: int | None = None):
        if scan_lock.locked():
            raise HTTPException(409, "a scan is already running")
        dpi = dpi or settings.scan_dpi
        sid = store.create(dpi, "scanner")
        bg.add_task(run_scan, sid, dpi)
        return {"id": sid, "state": "scanning"}

    @app.post("/api/scans/{sid}/rescan", status_code=202)
    def rescan(sid: str, bg: BackgroundTasks, dpi: int | None = None):
        """Scan the same rack again; what the new scan reads fills the tubes this one could not."""
        rec = record(sid)
        if rec["state"] != "review" or not rec["result"]:
            raise HTTPException(409, "only a scan waiting for review can be rescanned")
        if scan_lock.locked():
            raise HTTPException(409, "a scan is already running")
        dpi = dpi or int(rec["dpi"] or settings.scan_dpi)
        rid = store.create(dpi, "scanner", rescan_of=sid)
        bg.add_task(run_scan, rid, dpi)
        return {"id": rid, "state": "scanning"}

    @app.post("/api/scans/{sid}/rescan-upload", status_code=202)
    async def rescan_upload(sid: str, file: UploadFile, bg: BackgroundTasks, dpi: int | None = None):
        rec = record(sid)
        if rec["state"] != "review" or not rec["result"]:
            raise HTTPException(409, "only a scan waiting for review can be rescanned")
        data = await file.read(MAX_UPLOAD + 1)
        arr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE) if len(data) <= MAX_UPLOAD else None
        if arr is None:
            raise HTTPException(400, "not an image file")
        dpi = dpi or int(rec["dpi"] or settings.scan_dpi)
        rid = store.create(dpi, f"upload:{Path(file.filename or 'image').name}", state="processing", rescan_of=sid)
        path = store.image_path(rid)
        cv2.imwrite(str(path), arr)
        bg.add_task(process, rid, path, dpi)
        return {"id": rid, "state": "processing"}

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
    def list_scans(limit: int = 50, offset: int = 0, state: str | None = None, q: str = "", sort: str = "created", dir: str = "desc"):
        return store.list(max(1, min(limit, 200)), state or None, max(0, offset), q, sort, dir != "asc")

    @app.get("/api/scans/{sid}")
    def get_scan(sid: str):
        return view(record(sid))

    @app.get("/api/scans/{sid}/image")
    def scan_image(sid: str, overlay: bool = False, width: int = 1200):
        rec = record(sid)
        if not rec["image"] or not Path(rec["image"]).exists():
            raise HTTPException(404, "no image yet")
        g = cv2.imread(rec["image"], cv2.IMREAD_GRAYSCALE)
        if rec["result"]:
            rack = review.effective(rec["result"], rec["edits"])
            img = render(g, rec["result"], rack["wells"], rack["orientation"] == "rotated_180", circles=overlay)
        else:
            img = normalize(g, rec["dpi"])
        if img.shape[1] > width:
            img = cv2.resize(img, None, fx=width / img.shape[1], fy=width / img.shape[1], interpolation=cv2.INTER_AREA)
        ok, png = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return Response(png.tobytes(), media_type="image/jpeg")

    @app.get("/api/scans/{sid}/layout")
    def scan_layout(sid: str):
        """Pixel positions of the wells in the picture, for drawing and clicking them in the browser."""
        rec = record(sid)
        if not rec["result"] or not rec["image"] or not Path(rec["image"]).exists():
            raise HTTPException(404, "not read yet")
        rack = review.effective(rec["result"], rec["edits"])
        return layout(cv2.imread(rec["image"], cv2.IMREAD_GRAYSCALE), rec["result"], rack["wells"], rack["orientation"] == "rotated_180")

    @app.get("/api/scans/{sid}/wells/{well}/image")
    def well_image(sid: str, well: str, size: int = 360):
        rec = record(sid)
        rack = rack_of(rec)
        w = next((w for w in rack["wells"] if w["well"] == well.upper()), None)
        if w is None or not rec["image"]:
            raise HTTPException(404, "no such well")
        g = canvas(cv2.imread(rec["image"], cv2.IMREAD_GRAYSCALE), rec["dpi"], rec["result"].get("turn", 0))
        h = int(0.62 * rec["result"]["lattice"]["pitch"])
        cx, cy = (int(round(v)) for v in w["center"])
        crop = g[max(cy - h, 0):cy + h, max(cx - h, 0):cx + h]
        crop = cv2.resize(crop, (size, size), interpolation=cv2.INTER_CUBIC)
        if rack["orientation"] == "rotated_180":
            crop = cv2.rotate(crop, cv2.ROTATE_180)  # same way up as the picture of the box
        ok, png = cv2.imencode(".png", crop)
        return Response(png.tobytes(), media_type="image/png")

    # ---- review
    @app.patch("/api/scans/{sid}/wells/{well}")
    def edit_well(sid: str, well: str, body: WellEdit):
        rec = record(sid)
        if rec["state"] in ("confirmed", "rejected", "merged"):
            raise HTTPException(409, f"this rack is already {rec['state']}")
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
        if rec["state"] in ("confirmed", "rejected", "merged"):
            raise HTTPException(409, f"this rack is already {rec['state']}")
        rack_of(rec)
        edits = rec["edits"]
        if body.orientation is not None:
            if body.orientation not in ("normal", "rotated_180"):
                raise HTTPException(400, "orientation must be 'normal' or 'rotated_180'")
            edits["orientation"] = body.orientation
        if body.box_code is not None:
            edits["box_code"] = body.box_code.strip()
        if body.box_name is not None:
            edits["box_name"] = body.box_name.strip()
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
        if rec["state"] in ("rejected", "merged"):
            raise HTTPException(409, f"this scan is {rec['state']}; it cannot be confirmed" if rec["state"] == "merged" else "this scan was rejected; restore it before confirming")
        rack = rack_of(rec)
        problems = review.blockers(rack)
        if problems:
            raise HTTPException(409, {"message": "not ready to confirm", "blockers": problems})
        if body.link_box:
            try:
                catalog.link_rack(body.link_box, rack["box_code"])
            except ValueError as e:
                raise HTTPException(409, str(e))
        if rec["edits"].get("box_name") is not None:
            catalog.set_rack(rack["box_code"], name=rec["edits"]["box_name"])
        store.update(sid, state="confirmed", confirmed=now(), confirmed_by=body.user.strip())
        placed = catalog.place_rack(rack["box_code"], {w["well"]: w["code"] for w in rack["wells"]}, sid)
        return {**view(record(sid)), "catalog": placed}

    @app.get("/api/scans/{sid}/box-check")
    def box_check(sid: str, box: str = ""):
        """Compare the scanned rack with a box from a spreadsheet: which positions the list says are filled and which tubes were found."""
        rack = rack_of(record(sid))
        listed = catalog.occupancy(box or rack["box_code"])
        found = {w["well"] for w in rack["wells"] if w["code"]}
        return {"names": listed, "listed": len(listed), "found": len(found),
                "missing": sorted(set(listed) - found, key=lambda w: (w[0], int(w[1:]))),
                "unlisted": sorted(found - set(listed), key=lambda w: (w[0], int(w[1:])))}

    @app.get("/api/scans/{sid}/catalog-diff")
    def catalog_diff(sid: str, box: str = ""):
        """How the inventory would change if this scan were confirmed (tubes moved, new, or gone from the box)."""
        rack = rack_of(record(sid))
        code = box or rack["box_code"]
        wells = {w["well"]: w["code"] for w in rack["wells"]}
        return {**catalog.diff_rack(code, wells), "wells": catalog.agreement(code, wells), "recorded": catalog.recorded(code)}

    @app.post("/api/scans/{sid}/reopen")
    def reopen(sid: str):
        rec = record(sid)
        if rec["state"] not in ("confirmed", "rejected"):
            raise HTTPException(409, "only a confirmed or rejected rack can be reopened")
        store.update(sid, state="review", confirmed=None, confirmed_by=None, rejected=None, rejected_by=None, reject_reason=None)
        return view(record(sid))

    @app.post("/api/scans/{sid}/reject")
    def reject(sid: str, body: Reject):
        """Throw a whole scan out (bad placement, glare, wrong rack). It stays in the saved-rack log with the reason; nothing reaches the inventory."""
        rec = record(sid)
        if rec["state"] not in ("review", "failed"):
            raise HTTPException(409, "only a scan waiting for review (or one that failed) can be rejected" if rec["state"] != "confirmed"
                                else "this rack is confirmed; reopen it first")
        store.update(sid, state="rejected", rejected=now(), rejected_by=body.user.strip(), reject_reason=body.reason.strip())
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

    # ---- standalone inventory (names, descriptions, where each box is)
    class StockEdit(BaseModel):
        name: str | None = None
        description: str | None = None
        attributes: dict | None = None
        barcode: str | None = None
        box: str | None = None   # a box name or barcode; "" takes the stock out of its box
        well: str | None = None

    def resolve_box(text):
        if text is None:
            return None
        if not text.strip():
            return ""
        key = catalog.resolve_rack(text)
        if key is None:
            raise HTTPException(400, f"no box named or numbered {text!r}")
        return key

    class RackInfo(BaseModel):
        name: str | None = None
        place: str | None = None
        rows: int | None = None
        cols: int | None = None

    class NewBox(BaseModel):
        name: str
        place: str = ""
        rows: int = 8
        cols: int = 12
        barcode: str = ""

    class TubeIn(BaseModel):
        well: str
        barcode: str

    class FolderBody(BaseModel):
        path: str
        new_path: str | None = None

    @app.post("/api/catalog/import")
    async def catalog_import(file: UploadFile, dry_run: bool = False, sheet: str | None = None, box: str = ""):
        data = await file.read(MAX_UPLOAD + 1)
        try:
            header, rows, used, sheets = read_table(data, file.filename or "", sheet, box)
            result = catalog.import_table(header, rows, dry_run, default_box=box.strip())
        except ValueError as e:
            raise HTTPException(400, str(e))
        return {**result, "sheet": used, "sheets": sheets}

    @app.get("/api/catalog/summary")
    def catalog_summary():
        return catalog.counts()

    @app.get("/api/catalog/search")
    def catalog_search(q: str = "", limit: int = 100):
        return catalog.search(q, min(limit, 500))

    @app.get("/api/catalog/lookup")
    def catalog_lookup(barcode: str):
        s = catalog.by_barcode(barcode)
        if s is None:
            raise HTTPException(404, f"no stock with barcode {barcode}")
        return s

    @app.put("/api/catalog/stocks/{sid}")
    def catalog_edit(sid: int, body: StockEdit):
        try:
            return catalog.update(sid, body.name, body.description, body.attributes, body.barcode, resolve_box(body.box), body.well)
        except KeyError:
            raise HTTPException(404, "no such stock")
        except ValueError as e:
            raise HTTPException(409, str(e))

    @app.get("/api/catalog/stocks")
    def catalog_stocks(limit: int = 5000):
        rows = catalog.all(min(limit, 20000))
        return {"stocks": rows, "columns": sorted({k for r in rows for k in r["attributes"]})}

    @app.post("/api/catalog/stocks", status_code=201)
    def catalog_create(body: StockEdit):
        try:
            return catalog.create(body.name or "", body.description or "", body.attributes, body.barcode, resolve_box(body.box) or None, body.well)
        except ValueError as e:
            raise HTTPException(409, str(e))

    @app.delete("/api/catalog/stocks/{sid}")
    def catalog_delete(sid: int):
        if not catalog.delete(sid):
            raise HTTPException(404, "no such stock")
        return {"deleted": sid}

    @app.get("/api/catalog/browse")
    def catalog_browse(path: str = ""):
        return catalog.browse(path)

    @app.get("/api/catalog/racks/{barcode}")
    def catalog_rack(barcode: str):
        r = catalog.rack(barcode)
        if r is None:
            raise HTTPException(404, "no such box")
        return r

    @app.put("/api/catalog/racks/{barcode}")
    def catalog_rack_edit(barcode: str, body: RackInfo):
        try:
            catalog.set_rack(barcode, body.name, body.place, body.rows, body.cols)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return catalog.rack(barcode)

    @app.post("/api/catalog/boxes", status_code=201)
    def catalog_new_box(body: NewBox):
        try:
            return catalog.create_box(body.name, body.place, body.rows, body.cols, body.barcode)
        except ValueError as e:
            raise HTTPException(409, str(e))

    @app.post("/api/catalog/racks/{barcode}/tube")
    def catalog_put_tube(barcode: str, body: TubeIn):
        """Put a tube in a position by typing or handheld-scanning its barcode (no flatbed scan)."""
        try:
            return catalog.put_tube(barcode, body.well, body.barcode)
        except ValueError as e:
            raise HTTPException(409, str(e))

    @app.get("/api/catalog/folders")
    def catalog_folders():
        return {"folders": catalog.folders()}

    @app.post("/api/catalog/folders", status_code=201)
    def catalog_new_folder(body: FolderBody):
        try:
            return {"path": catalog.create_folder(body.path)}
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.put("/api/catalog/folders")
    def catalog_rename_folder(body: FolderBody):
        try:
            return {"path": catalog.rename_folder(body.path, body.new_path or "")}
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.delete("/api/catalog/folders")
    def catalog_delete_folder(path: str):
        try:
            catalog.delete_folder(path)
        except ValueError as e:
            raise HTTPException(409, str(e))
        return {"ok": True}

    @app.get("/api/catalog/export.csv")
    def catalog_export():
        return Response(catalog.export_csv(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="inventory.csv"'})

    # ---- add-on: CHESSInventory (moves tubes into their rack on that server)
    conf_path = settings.data_dir / "integration.json"

    def inv_conf():
        saved = {}
        if conf_path.exists():
            try:
                saved = json.loads(conf_path.read_text())
            except ValueError:
                pass
        return saved.get("url", settings.inventory_url), saved.get("token", settings.inventory_token)

    class InvConf(BaseModel):
        url: str = ""
        token: str | None = None  # omitted: keep the saved token

    @app.get("/api/integration")
    def integration_get():
        url, token = inv_conf()
        return {"url": url, "has_token": bool(token), "configured": bool(url and token)}

    @app.put("/api/integration")
    def integration_set(body: InvConf):
        url, token = inv_conf()
        conf_path.write_text(json.dumps({"url": body.url.strip(), "token": token if body.token is None else body.token.strip()}))
        try:
            conf_path.chmod(0o600)
        except OSError:
            pass
        return integration_get()

    @app.post("/api/integration/test")
    def integration_test():
        url, token = inv_conf()
        try:
            who = inventory.whoami(url, token)
        except InventoryError as e:
            raise HTTPException(502, str(e))
        return {"ok": True, "user": who}

    def inv_plan(sid):
        rec = record(sid)
        rack = rack_of(rec)
        if rec["state"] != "confirmed":
            raise HTTPException(409, "confirm the rack first")
        url, token = inv_conf()
        try:
            return rec, inventory.plan_moves(url, token, rack["box_code"], [w["code"] for w in rack["wells"] if w["code"]]), (url, token)
        except InventoryError as e:
            raise HTTPException(502, str(e))

    @app.get("/api/scans/{sid}/inventory")
    def inventory_preview(sid: str):
        return inv_plan(sid)[1]

    @app.post("/api/scans/{sid}/inventory")
    def inventory_apply(sid: str):
        rec, plan, (url, token) = inv_plan(sid)
        result = apply_moves_safe(url, token, plan)
        if not result["failed"]:
            store.update(sid, pushed=now())
        return {"plan": plan, **result}

    def apply_moves_safe(url, token, plan):
        try:
            return inventory.apply_moves(url, token, plan)
        except InventoryError as e:
            raise HTTPException(502, str(e))

    @app.get("/api/config")
    def config():
        url, token = inv_conf()
        return {"dpi": settings.scan_dpi, "inventory_configured": bool(url and token), "labware": {"letters": 8, "numbers": 12}}

    # ---- the web app
    if settings.frontend_dir.exists():
        app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="web")
    return app
