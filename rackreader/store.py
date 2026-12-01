"""SQLite storage for scans, the operator's corrections to them, and confirmed racks."""
import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
    id TEXT PRIMARY KEY, created TEXT NOT NULL, state TEXT NOT NULL, dpi REAL, source TEXT,
    image TEXT, error TEXT, result TEXT, edits TEXT NOT NULL DEFAULT '{}', expected TEXT,
    confirmed TEXT, confirmed_by TEXT, pushed TEXT
);
CREATE INDEX IF NOT EXISTS scans_created ON scans (created DESC);
"""
JSON_FIELDS = ("result", "edits", "expected")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, data_dir: Path):
        self.dir = Path(data_dir)
        self.images = self.dir / "images"
        self.images.mkdir(parents=True, exist_ok=True)
        self.db = self.dir / "rackreader.db"
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript(SCHEMA)
            have = {r[1] for r in c.execute("PRAGMA table_info(scans)")}
            if "box_code" not in have:
                c.execute("ALTER TABLE scans ADD COLUMN box_code TEXT")  # kept in step by update(); lets the list search and sort in SQL
            for col in ("rejected", "rejected_by", "reject_reason", "rescan_of"):  # a scan the operator threw out and why; the scan a rescan fills
                if col not in have:
                    c.execute(f"ALTER TABLE scans ADD COLUMN {col} TEXT")
            c.execute(self.BOX_CODE + " WHERE box_code IS NULL")

    @contextmanager
    def _conn(self):
        c = sqlite3.connect(self.db, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        try:
            with c:  # commit or roll back
                yield c
        finally:
            c.close()

    BOX_CODE = "UPDATE scans SET box_code = COALESCE(NULLIF(json_extract(edits, '$.box_code'), ''), json_extract(result, '$.box_code'), '')"

    def _row(self, r):
        if r is None:
            return None
        d = dict(r)
        for f in JSON_FIELDS:
            d[f] = json.loads(d[f]) if d.get(f) else ({} if f == "edits" else None)
        return d

    def create(self, dpi, source, state="scanning", rescan_of=None) -> str:
        sid = uuid.uuid4().hex[:10]
        with self._lock, self._conn() as c:
            c.execute("INSERT INTO scans (id, created, state, dpi, source, rescan_of) VALUES (?,?,?,?,?,?)", (sid, now(), state, dpi, source, rescan_of))
        return sid

    def update(self, sid, **fields):
        for f in JSON_FIELDS:
            if f in fields and fields[f] is not None:
                fields[f] = json.dumps(fields[f])
        cols = ", ".join(f"{k}=?" for k in fields)
        with self._lock, self._conn() as c:
            c.execute(f"UPDATE scans SET {cols} WHERE id=?", (*fields.values(), sid))
            if "result" in fields or "edits" in fields:
                c.execute(self.BOX_CODE + " WHERE id=?", (sid,))

    def get(self, sid):
        with self._conn() as c:
            return self._row(c.execute("SELECT * FROM scans WHERE id=?", (sid,)).fetchone())

    def rescans_of(self, sid):
        """The second scans taken to fill the gaps of this one, oldest first."""
        with self._conn() as c:
            return [dict(r) for r in c.execute("SELECT id, created, state, error FROM scans WHERE rescan_of=? ORDER BY created", (sid,))]

    SORTS = {"created": "created", "box_code": "box_code COLLATE NOCASE", "state": "state", "confirmed_by": "confirmed_by COLLATE NOCASE", "reject_reason": "reject_reason COLLATE NOCASE"}

    def list(self, limit=50, state=None, offset=0, q="", sort="created", desc=True):
        """One page of scans plus the total that match (``q``: every word in the rack barcode, state, who confirmed or date)."""
        where, args = [], []
        if state:
            where.append("state=?")
            args.append(state)
        for w in q.lower().split():
            where.append("lower(coalesce(box_code,'') || ' ' || state || ' ' || coalesce(confirmed_by,'') || ' ' || coalesce(reject_reason,'') || ' ' || created) LIKE ?")
            args.append(f"%{w}%")
        cond = (" WHERE " + " AND ".join(where)) if where else ""
        order = self.SORTS.get(sort, "created") + (" DESC" if desc else "") + ", created DESC"
        with self._conn() as c:
            total = c.execute("SELECT count(*) FROM scans" + cond, args).fetchone()[0]
            rows = c.execute("SELECT id, created, state, dpi, source, error, confirmed, confirmed_by, pushed, box_code, rejected, rejected_by, reject_reason, rescan_of, "
                             "(SELECT created FROM scans p WHERE p.id = scans.rescan_of) AS parent_created, "
                             "json_extract(result, '$.counts') AS counts FROM scans" + cond + f" ORDER BY {order} LIMIT ? OFFSET ?",
                             (*args, limit, offset)).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            d["counts"] = json.loads(d["counts"]) if d["counts"] else {}
            d["box_code"] = d["box_code"] or ""
            items.append(d)
        return {"items": items, "total": total}

    def image_path(self, sid, suffix=".png") -> Path:
        return self.images / f"{sid}{suffix}"
