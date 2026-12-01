"""The standalone inventory: what is in each box, and where each box is. Needs no other system.

One table of ``stocks``. A stock is a tube or sample with a ``name``, a ``description`` and any other
columns the lab keeps (strain, media, OD, date stored, ...) as free-form ``attributes``. It may have a
``barcode``, and a position (``rack`` + ``well``). A stock with a position but no barcode is a *planned*
slot (a sheet filled in before the tubes were scanned): scanning the box attaches each tube's barcode
to the slot it sits in. ``racks`` carry an optional name ("Box 01") and a folder-style ``place``
("/Freezer 2/Shelf 3") for browsing.
"""
import csv
import io
import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from .store import now

SCHEMA = """
CREATE TABLE IF NOT EXISTS stocks (id INTEGER PRIMARY KEY AUTOINCREMENT, barcode TEXT, rack TEXT, well TEXT,
    name TEXT NOT NULL DEFAULT '', description TEXT NOT NULL DEFAULT '', attributes TEXT NOT NULL DEFAULT '{}',
    placed_at TEXT, scan_id TEXT, updated TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS stocks_barcode ON stocks (barcode) WHERE barcode IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS stocks_slot ON stocks (rack, well) WHERE rack IS NOT NULL;
CREATE TABLE IF NOT EXISTS racks (barcode TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT '', place TEXT NOT NULL DEFAULT '', updated TEXT);
CREATE TABLE IF NOT EXISTS folders (path TEXT PRIMARY KEY);
"""
ALIASES = {
    "barcode": ("barcode", "scan barcode", "tube barcode", "tube_barcode", "tube", "code", "id"),
    "rack": ("rack_barcode", "rack barcode", "box barcode", "box_barcode", "rack"),
    "rack_name": ("rack_name", "box id", "box_id", "box", "box name", "box_name"),
    "well": ("well", "position", "box position", "box_position"),
    "name": ("name", "culture id", "culture_id", "sample"),
    "description": ("description", "desc", "notes", "note"),
    "place": ("place", "location", "box location"),
}
JUNK_HEADERS = re.compile(r"^(label\d*|column\d+|unnamed.*)$", re.I)
WELL = re.compile(r"^[A-Z]{1,2}\d{1,2}$")
PENDING = "~"  # prefix of the key of a box that has no barcode yet


def clean_place(text: str) -> str:
    parts = [p.strip() for p in (text or "").replace("\\", "/").split("/") if p.strip()]
    return "/" + "/".join(parts) if parts else ""


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat() if v.time() == datetime.min.time() else v.isoformat(timespec="minutes")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip()
    return "" if s in ("---", "--") or s.startswith("#N/A") or s.startswith("#NAME") or s.startswith("#REF") else s


def read_grid(rows, box):
    """A plate-map sheet: a header row 1..n, then rows A, B, ... with the name of what is in each position.
    Returns (header, rows) in the listing form, or None when the sheet has no such grid."""
    for hi, r in enumerate(rows):
        nums = [(i, int(c)) for i, c in enumerate(r) if re.fullmatch(r"\d{1,2}", c or "")]
        run = [(i, n) for k, (i, n) in enumerate(nums) if k == 0 or (i == nums[k - 1][0] + 1 and n == nums[k - 1][1] + 1)]
        if len(run) < 6 or run[0][1] != 1:
            continue
        first = run[0][0]
        out = []
        for row in rows[hi + 1:]:
            lab = row[first - 1].strip().upper() if first >= 1 and first - 1 < len(row) else ""
            if not re.fullmatch(r"[A-Z]", lab):
                if out:
                    break
                continue
            for i, n in run:
                v = row[i].strip() if i < len(row) else ""
                if v:
                    out.append([box, f"{lab}{n}", v])
        if out:
            return ["Box", "Box Position", "Name"], out
    return None


def read_table(data: bytes, filename="", sheet=None, box=""):
    """(header, rows, sheet_used, sheet_names) from an .xlsx or a CSV/TSV file. A sheet may be a listing (one row per tube or
    position) or a plate-map grid; a grid is read as the box ``box`` (default: the sheet's name)."""
    if filename.lower().endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        names = wb.sheetnames
        if sheet and sheet not in names:
            raise ValueError(f"no sheet named {sheet!r}; the file has: {', '.join(names)}")
        order = [sheet] if sheet else sorted(names, key=lambda n: not any(k in n.lower() for k in ("stock", "box list")))
        for n in order:
            rows = [[_text(c) for c in r] for r in wb[n].iter_rows(values_only=True)]
            rows = [r for r in rows if any(r)]
            if rows and _find(rows[0], "barcode"):
                return rows[0], rows[1:], n, names
            grid = read_grid(rows, box.strip() or n.strip())
            if grid:
                return grid[0], grid[1], n, names
            if rows and _find(rows[0], "well"):
                return rows[0], rows[1:], n, names
        raise ValueError("no sheet looks like a box list (a header row with a position or barcode column) or a plate map (columns 1-12, rows A-H)")
    text = data.decode("utf-8-sig", errors="replace").strip()
    dialect = csv.excel_tab if "\t" in text.splitlines()[0] else csv.excel
    rows = [[_text(c) for c in r] for r in csv.reader(io.StringIO(text), dialect)]
    rows = [r for r in rows if any(r)]
    if len(rows) < 2:
        raise ValueError("the file needs a header row and at least one row")
    if not _find(rows[0], "barcode"):
        grid = read_grid(rows, box.strip() or Path(filename).stem or "Box")
        if grid:
            return grid[0], grid[1], "", []
    if not _find(rows[0], "barcode", "well"):
        raise ValueError("no barcode or position column in the header row (e.g. 'Scan Barcode', 'Box Position'), and it is not a plate map")
    return rows[0], rows[1:], "", []


def _find(header, *fields) -> bool:
    low = [h.strip().lower() for h in header]
    return any(a in low for f in fields for a in ALIASES[f])


class Catalog:
    def __init__(self, db_path: Path):
        self.db = Path(db_path)
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript(SCHEMA)
            have = {r[1] for r in c.execute("PRAGMA table_info(racks)")}
            for col in ("rows", "cols"):  # the size of a box (letters down x numbers across); older files lack it
                if col not in have:
                    c.execute(f"ALTER TABLE racks ADD COLUMN {col} INTEGER")

    @contextmanager
    def _conn(self):
        c = sqlite3.connect(self.db, timeout=10)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    @staticmethod
    def _stock(r):
        d = dict(r)
        d["attributes"] = json.loads(d["attributes"] or "{}")
        d["planned"] = bool(d.get("rack")) and not d.get("barcode")
        low = {k.lower(): v for k, v in d["attributes"].items()}
        # what to call a tube in lists and hovers: the old Name column if one was filled in, else organism + strain
        d["label"] = d["name"] or " ".join(x for x in (low.get("organism", ""), low.get("strain", "") or low.get("strain id", "")) if x) or next((v for v in d["attributes"].values() if v), "")
        return d

    _SELECT = """SELECT s.*, r.name AS rack_name, r.place AS rack_place FROM stocks s LEFT JOIN racks r ON r.barcode = s.rack"""

    # ---- stocks
    def get(self, sid):
        with self._conn() as c:
            r = c.execute(self._SELECT + " WHERE s.id=?", (sid,)).fetchone()
        return self._stock(r) if r else None

    def by_barcode(self, barcode):
        with self._conn() as c:
            r = c.execute(self._SELECT + " WHERE s.barcode=?", (barcode.strip(),)).fetchone()
        return self._stock(r) if r else None

    def update(self, sid, name=None, description=None, attributes=None, barcode=None, rack=None, well=None):
        """``rack``/``well`` move the stock ("" takes it out of its box); a position already holding another stock is refused."""
        cur = self.get(sid)
        if cur is None:
            raise KeyError(sid)
        new_rack, new_well = cur["rack"], cur["well"]
        if rack is not None or well is not None:
            new_rack = (rack if rack is not None else cur["rack"]) or None
            new_well = ((well if well is not None else cur["well"]) or "").strip().upper() or None
            if (new_rack is None) != (new_well is None):
                raise ValueError("a position needs both a box and a position like A1")
            if new_well and not WELL.match(new_well):
                raise ValueError(f"{new_well!r} is not a position like A1")
        fields = {"rack": new_rack, "well": new_well, "name": cur["name"] if name is None else name.strip(),
                  "description": cur["description"] if description is None else description.strip(),
                  "attributes": json.dumps(cur["attributes"] if attributes is None else attributes),
                  "barcode": cur["barcode"] if barcode is None else (barcode.strip() or None), "updated": now()}
        try:
            with self._lock, self._conn() as c:
                c.execute("UPDATE stocks SET rack=:rack, well=:well, name=:name, description=:description, attributes=:attributes, barcode=:barcode, updated=:updated WHERE id=:id",
                          {**fields, "id": sid})
        except sqlite3.IntegrityError:
            raise ValueError("that barcode or position already belongs to another stock")
        return self.get(sid)

    def all(self, limit=5000) -> list:
        with self._conn() as c:
            return [self._stock(r) for r in c.execute(self._SELECT + " ORDER BY r.name COLLATE NOCASE, s.rack, s.well, s.id LIMIT ?", (limit,))]

    def resolve_rack(self, text: str):
        """The key of a box given its barcode or name (case-insensitive); None when nothing matches."""
        text = (text or "").strip()
        with self._conn() as c:
            r = c.execute("SELECT barcode FROM racks WHERE barcode=?", (text,)).fetchone() or \
                c.execute("SELECT barcode FROM racks WHERE lower(name)=lower(?) ORDER BY barcode LIKE '~%' LIMIT 1", (text,)).fetchone()
        return r[0] if r else None

    def create(self, name="", description="", attributes=None, barcode=None, rack=None, well=None) -> dict:
        with self._lock, self._conn() as c:
            try:
                cur = c.execute("INSERT INTO stocks (barcode, rack, well, name, description, attributes, updated) VALUES (?,?,?,?,?,?,?)",
                                ((barcode or "").strip() or None, rack or None, (well or "").strip().upper() or None, name.strip(), description.strip(),
                                 json.dumps(attributes or {}), now()))
            except sqlite3.IntegrityError:
                raise ValueError("that barcode or position is already used by another stock")
            sid = cur.lastrowid
        return self.get(sid)

    def delete(self, sid) -> bool:
        with self._lock, self._conn() as c:
            return c.execute("DELETE FROM stocks WHERE id=?", (sid,)).rowcount > 0

    def _racks_by_name(self, c):
        return {r["name"].lower(): r["barcode"] for r in c.execute("SELECT barcode, name FROM racks WHERE name != ''")}

    def import_table(self, header, rows, dry_run=False, default_box="") -> dict:
        """Add or update stocks from a table. Rows are matched by barcode, else by box + position; blank cells never erase."""
        low = [h.strip().lower() for h in header]
        col = {f: next((low.index(a) for a in al if a in low), None) for f, al in ALIASES.items()}
        used = {i for i in col.values() if i is not None}
        extra = [i for i, h in enumerate(header) if i not in used and h.strip() and not JUNK_HEADERS.match(h.strip())]
        out = {"added": 0, "updated": 0, "attached": 0, "racks": 0, "skipped": 0, "errors": [], "dry_run": dry_run}
        with self._conn() as c:
            by_name = self._racks_by_name(c)
            known = {r[0] for r in c.execute("SELECT barcode FROM racks")}
        for r in rows:  # box names given together with a box barcode anywhere in the file resolve rows that only have the name
            rb, rn = (r[col[k]].strip() if col[k] is not None and col[k] < len(r) else "" for k in ("rack", "rack_name"))
            if rb and rn:
                by_name[rn.lower()] = rb
        plan = []
        for n, r in enumerate(rows, start=2):
            g = lambda f: r[col[f]].strip() if col[f] is not None and col[f] < len(r) else ""
            code, rack, rname, well = g("barcode"), g("rack"), g("rack_name"), g("well").upper()
            rname = rname or default_box
            if not rack and rname:
                rack = by_name.get(rname.lower()) or PENDING + rname
            if not code and not well:
                out["skipped"] += 1
                continue
            if well and not WELL.match(well):
                out["errors"].append(f"row {n}: {well!r} is not a position like A1")
                out["skipped"] += 1
                continue
            if well and not rack:
                out["errors"].append(f"row {n}: position {well} needs a box (a box barcode or a box name)")
                out["skipped"] += 1
                continue
            attrs = {header[i].strip().rstrip(":").strip(): r[i].strip() for i in extra if i < len(r) and r[i].strip()}
            if not code and not (g("name") or g("description") or attrs):
                out["skipped"] += 1  # a slot with nothing recorded in it
                continue
            plan.append(dict(n=n, code=code, rack=rack, rname=rname, well=well, name=g("name"), desc=g("description"), place=g("place"), attrs=attrs))
        if dry_run:
            seen = set()
            for p in plan:
                key = ("b", p["code"]) if p["code"] else ("s", p["rack"], p["well"])
                with self._conn() as c:
                    exists = (p["code"] and c.execute("SELECT 1 FROM stocks WHERE barcode=?", (p["code"],)).fetchone()) or \
                             (p["well"] and c.execute("SELECT 1 FROM stocks WHERE rack=? AND well=?", (p["rack"], p["well"])).fetchone())
                out["updated" if exists or key in seen else "added"] += 1
                seen.add(key)
            out["racks"] = len({p["rack"] for p in plan if p["rack"]} - known)
            return self._trim(out)
        with self._lock, self._conn() as c:
            for p in plan:
                try:
                    if p["rack"]:
                        if p["rack"] not in known:
                            out["racks"] += 1
                            known.add(p["rack"])
                        c.execute("INSERT OR IGNORE INTO racks (barcode, updated) VALUES (?,?)", (p["rack"], now()))
                        if p["rname"]:
                            c.execute("UPDATE racks SET name=? WHERE barcode=? AND name=''", (p["rname"], p["rack"]))
                        if p["place"]:
                            c.execute("UPDATE racks SET place=? WHERE barcode=?", (clean_place(p["place"]), p["rack"]))
                    kind = self._upsert(c, p)
                    out[kind] += 1
                except ValueError as e:
                    out["errors"].append(f"row {p['n']}: {e}")
                    out["skipped"] += 1
        return self._trim(out)

    @staticmethod
    def _trim(out, keep=15):
        if len(out["errors"]) > keep:
            out["errors"] = out["errors"][:keep] + [f"... and {len(out['errors']) - keep} more"]
        return out

    def _upsert(self, c, p) -> str:
        A = c.execute("SELECT * FROM stocks WHERE barcode=?", (p["code"],)).fetchone() if p["code"] else None
        B = c.execute("SELECT * FROM stocks WHERE rack=? AND well=?", (p["rack"], p["well"])).fetchone() if p["well"] else None
        kind = "updated"
        if A and B and A["id"] != B["id"]:
            if B["barcode"]:
                raise ValueError(f"{p['rack']} {p['well']} already holds tube {B['barcode']}")
            c.execute("DELETE FROM stocks WHERE id=?", (B["id"],))  # the planned slot is taken over by the tube
            keep_attrs = {**json.loads(B["attributes"] or "{}"), **json.loads(A["attributes"] or "{}")}
            c.execute("UPDATE stocks SET attributes=? WHERE id=?", (json.dumps(keep_attrs), A["id"]))
            B = None
        t = A or B
        if t is None:
            c.execute("INSERT INTO stocks (barcode, rack, well, name, description, attributes, updated) VALUES (?,?,?,?,?,?,?)",
                      (p["code"] or None, p["rack"] or None, p["well"] or None, p["name"], p["desc"], json.dumps(p["attrs"]), now()))
            return "added"
        if p["code"] and not t["barcode"]:
            kind = "attached"
        attrs = {**json.loads(t["attributes"] or "{}"), **p["attrs"]}
        c.execute("""UPDATE stocks SET barcode=?, rack=?, well=?, name=?, description=?, attributes=?, updated=? WHERE id=?""",
                  (p["code"] or t["barcode"], p["rack"] or t["rack"] if p["well"] else t["rack"], p["well"] or t["well"],
                   p["name"] or t["name"], p["desc"] or t["description"], json.dumps(attrs), now(), t["id"]))
        return kind

    def export_csv(self) -> str:
        with self._conn() as c:
            rows = [self._stock(r) for r in c.execute(self._SELECT + " ORDER BY r.name COLLATE NOCASE, s.rack, s.well")]
        keys = sorted({k for r in rows for k in r["attributes"]})
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["rack_barcode", "rack_name", "place", "well", "barcode", "name", "description", *keys])
        for r in rows:
            w.writerow([r["rack"] or "", r["rack_name"] or "", r["rack_place"] or "", r["well"] or "", r["barcode"] or "", r["name"], r["description"],
                        *(r["attributes"].get(k, "") for k in keys)])
        return buf.getvalue()

    # ---- looking things up
    def names(self, codes) -> dict:
        codes = list(codes)
        if not codes:
            return {}
        with self._conn() as c:
            q = ",".join("?" * len(codes))
            found = (self._stock(r) for r in c.execute(self._SELECT + f" WHERE s.barcode IN ({q})", codes))
            return {t["barcode"]: t["label"] for t in found if t["label"]}

    def search(self, q="", limit=100) -> dict:
        """Every word must appear in the barcode, name, description, box name or any other column."""
        words = q.lower().split()
        sql = self._SELECT
        args = []
        if words:
            sql += " WHERE " + " AND ".join("lower(coalesce(s.barcode,'') || ' ' || s.name || ' ' || s.description || ' ' || s.attributes || ' ' || coalesce(r.name,'') || ' ' || coalesce(s.well,'')) LIKE ?" for _ in words)
            args = [f"%{w}%" for w in words]
        sql += " ORDER BY s.name COLLATE NOCASE, s.barcode LIMIT ?"
        with self._conn() as c:
            hits = [self._stock(r) for r in c.execute(sql, (*args, limit))]
        return {"query": q, "count": len(hits), "hits": hits}

    def counts(self) -> dict:
        with self._conn() as c:
            one = lambda s: c.execute(s).fetchone()[0]
            return {"stocks": one("SELECT count(*) FROM stocks"), "racks": one("SELECT count(*) FROM racks"),
                    "in_boxes": one("SELECT count(*) FROM stocks WHERE rack IS NOT NULL"), "planned": one("SELECT count(*) FROM stocks WHERE rack IS NOT NULL AND barcode IS NULL")}

    # ---- racks
    def diff_rack(self, rack: str, wells: dict) -> dict:
        """What confirming a scan of ``rack`` would change (``wells`` = {well: tube code}); nothing is written."""
        label = lambda s: s["label"] if s else ""
        out = {"moved_within": [], "moved_in": [], "returned": [], "attached": [], "new": [], "removed": [], "unchanged": 0}
        with self._conn() as c:
            by_code = {s["barcode"]: s for s in map(self._stock, c.execute(self._SELECT + " WHERE s.barcode IS NOT NULL"))}
            planned = {s["well"]: s for s in map(self._stock, c.execute(self._SELECT + " WHERE s.rack=? AND s.barcode IS NULL", (rack,)))}
        scanned = {code for code in wells.values() if code}
        for well, code in sorted(wells.items(), key=lambda kv: (kv[0][0], int(kv[0][1:]))):
            if not code:
                continue
            t = by_code.get(code)
            row = {"code": code, "name": label(t), "to": well}
            if t and t["rack"] == rack:
                if t["well"] == well:
                    out["unchanged"] += 1
                else:
                    out["moved_within"].append({**row, "from": t["well"]})
            elif t and t["rack"]:
                out["moved_in"].append({**row, "from": t["well"], "from_box": t["rack_name"] or t["rack"]})
            elif t:
                out["returned"].append(row)
            elif well in planned:
                out["attached"].append({**row, "name": label(planned[well])})
            else:
                out["new"].append(row)
        for code, t in by_code.items():
            if t["rack"] == rack and code not in scanned:
                out["removed"].append({"code": code, "name": label(t), "from": t["well"]})
        out["changes"] = sum(len(out[k]) for k in ("moved_within", "moved_in", "returned", "attached", "new", "removed"))
        return out

    def agreement(self, rack: str, wells: dict) -> dict:
        """{well: "agree" | "differ" | "none"}: does what was read in each position match the inventory? "none" means the
        inventory has no entry for that position (nothing listed there, and the tube is not known elsewhere)."""
        with self._conn() as c:
            by_code = {s["barcode"]: s for s in map(self._stock, c.execute(self._SELECT + " WHERE s.barcode IS NOT NULL"))}
            listed = {s["well"]: s for s in map(self._stock, c.execute(self._SELECT + " WHERE s.rack=?", (rack,)))}
        out = {}
        for well, code in wells.items():
            entry = listed.get(well)
            if not code:
                out[well] = "differ" if entry else "none"      # the inventory expects a tube here and none was found
                continue
            t = by_code.get(code)
            if t and t["rack"]:
                out[well] = "agree" if (t["rack"] == rack and t["well"] == well) else "differ"
            elif entry and entry["barcode"] and entry["barcode"] != code:
                out[well] = "differ"                            # a different tube is on record for this position
            elif entry:
                out[well] = "agree"                             # a listed position with no tube yet: this one fills it
            else:
                out[well] = "none"
        return out

    def recorded(self, rack: str) -> dict:
        """{well: tube code} the inventory has on record for ``rack`` (positions with a tube barcode only)."""
        with self._conn() as c:
            return {s["well"]: s["barcode"] for s in map(self._stock, c.execute(self._SELECT + " WHERE s.rack=? AND s.barcode IS NOT NULL", (rack,)))}

    def place_rack(self, rack: str, wells: dict, scan_id="", when=None) -> dict:
        """Record a confirmed scan of ``rack`` (``wells`` = {well: tube code}). A tube is in one place at a time. Tubes the box no longer
        shows are taken out of it (their records stay); a planned slot takes the barcode of the tube found in it."""
        when, res = when or now(), {"attached": 0, "created": 0, "moved": 0, "removed": 0}
        with self._lock, self._conn() as c:
            c.execute("INSERT OR IGNORE INTO racks (barcode, updated) VALUES (?,?)", (rack, when))
            res["removed"] = c.execute("UPDATE stocks SET rack=NULL, well=NULL, placed_at=NULL WHERE rack=? AND barcode IS NOT NULL", (rack,)).rowcount
            for well, code in wells.items():
                if not code:
                    continue
                T = c.execute("SELECT * FROM stocks WHERE barcode=?", (code,)).fetchone()
                P = c.execute("SELECT * FROM stocks WHERE rack=? AND well=?", (rack, well)).fetchone()
                if T and P and T["id"] != P["id"]:  # the tube has its own record: it keeps it, and the planned slot's entries fill its blanks
                    pa = json.loads(P["attributes"] or "{}")
                    c.execute("DELETE FROM stocks WHERE id=?", (P["id"],))
                    c.execute("UPDATE stocks SET name=?, description=?, attributes=? WHERE id=?",
                              (T["name"] or P["name"], T["description"] or P["description"], json.dumps({**pa, **json.loads(T["attributes"] or "{}")}), T["id"]))
                    P = None
                if T:
                    if T["rack"] != rack or T["well"] != well:
                        res["moved"] += 1
                    c.execute("UPDATE stocks SET rack=?, well=?, placed_at=?, scan_id=? WHERE id=?", (rack, well, when, scan_id, T["id"]))
                elif P:
                    c.execute("UPDATE stocks SET barcode=?, placed_at=?, scan_id=?, updated=? WHERE id=?", (code, when, scan_id, when, P["id"]))
                    res["attached"] += 1
                else:
                    c.execute("INSERT INTO stocks (barcode, rack, well, placed_at, scan_id, updated) VALUES (?,?,?,?,?,?)", (code, rack, well, when, scan_id, when))
                    res["created"] += 1
        return res

    def pending(self) -> list:
        """Boxes listed in a spreadsheet that no scanned rack has been linked to yet."""
        with self._conn() as c:
            return [dict(r) for r in c.execute("""SELECT r.barcode, r.name, r.place, (SELECT count(*) FROM stocks s WHERE s.rack = r.barcode) AS stocks
                                                  FROM racks r WHERE r.barcode LIKE ? ORDER BY r.name COLLATE NOCASE""", (PENDING + "%",))]

    def link_rack(self, pending: str, barcode: str):
        """Make a listed box (``~Box 01``) the rack with this barcode: its positions and tubes move to the barcode."""
        barcode = barcode.strip()
        if not pending.startswith(PENDING) or not barcode or barcode.startswith(PENDING):
            raise ValueError("link a listed box to a real rack barcode")
        with self._lock, self._conn() as c:
            src = c.execute("SELECT * FROM racks WHERE barcode=?", (pending,)).fetchone()
            if src is None:
                raise ValueError(f"no listed box {pending[1:]!r}")
            dst = c.execute("SELECT * FROM racks WHERE barcode=?", (barcode,)).fetchone()
            if dst is not None:
                if c.execute("SELECT count(*) FROM stocks WHERE rack=?", (barcode,)).fetchone()[0]:
                    raise ValueError(f"the rack {barcode} already has tubes recorded: choose \"a new box\" or edit it from Boxes")
                c.execute("DELETE FROM racks WHERE barcode=?", (barcode,))
            c.execute("UPDATE racks SET barcode=?, updated=? WHERE barcode=?", (barcode, now(), pending))
            c.execute("UPDATE stocks SET rack=? WHERE rack=?", (barcode, pending))

    def occupancy(self, rack: str) -> dict:
        """{well: what the lists say is there (its name, else a listed value, else the barcode)} for a box."""
        with self._conn() as c:
            return {r["well"]: r["name"] or next(iter(json.loads(r["attributes"] or "{}").values()), "") or r["barcode"] or "listed"
                    for r in c.execute("SELECT well, name, barcode, attributes FROM stocks WHERE rack=?", (rack,))}

    def set_rack(self, barcode, name=None, place=None, rows=None, cols=None):
        with self._lock, self._conn() as c:
            c.execute("INSERT OR IGNORE INTO racks (barcode, updated) VALUES (?,?)", (barcode, now()))
            if name is not None:
                c.execute("UPDATE racks SET name=?, updated=? WHERE barcode=?", (name.strip(), now(), barcode))
            if place is not None:
                c.execute("UPDATE racks SET place=?, updated=? WHERE barcode=?", (clean_place(place), now(), barcode))
            if rows and cols:
                if not (1 <= rows <= 16 and 1 <= cols <= 24):
                    raise ValueError("a box can be at most 16 x 24")
                c.execute("UPDATE racks SET rows=?, cols=?, updated=? WHERE barcode=?", (rows, cols, now(), barcode))

    def create_box(self, name, place="", rows=8, cols=12, barcode="") -> dict:
        """A new, empty box. Without a barcode it waits as a listed box (``~name``) until a rack is scanned for it."""
        name, barcode = name.strip(), barcode.strip()
        if not name:
            raise ValueError("give the box a name")
        if barcode.startswith(PENDING):
            raise ValueError("a box barcode can't start with ~")
        key = barcode or PENDING + name
        with self._lock, self._conn() as c:
            if c.execute("SELECT 1 FROM racks WHERE lower(name)=lower(?) OR barcode=?", (name, key)).fetchone():
                raise ValueError(f"a box named {name!r} (or with that barcode) already exists")
        self.set_rack(key, name, place, rows, cols)
        return self.rack(key)

    def put_tube(self, rack: str, well: str, code: str) -> dict:
        """Put the tube with barcode ``code`` in ``well`` of ``rack`` without a scan (typed, or read by a handheld scanner).
        An unknown tube is created; a known one moves here from wherever it was; a listed position without a barcode gets it."""
        code, well = code.strip(), well.strip().upper()
        if not code or not WELL.match(well):
            raise ValueError("need a tube barcode and a position like A1")
        box = self.rack(rack)
        if box is None:
            raise ValueError("no such box")
        if (ord(well[0]) - 64 > box["rows"]) or int(well[1:]) > box["cols"] or int(well[1:]) < 1:
            raise ValueError(f"{well} is outside this {box['rows']} x {box['cols']} box")
        tube = self.by_barcode(code)
        with self._lock, self._conn() as c:
            slot = c.execute(self._SELECT + " WHERE s.rack=? AND s.well=?", (rack, well)).fetchone()
            slot = self._stock(slot) if slot else None
            if slot and slot["barcode"] == code:
                return {"action": "unchanged", "stock": slot}
            if slot and slot["barcode"]:
                raise ValueError(f"{well} already holds {slot['name'] or slot['barcode']}: take it out first")
            if tube and slot:
                raise ValueError(f"{code} is already recorded as {tube['name'] or 'a tube'}, and {well} is listed as {slot['name'] or 'something else'}: "
                                 "clear one of them first")
            if tube:
                came = tube["rack_name"] or tube["rack"] or ""
                c.execute("UPDATE stocks SET rack=?, well=?, placed_at=?, updated=? WHERE id=?", (rack, well, now(), now(), tube["id"]))
                sid, action = tube["id"], "moved" + (f" from {came}" if came else "")
            elif slot:
                c.execute("UPDATE stocks SET barcode=?, placed_at=?, updated=? WHERE id=?", (code, now(), now(), slot["id"]))
                sid, action = slot["id"], "attached"
            else:
                sid = c.execute("INSERT INTO stocks (barcode, rack, well, attributes, placed_at, updated) VALUES (?,?,?,'{}',?,?)",
                                (code, rack, well, now(), now())).lastrowid
                action = "created"
        return {"action": action, "stock": self.get(sid)}

    # ---- folders: names for shelves and freezers; a box's ``place`` is the path of the folder it sits in
    def folders(self) -> list:
        with self._conn() as c:
            paths = [r[0] for r in c.execute("SELECT path FROM folders")] + [r[0] for r in c.execute("SELECT DISTINCT place FROM racks WHERE place != ''")]
        out = set()
        for p in paths:
            segs = p.split("/")[1:]
            out.update("/" + "/".join(segs[:i]) for i in range(1, len(segs) + 1))
        return sorted(out, key=str.lower)

    def create_folder(self, path):
        path = clean_place(path)
        if not path:
            raise ValueError("give the folder a name")
        with self._lock, self._conn() as c:
            c.execute("INSERT OR IGNORE INTO folders (path) VALUES (?)", (path,))
        return path

    def rename_folder(self, old, new):
        old, new = clean_place(old), clean_place(new)
        if not old or not new:
            raise ValueError("give the folder a name")
        if new == old or new.startswith(old + "/"):
            raise ValueError("a folder can't go inside itself")
        swap = lambda p: new + p[len(old):] if p == old or p.startswith(old + "/") else p
        with self._lock, self._conn() as c:
            for (p,) in c.execute("SELECT DISTINCT place FROM racks").fetchall():
                if swap(p) != p:
                    c.execute("UPDATE racks SET place=? WHERE place=?", (swap(p), p))
            paths = [r[0] for r in c.execute("SELECT path FROM folders")]
            c.execute("DELETE FROM folders")
            c.executemany("INSERT OR IGNORE INTO folders (path) VALUES (?)", [(swap(p),) for p in paths + [old]])
        return new

    def delete_folder(self, path):
        path = clean_place(path)
        with self._lock, self._conn() as c:
            if c.execute("SELECT 1 FROM racks WHERE place=? OR place LIKE ?", (path, path + "/%")).fetchone():
                raise ValueError("the folder still has boxes in it: move them out first")
            c.execute("DELETE FROM folders WHERE path=? OR path LIKE ?", (path, path + "/%"))

    def rack(self, barcode):
        with self._conn() as c:
            r = c.execute("SELECT * FROM racks WHERE barcode=?", (barcode,)).fetchone()
            if r is None:
                return None
            stocks = [self._stock(s) for s in c.execute("SELECT * FROM stocks WHERE rack=?", (barcode,))]
        stocks.sort(key=lambda s: (s["well"][0], int(s["well"][1:])))
        letters = max([ord(s["well"][0]) - 64 for s in stocks] + [r["rows"] or 8])
        numbers = max([int(s["well"][1:]) for s in stocks] + [r["cols"] or 12])
        return {**dict(r), "stocks": stocks, "rows": letters, "cols": numbers, "linked": not barcode.startswith(PENDING)}

    def browse(self, path="") -> dict:
        """A folder view over the boxes' places: ``folders`` are the next path segments below ``path`` with the number of boxes under each."""
        path = clean_place(path)
        base = path.split("/")[1:] if path else []
        with self._conn() as c:
            empty = [r[0] for r in c.execute("SELECT path FROM folders")]
            racks = [dict(r) for r in c.execute("""SELECT r.barcode, r.name, r.place, r.updated, COALESCE(r.rows, 8) AS rows, COALESCE(r.cols, 12) AS cols,
                        (SELECT count(*) FROM stocks s WHERE s.rack = r.barcode) AS stocks,
                        (SELECT count(*) FROM stocks s WHERE s.rack = r.barcode AND s.barcode IS NOT NULL) AS scanned
                        FROM racks r ORDER BY r.name COLLATE NOCASE, r.barcode""")]
        folders, here = {}, []
        for p in empty:  # folders made by hand show up even with nothing in them
            segs = p.split("/")[1:]
            if segs[:len(base)] == base and len(segs) > len(base):
                folders.setdefault(segs[len(base)], 0)
        for r in racks:
            segs = r["place"].split("/")[1:] if r["place"] else []
            if segs[:len(base)] != base:
                continue
            rest = segs[len(base):]
            if rest:
                folders[rest[0]] = folders.get(rest[0], 0) + 1
            else:
                here.append(r)
        return {"path": path or "/", "folders": [{"name": n, "racks": k} for n, k in sorted(folders.items(), key=lambda x: x[0].lower())], "racks": here}
