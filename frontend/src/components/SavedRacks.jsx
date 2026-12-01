import { useMemo, useState } from "react";

// What each state means, in the order a rack goes through them.
export const STATES = {
  scanning: ["Scanning", "The flatbed is scanning", "scanning"],
  processing: ["Reading", "Barcodes are being read", "scanning"],
  review: ["Needs review", "Read, waiting for someone to check it and confirm", "suspect"],
  confirmed: ["Confirmed", "Checked and saved to the inventory", "ok"],
  failed: ["Failed", "The scan or the read failed; open it to see why", "unreadable"],
};
const PAGE = 15;
const stateLabel = (s) => STATES[s]?.[0] || s;

export function StateChip({ state }) {
  const [label, why, tone] = STATES[state] || [state, "", ""];
  return <span className={`chip ${tone}`} title={why}>{label}</span>;
}

// Every rack scanned or opened from an image. Search, filter by state, sort by any column, and page through.
export default function SavedRacks({ scans, currentId, onOpen }) {
  const [q, setQ] = useState("");
  const [state, setState] = useState("");
  const [sort, setSort] = useState({ key: "created", dir: -1 });
  const [page, setPage] = useState(0);

  const rows = useMemo(() => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const val = (s, k) => (k === "box_code" ? s.box_code || "" : k === "state" ? stateLabel(s.state) : s.created);
    const r = scans.filter((s) => (!state || s.state === state)
      && words.every((w) => `${s.box_code || ""} ${stateLabel(s.state)} ${new Date(s.created).toLocaleString()} ${s.confirmed_by || ""}`.toLowerCase().includes(w)));
    return r.sort((a, b) => sort.dir * String(val(a, sort.key)).localeCompare(String(val(b, sort.key)), undefined, { numeric: true }));
  }, [scans, q, state, sort]);

  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  const at = Math.min(page, pages - 1);
  const head = (key, label) => (
    <th className="click" onClick={() => { setSort((s) => ({ key, dir: s.key === key ? -s.dir : key === "created" ? -1 : 1 })); setPage(0); }}>
      {label}{sort.key === key ? (sort.dir > 0 ? " ▲" : " ▼") : ""}
    </th>
  );
  if (!scans.length) return <p className="muted">No racks yet. Use “Scan rack” or “Open image…” at the top.</p>;
  return (
    <div>
      <div className="bar">
        <label className="grow">Search<input value={q} placeholder="rack barcode, state, date, who confirmed" onChange={(e) => { setQ(e.target.value); setPage(0); }} /></label>
        <label>State
          <select value={state} onChange={(e) => { setState(e.target.value); setPage(0); }}>
            <option value="">All</option>
            {Object.entries(STATES).map(([k, [l]]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </label>
      </div>
      <table className="list">
        <thead><tr>{head("box_code", "Rack barcode")}{head("state", "State")}{head("created", "Scanned")}<th>Confirmed by</th></tr></thead>
        <tbody>
          {rows.slice(at * PAGE, (at + 1) * PAGE).map((s) => (
            <tr key={s.id} className={s.id === currentId ? "cur" : ""} onClick={() => onOpen(s.id)}>
              <td className="mono">{s.box_code || "(no box code)"}</td>
              <td><StateChip state={s.state} /></td>
              <td>{new Date(s.created).toLocaleString()}</td>
              <td>{s.confirmed_by || ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <p className="muted">No racks match.</p>}
      <div className="bar pager">
        <span className="muted">{rows.length} rack{rows.length === 1 ? "" : "s"}{rows.length !== scans.length && ` of ${scans.length}`}</span>
        <span className="grow" />
        <button disabled={at === 0} onClick={() => setPage(at - 1)}>← Newer</button>
        <span>Page {at + 1} of {pages}</span>
        <button disabled={at >= pages - 1} onClick={() => setPage(at + 1)}>Older →</button>
      </div>
    </div>
  );
}
