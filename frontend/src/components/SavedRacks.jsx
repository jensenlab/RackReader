import { useEffect, useState } from "react";
import { api } from "../api";

// What each state means, in the order a rack goes through them.
export const STATES = {
  scanning: ["Scanning", "The flatbed is scanning", "scanning"],
  processing: ["Reading", "Barcodes are being read", "scanning"],
  review: ["Needs review", "Read, waiting for someone to check it and confirm", "suspect"],
  confirmed: ["Confirmed", "Checked and saved to the inventory", "ok"],
  merged: ["Merged", "A rescan that was combined into an earlier scan of the same rack", "empty"],
  rejected: ["Rejected", "Thrown out by the operator; kept in this log, nothing from it was saved to the inventory", "unreadable"],
  failed: ["Failed", "The scan or the read failed; open it to see why", "unreadable"],
};
const PAGE = 15;

export function StateChip({ state }) {
  const [label, why, tone] = STATES[state] || [state, "", ""];
  return <span className={`chip ${tone}`} title={why}>{label}</span>;
}

// Every rack scanned or opened from an image. The server searches, filters, sorts and pages, so thousands of racks stay quick.
export default function SavedRacks({ reloadKey, act, currentId, onOpen }) {
  const [q, setQ] = useState("");
  const [state, setState] = useState("");
  const [sort, setSort] = useState({ key: "created", dir: "desc" });
  const [page, setPage] = useState(0);
  const [data, setData] = useState({ items: [], total: 0 });
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    const t = setTimeout(() => act(api.scans({ q, state, sort: sort.key, dir: sort.dir, limit: PAGE, offset: page * PAGE }))
      .then((r) => { if (r) { setData(r); setLoaded(true); } }), q ? 200 : 0);
    return () => clearTimeout(t);
  }, [q, state, sort, page, reloadKey, act]);

  const pages = Math.max(1, Math.ceil(data.total / PAGE));
  const head = (key, label) => (
    <th className="click" onClick={() => { setSort((s) => ({ key, dir: s.key === key ? (s.dir === "asc" ? "desc" : "asc") : key === "created" ? "desc" : "asc" })); setPage(0); }}>
      {label}{sort.key === key ? (sort.dir === "asc" ? " ▲" : " ▼") : ""}
    </th>
  );
  const filtered = q || state;
  if (loaded && !data.total && !filtered) return <p className="muted">No racks yet. Use “Scan rack” or “Open image…” at the top.</p>;
  return (
    <div>
      <div className="bar">
        <label className="grow">Search<input value={q} placeholder="rack barcode, state, date, who confirmed, rejection reason" onChange={(e) => { setQ(e.target.value); setPage(0); }} /></label>
        <label>State
          <select value={state} onChange={(e) => { setState(e.target.value); setPage(0); }}>
            <option value="">All</option>
            {Object.entries(STATES).map(([k, [l]]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </label>
      </div>
      <table className="list">
        <thead><tr>{head("box_code", "Rack barcode")}{head("state", "State")}{head("created", "Scanned")}{head("confirmed_by", "Confirmed by")}{head("reject_reason", "Rejected: why")}</tr></thead>
        <tbody>
          {data.items.map((s) => (
            <tr key={s.id} className={s.id === currentId ? "cur" : ""} onClick={() => onOpen(s.id)}>
              <td className="mono">{s.box_code || "(no box code)"}</td>
              <td><StateChip state={s.state} /></td>
              <td>{new Date(s.created).toLocaleString()}</td>
              <td>{s.confirmed_by || ""}</td>
              <td title={s.rejected ? `${new Date(s.rejected).toLocaleString()}${s.rejected_by ? " by " + s.rejected_by : ""}` : ""}>{s.reject_reason || (s.state === "rejected" ? "(no reason given)" : "")}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {loaded && data.total === 0 && <p className="muted">No racks match.</p>}
      <div className="bar pager" style={{ visibility: loaded ? "visible" : "hidden" }}>
        <span className="muted">{data.total} rack{data.total === 1 ? "" : "s"}{filtered && " match"}</span>
        <span className="grow" />
        <button disabled={page === 0} onClick={() => setPage(page - 1)}>← Newer</button>
        <span>Page {page + 1} of {pages}</span>
        <button disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Older →</button>
      </div>
    </div>
  );
}
