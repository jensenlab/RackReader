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

    def _row(self, r):
        if r is None:
            return None
        d = dict(r)
        for f in JSON_FIELDS:
            d[f] = json.loads(d[f]) if d.get(f) else ({} if f == "edits" else None)
        return d

    def create(self, dpi, source, state="scanning") -> str:
        sid = uuid.uuid4().hex[:10]
        with self._lock, self._conn() as c:
            c.execute("INSERT INTO scans (id, created, state, dpi, source) VALUES (?,?,?,?,?)", (sid, now(), state, dpi, source))
        return sid

    def update(self, sid, **fields):
        for f in JSON_FIELDS:
            if f in fields and fields[f] is not None:
                fields[f] = json.dumps(fields[f])
        cols = ", ".join(f"{k}=?" for k in fields)
        with self._lock, self._conn() as c:
            c.execute(f"UPDATE scans SET {cols} WHERE id=?", (*fields.values(), sid))

    def get(self, sid):
        with self._conn() as c:
            return self._row(c.execute("SELECT * FROM scans WHERE id=?", (sid,)).fetchone())

    def list(self, limit=50, state=None):
        q, args = "SELECT id, created, state, dpi, source, error, confirmed, confirmed_by, pushed, result FROM scans", []
        if state:
            q, args = q + " WHERE state=?", [state]
        with self._conn() as c:
            rows = c.execute(q + " ORDER BY created DESC LIMIT ?", (*args, limit)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            res = json.loads(d.pop("result")) if d["result"] else {}
            d["box_code"] = res.get("box_code", "")
            d["counts"] = res.get("counts", {})
            out.append(d)
        return out

    def image_path(self, sid, suffix=".png") -> Path:
        return self.images / f"{sid}{suffix}"
