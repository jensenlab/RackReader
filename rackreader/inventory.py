"""Optional add-on: keep a CHESSInventory server in step with the racks scanned here.

Uses only calls that server already has: ``GET /api/resolve`` to find a barcode and its current place, and
``POST /api/locations/ID/move`` to put a tube into its rack. Nothing is modelled here: a rack is whatever
container the Inventory server holds under the rack's barcode, and a tube is moved into it. Needs the
server's address and a user token (``chessinv user add NAME`` prints one).
"""
import json
import urllib.error
import urllib.parse
import urllib.request


class InventoryError(Exception):
    pass


def _call(url, token, method, path, body=None, timeout=10.0):
    if not url:
        raise InventoryError("no CHESSInventory address is set")
    req = urllib.request.Request(url.rstrip("/") + path, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, data=data, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            detail = json.load(e)
            detail = detail.get("error") or detail.get("message") or str(detail)
        except Exception:
            detail = e.reason
        if e.code in (401, 403):
            raise InventoryError(f"CHESSInventory refused the token ({e.code}): check the user token")
        err = InventoryError(str(detail))
        err.status = e.code
        raise err
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise InventoryError(f"cannot reach CHESSInventory at {url}: {e}")


def whoami(url, token) -> dict:
    return _call(url, token, "GET", "/api/whoami")


def resolve(url, token, code):
    """{"id", "path": [names outermost first], "parent_id", "parent": name} or None when the barcode is unknown."""
    try:
        r = _call(url, token, "GET", "/api/resolve?path=" + urllib.parse.quote("@" + code, safe=""))
    except InventoryError as e:
        if getattr(e, "status", None) in (404, 400):
            return None
        raise
    segs = r.get("path") or []
    if r.get("id") is None or not segs:
        return None
    parent = segs[-2] if len(segs) > 1 else None
    return {"id": r["id"], "path": [s.get("name", "") for s in segs], "parent_id": parent.get("id") if parent else None,
            "parent": parent.get("name", "") if parent else ""}


def plan_moves(url, token, rack_code, tube_codes) -> dict:
    """What would change: each tube is ``move`` (not in the rack yet), ``in_place`` (already in it) or ``unknown`` (Inventory has no such barcode).
    Fails with InventoryError when the rack itself is not in Inventory."""
    rack = resolve(url, token, rack_code)
    if rack is None:
        raise InventoryError(f"the rack {rack_code} is not in CHESSInventory: add it there first (as a container with that barcode)")
    rows = []
    for code in tube_codes:
        t = resolve(url, token, code)
        if t is None:
            rows.append({"code": code, "action": "unknown"})
        elif t["parent_id"] == rack["id"]:
            rows.append({"code": code, "action": "in_place", "id": t["id"]})
        else:
            rows.append({"code": code, "action": "move", "id": t["id"], "from": "/" + "/".join(t["path"][:-1])})
    summary = {}
    for r in rows:
        summary[r["action"]] = summary.get(r["action"], 0) + 1
    return {"rack": {"code": rack_code, "id": rack["id"], "path": "/" + "/".join(rack["path"])}, "tubes": rows, "summary": summary}


def apply_moves(url, token, plan) -> dict:
    """Do the ``move`` rows of a plan. Failures are recorded per tube and do not stop the rest."""
    done, failed = 0, []
    for r in plan["tubes"]:
        if r["action"] != "move":
            continue
        try:
            _call(url, token, "POST", f"/api/locations/{r['id']}/move", {"to": f"#{plan['rack']['id']}"})
            done += 1
        except InventoryError as e:
            failed.append({"code": r["code"], "error": str(e)})
    return {"moved": done, "failed": failed}
