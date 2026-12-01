import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { cellValue, dataColumns, shortCode as short } from "../sheet";

// Read-only view of every stock: search, filter and sort freely. Editing happens in a box's List view, where the rows are fixed by position.
const LEAD = [
  { key: "box", label: "Box", w: "9%" },
  { key: "well", label: "Position", mono: true, w: "5%" },
  { key: "barcode", label: "Tube", mono: true, w: "7%", short: true },
];

export default function SheetTab({ act, onOpenBox }) {
  const [data, setData] = useState(null);
  const [filters, setFilters] = useState({});
  const [q, setQ] = useState("");
  const [sort, setSort] = useState({ key: "", dir: 1 });
  const [pick, setPick] = useState(null); // the highlighted cell: {id, key}

  const load = useCallback(() => act(api.stocks()).then((r) => r && setData(r)), [act]);
  useEffect(() => { load(); }, [load]);

  const cols = useMemo(() => [...LEAD, ...dataColumns(data?.columns)], [data]);
  const rows = useMemo(() => {
    if (!data) return [];
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    let r = data.stocks.filter((s) => (!words.length || words.every((w) => cols.some((c) => String(cellValue(s, c.key)).toLowerCase().includes(w))))
      && cols.every((c) => {
      const f = (filters[c.key] || "").trim().toLowerCase();
      return !f || String(cellValue(s, c.key)).toLowerCase().includes(f);
    }));
    if (sort.key) {
      const num = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });
      r = [...r].sort((a, b) => sort.dir * num.compare(String(cellValue(a, sort.key)), String(cellValue(b, sort.key))));
    }
    return r;
  }, [data, cols, filters, sort, q]);

  return (
    <div>
      <div className="bar">
        <label className="grow">Search everything: scan a tube barcode, or type a name, strain, media… (every word must match somewhere)
          <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. coli LB, or scan a tube" />
        </label>
      </div>
      <div className="bar">
        <span className="muted">{data ? `${rows.length} of ${data.stocks.length} stocks. Click a cell to highlight it; double-click to open its box. This view is read-only: to edit, open a box and use its List view.` : "Loading…"}</span>
        <button onClick={() => { setFilters({}); setQ(""); }}>Clear search</button>
      </div>
      <div className="sheetwrap">
        <table className="table sheet">
          <thead>
            <tr>{cols.map((c) => (
              <th key={c.key} style={c.w ? { width: c.w } : undefined} onClick={() => setSort((s) => ({ key: c.key, dir: s.key === c.key ? -s.dir : 1 }))} className="click">
                {c.label}{sort.key === c.key ? (sort.dir > 0 ? " ▲" : " ▼") : ""}
              </th>
            ))}<th /></tr>
            <tr className="filters">{cols.map((c) => (
              <th key={c.key}><input value={filters[c.key] || ""} placeholder="filter" onChange={(e) => setFilters({ ...filters, [c.key]: e.target.value })} /></th>
            ))}<th /></tr>
          </thead>
          <tbody>
            {rows.map((s) => (
              <tr key={s.id}>
                {cols.map((c) => (
                  <td key={c.key} className={(c.mono ? "mono " : "") + (c.wide ? "wide " : "") + (pick?.id === s.id && pick.key === c.key ? "picked" : "")} title={String(cellValue(s, c.key))}
                      onClick={() => setPick({ id: s.id, key: c.key })} onDoubleClick={() => s.rack && onOpenBox(s.rack, s.well)}>
                    {c.key === "barcode" ? (s.barcode ? short(s.barcode) : <span className="muted">planned</span>) : cellValue(s, c.key)}
                  </td>
                ))}
                <td className="nowrap">{s.rack && <button className="link" title="Open this box" onClick={() => onOpenBox(s.rack, s.well)}>open</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
