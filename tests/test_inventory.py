import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from rackreader import inventory
from rackreader.inventory import InventoryError

# a stand-in for the parts of the CHESSInventory API that are used: ids, barcodes, parents
PLACES = {1: {"name": "Freezer", "parent": None, "bc": None}, 2: {"name": "Rack A", "parent": 1, "bc": "RACK"},
          3: {"name": "tube 3", "parent": 2, "bc": "T3"}, 4: {"name": "tube 4", "parent": 1, "bc": "T4"}}


class Fake(BaseHTTPRequestHandler):
    moves = []

    def _send(self, code, body):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def _auth(self):
        if self.headers.get("Authorization") != "Bearer good":
            self._send(401, {"error": "no"})
            return False
        return True

    def path_of(self, i):
        out = []
        while i:
            out.insert(0, {"id": i, "name": PLACES[i]["name"]})
            i = PLACES[i]["parent"]
        return out

    def do_GET(self):
        if not self._auth():
            return
        u = urllib.parse.urlparse(self.path)
        if u.path == "/api/whoami":
            return self._send(200, {"name": "ben"})
        want = urllib.parse.parse_qs(u.query)["path"][0]
        for i, p in PLACES.items():
            if want == "@" + (p["bc"] or "?"):
                return self._send(200, {"id": i, "path": self.path_of(i)})
        self._send(404, {"error": "no barcode"})

    def do_POST(self):
        if not self._auth():
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        i = int(self.path.split("/")[3])
        if i == 99:
            return self._send(409, {"error": "cannot move that"})
        Fake.moves.append((i, body["to"]))
        PLACES[i]["parent"] = int(body["to"][1:])
        self._send(200, {})

    def log_message(self, *a):
        pass


@pytest.fixture
def server():
    srv = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_plan_and_apply_moves(server):
    plan = inventory.plan_moves(server, "good", "RACK", ["T3", "T4", "NOPE"])
    assert {r["code"]: r["action"] for r in plan["tubes"]} == {"T3": "in_place", "T4": "move", "NOPE": "unknown"}
    assert plan["tubes"][1]["from"] == "/Freezer"
    assert inventory.apply_moves(server, "good", plan) == {"moved": 1, "failed": []}
    assert Fake.moves == [(4, "#2")]
    assert inventory.plan_moves(server, "good", "RACK", ["T4"])["summary"] == {"in_place": 1}


def test_errors(server):
    with pytest.raises(InventoryError, match="refused the token"):
        inventory.whoami(server, "bad")
    with pytest.raises(InventoryError, match="not in CHESSInventory"):
        inventory.plan_moves(server, "good", "MISSING-RACK", ["T3"])
    with pytest.raises(InventoryError, match="no CHESSInventory address"):
        inventory.whoami("", "x")
    r = inventory.apply_moves(server, "good", {"rack": {"id": 2}, "tubes": [{"code": "X", "action": "move", "id": 99}]})
    assert r["moved"] == 0 and "cannot move" in r["failed"][0]["error"]
