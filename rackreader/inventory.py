"""Read-only lookups against a running CHESSInventory server.

Only existing, documented read calls are used (``GET /api/resolve``). Writing racks or tube
positions into Inventory needs a design decision on its side (there is no rack-position model in its
roadmap yet), so nothing here changes Inventory's data.
"""
import json
import urllib.error
import urllib.parse
import urllib.request


class InventoryError(Exception):
    pass


def lookup(base_url: str, codes, timeout: float = 5.0) -> dict:
    """{code: {"known": bool, "path": "/Room/Shelf/...", "name": str}} for each barcode."""
    if not base_url:
        raise InventoryError("no CHESSInventory URL is configured (set CHESSINV_URL)")
    out = {}
    for code in codes:
        url = f"{base_url.rstrip('/')}/api/resolve?path={urllib.parse.quote('@' + code, safe='')}"
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                body = json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                out[code] = {"known": False}
                continue
            raise InventoryError(f"CHESSInventory answered {e.code} for {code}")
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise InventoryError(f"cannot reach CHESSInventory at {base_url}: {e}")
        path = body.get("path") or []
        if body.get("id") is None or not path:
            out[code] = {"known": False}
        else:
            out[code] = {"known": True, "name": path[-1].get("name", ""), "path": "/" + "/".join(s.get("name", "") for s in path[:-1]),
                         "id": body["id"]}
    return out
