"""Turn a raw scan plus the operator's corrections into the rack that gets confirmed and exported."""
import csv
import io
import re
from collections import Counter

from .labware import RACK_96, name_well

CSV_COLUMNS = ["rack_barcode", "well", "tube_barcode", "status", "source", "tube_type", "scan_id", "confirmed_at"]
UNRESOLVED = ("suspect", "unreadable")


def node_key(i, j) -> str:
    return f"{i},{j}"


def effective(result: dict, edits: dict) -> dict:
    """The rack as the operator currently sees it. ``edits`` holds ``box_code`` / ``orientation``
    overrides and per-position ``wells`` corrections keyed by lattice node."""
    orientation = edits.get("orientation") or result["orientation"]
    box_code = edits.get("box_code") if edits.get("box_code") is not None else result["box_code"]
    rotated = orientation == "rotated_180"
    patterns = [(t, re.compile(p)) for t, p in RACK_96.code_patterns]
    wells = []
    fills = {}  # node -> [(rescan id, code)] read by a second scan of this rack
    for r in edits.get("rescans", []):
        for k, c in r["wells"].items():
            fills.setdefault(k, []).append((r["id"], c))
    for w in result["wells"]:
        i, j = w["node"]
        e = edits.get("wells", {}).get(node_key(i, j))
        d = {"well": name_well(i, j, RACK_96, rotated), "node": [i, j], "code": w["code"], "status": w["status"],
             "source": "scan", "tube_type": w["tube_type"], "center": w["center"], "variant": w["variant"],
             "scan_code": w["code"], "flags": [f for f in w["flags"] if f != "duplicate"]}
        got = fills.get(node_key(i, j))
        if got and not e:
            codes = sorted({c for _, c in got})
            if len(codes) > 1 or (d["status"] == "ok" and codes != [d["code"]]):
                # the scans do not agree on this tube: show it as uncertain and let the operator decide
                d.update(status="suspect", alt_code=codes[0] if codes[0] != d["code"] else codes[-1])
                d["flags"].append("scans_disagree")
            elif d["status"] in UNRESOLVED or d["status"] == "empty":
                code = codes[0]
                d.update(code=code, status="ok", source="rescan", variant="rescan", image_scan=got[0][0],
                         tube_type=next((t for t, rx in patterns if rx.fullmatch(code)), ""))
        if e:
            if e.get("empty"):
                d.update(code="", status="empty", source="manual", tube_type="")
            elif e.get("code"):
                code = e["code"]
                match = next((t for t, rx in patterns if rx.fullmatch(code)), "")
                d.update(code=code, status="manual", source="manual", tube_type=match)
                if not match:
                    d["flags"].append("unusual_format")
        wells.append(d)
    counts = Counter(w["code"] for w in wells if w["code"])
    for w in wells:
        if w["code"] and counts[w["code"]] > 1:
            w["flags"].append("duplicate")
    wells.sort(key=lambda w: (w["well"][0], int(w["well"][1:])))
    return {"box_code": box_code, "orientation": orientation, "wells": wells,
            "unresolved": [w["well"] for w in wells if w["status"] in UNRESOLVED],
            "counts": dict(Counter(w["status"] for w in wells))}


def merge_rescan(result: dict, edits: dict, other: dict, rescan_id: str) -> dict:
    """Edits for the original scan with the tubes a second scan of the same rack read. Positions are matched by well name, so
    the rack may be loaded the other way round for the second scan. Raises ValueError when the two cannot be matched."""
    box = edits["box_code"] if edits.get("box_code") is not None else result["box_code"]
    if not other["box_code"] or other["box_code"] != box:
        raise ValueError(f"the rescan is of a different rack (box code {other['box_code'] or 'not found'}, expected {box or 'not found'})")
    if (edits.get("orientation") or result["orientation"]) == "unknown" or other["orientation"] == "unknown":
        raise ValueError("the positions cannot be matched: the orientation of one of the scans is unknown")
    node_of = {w["well"]: w["node"] for w in effective(result, {"orientation": edits.get("orientation")} if edits.get("orientation") else {})["wells"]}
    wells = {node_key(*node_of[w["well"]]): w["code"] for w in effective(other, {})["wells"] if w["status"] == "ok" and w["code"]}
    return {**edits, "rescans": [*edits.get("rescans", []), {"id": rescan_id, "wells": wells}]}


def blockers(rack: dict) -> list:
    """Reasons a rack can't be confirmed yet."""
    out = []
    if not rack["box_code"]:
        out.append("no box code: type the rack's barcode")
    if rack["unresolved"]:
        out.append("unresolved wells: " + ", ".join(rack["unresolved"]))
    dup = sorted({w["well"] for w in rack["wells"] if "duplicate" in w["flags"]})
    if dup:
        out.append("the same code appears in more than one well: " + ", ".join(dup))
    return out


def parse_expected(text: str) -> dict:
    """``well,code`` rows (header optional; ``barcode`` / ``tube_barcode`` also accepted) to {well: code}.
    An empty code means the well should be empty."""
    rows = list(csv.reader(io.StringIO(text.strip().replace("\t", ","))))
    if not rows:
        raise ValueError("no rows")
    head = [c.strip().lower() for c in rows[0]]
    if "well" in head:
        wi = head.index("well")
        ci = next((head.index(k) for k in ("code", "barcode", "tube_barcode", "tube") if k in head), None)
        if ci is None:
            raise ValueError("expected a 'code' or 'barcode' column")
        rows = rows[1:]
    else:
        wi, ci = 0, 1
    out = {}
    for r in rows:
        if not r or not r[wi].strip():
            continue
        well = r[wi].strip().upper()
        if not re.fullmatch(r"[A-H]([1-9]|1[0-2])", well):
            raise ValueError(f"not a well name: {r[wi]!r}")
        out[well] = r[ci].strip() if len(r) > ci else ""
    return out


def compare(rack: dict, expected: dict) -> dict:
    """Per-well verdict against an expected layout, plus tubes that are present but in the wrong place."""
    got = {w["well"]: w["code"] for w in rack["wells"]}
    where = {}
    for well, code in got.items():
        if code:
            where.setdefault(code, []).append(well)
    verdict = {}
    for well, want in expected.items():
        have = got.get(well, "")
        if want and have == want:
            verdict[well] = {"result": "match"}
        elif want and have:
            verdict[well] = {"result": "wrong_tube", "expected": want, "found": have, "elsewhere": where.get(want, [])}
        elif want:
            verdict[well] = {"result": "missing", "expected": want, "elsewhere": where.get(want, [])}
        elif have:
            verdict[well] = {"result": "unexpected", "found": have}
        else:
            verdict[well] = {"result": "match"}
    for well, have in got.items():
        if well not in expected and have:
            verdict[well] = {"result": "unexpected", "found": have}
    tally = Counter(v["result"] for v in verdict.values())
    return {"verdict": verdict, "summary": dict(tally), "ok": set(tally) <= {"match"}}


def export_rack(scan_id: str, rack: dict, dpi, confirmed_at: str = "", created: str = "") -> dict:
    """The documented JSON form ('rackreader.rack/1'), what other tools should read."""
    return {
        "schema": "rackreader.rack/1", "scan_id": scan_id, "rack_barcode": rack["box_code"],
        "labware": "rack96", "orientation": rack["orientation"], "dpi": dpi,
        "scanned_at": created, "confirmed_at": confirmed_at,
        "wells": {w["well"]: {"tube_barcode": w["code"], "status": w["status"], "source": w["source"],
                              "tube_type": w["tube_type"]} for w in rack["wells"]},
    }


def export_csv(scan_id: str, rack: dict, confirmed_at: str = "") -> str:
    buf = io.StringIO()
    wr = csv.writer(buf, lineterminator="\n")
    wr.writerow(CSV_COLUMNS)
    for w in rack["wells"]:
        wr.writerow([rack["box_code"], w["well"], w["code"], w["status"], w["source"], w["tube_type"], scan_id, confirmed_at])
    return buf.getvalue()
