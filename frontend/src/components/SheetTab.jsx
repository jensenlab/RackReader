import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api";

// Spreadsheet-style view of every stock: click a cell to edit, click a header to sort, type under a header to filter.
const FIXED = [
  { key: "name", label: "Name" },
  { key: "box", label: "Box" },
  { key: "well", label: "Position", mono: true },
  { key: "description", label: "Description" },
];

const cellValue = (s, key) =>
  key === "box" ? (s.rack ? s.rack_name || s.rack : "")
    : key.startsWith("a:") ? s.attributes[key.slice(2)] ?? ""
    : key === "barcode" ? s.barcode || "" : s[key] ?? "";

export default function SheetTab({ act, onOpenBox }) {
  const [data, setData] = useState(null);
  const [filters, setFilters] = useState({});
  const [q, setQ] = useState("");
  const [sort, setSort] = useState({ key: "", dir: 1 });
  const [edit, setEdit] = useState(null); // {id, key, text}
  const [error, setError] = useState("");

  const load = useCallback(() => act(api.stocks()).then((r) => r && setData(r)), [act]);
  useEffect(() => { load(); }, [load]);

  const cols = useMemo(() => [...FIXED, ...(data?.columns || []).map((c) => ({ key: "a:" + c, label: c })), { key: "barcode", label: "Tube barcode", mono: true }], [data]);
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

  const save = async () => {
    if (!edit) return;
    const { id, key, text } = edit;
    setEdit(null);
    const s = data.stocks.find((x) => x.id === id);
    if (String(cellValue(s, key)) === text) return;
    const body = key === "box" ? { box: text } : key.startsWith("a:") ? { attributes: { ...s.attributes, [key.slice(2)]: text } } : { [key]: text };
    setError("");
    try {
      const res = await api.editStock(id, body);
      if (res) load();
    } catch (e) {
      if (e.message !== "OFFLINE") setError(e.message);
    }
  };
  const add = () => act(api.addStock({ name: "New stock" })).then((r) => r && load());
  const remove = (s) => window.confirm(`Delete ${s.name || s.barcode || "this stock"}?`) && act(api.deleteStock(s.id)).then(load);

  return (
    <div>
      <div className="bar">
        <label className="grow">Search everything: scan a tube barcode, or type a name, strain, media… (every word must match somewhere)
          <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. coli LB, or scan a tube" />
        </label>
      </div>
      <div className="bar">
        <span className="muted">{data ? `${rows.length} of ${data.stocks.length} stocks. Click a cell to edit; Enter saves, Esc cancels.` : "Loading…"}</span>
        <button onClick={add}>Add row</button>
        <button onClick={() => { setFilters({}); setQ(""); }}>Clear search</button>
      </div>
      {error && <p className="bad-text">{error}</p>}
      <div className="sheetwrap">
        <table className="table sheet">
          <thead>
            <tr>{cols.map((c) => (
              <th key={c.key} onClick={() => setSort((s) => ({ key: c.key, dir: s.key === c.key ? -s.dir : 1 }))} className="click">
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
                {cols.map((c) => {
                  const editing = edit && edit.id === s.id && edit.key === c.key;
                  return (
                    <td key={c.key} className={c.mono ? "mono" : ""} onClick={() => !editing && c.key !== "barcode" && setEdit({ id: s.id, key: c.key, text: String(cellValue(s, c.key)) })}>
                      {editing
                        ? <input autoFocus value={edit.text} onChange={(e) => setEdit({ ...edit, text: e.target.value })} onBlur={save}
                                 onKeyDown={(e) => { if (e.key === "Enter") save(); if (e.key === "Escape") setEdit(null); }} />
                        : (cellValue(s, c.key) || (c.key === "barcode" ? <span className="muted">planned</span> : ""))}
                    </td>
                  );
                })}
                <td className="nowrap">
                  {s.rack && <button className="link" title="Open this box" onClick={() => onOpenBox(s.rack, s.well)}>open</button>}
                  <button className="link" title="Delete" onClick={() => remove(s)}>✕</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
