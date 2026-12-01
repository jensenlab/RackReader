import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { CloseIcon } from "./Icons";
import { useAsk } from "./Ask";

// Spreadsheet-style view of every stock: click a cell to edit, click a header to sort, type under a header to filter.
// Column order is the lab's: Box, Position, Tube, Organism, Strain, Notes, Media, Date, then any other column an import brought.
// Organism, Strain, Media and Date are free-form columns (attributes); Notes is the description. The old Name column is not shown.
const LEAD = [
  { key: "box", label: "Box", w: "9%" },
  { key: "well", label: "Position", mono: true, w: "5%" },
  { key: "barcode", label: "Tube", mono: true, w: "7%", short: true },
];
const NAMED = [["Organism", "organism"], ["Strain", "strain"], ["Notes", "description"], ["Media", "media"], ["Date", "date"]];
// other headings an import may carry for the same column
const SAME = { organism: ["organism", "species"], strain: ["strain", "strain id", "strain_id"], media: ["media", "growth media", "growth_media"],
               date: ["date", "date stored", "date_stored", "stored", "date frozen"] };
const attrKey = (s, want) => Object.keys(s.attributes).find((k) => (SAME[want] || [want]).includes(k.toLowerCase()));
const cellValue = (s, key) =>
  key === "box" ? (s.rack ? s.rack_name || s.rack : "")
    : key.startsWith("a:") ? s.attributes[attrKey(s, key.slice(2).toLowerCase()) ?? key.slice(2)] ?? ""
    : key === "barcode" ? s.barcode || "" : s[key] ?? "";
const short = (code) => (code.length > 8 ? "…" + code.slice(-6) : code);

export default function SheetTab({ act, onOpenBox }) {
  const [data, setData] = useState(null);
  const [filters, setFilters] = useState({});
  const [q, setQ] = useState("");
  const [sort, setSort] = useState({ key: "", dir: 1 });
  const [edit, setEdit] = useState(null); // {id, key, text}
  const [error, setError] = useState("");

  const load = useCallback(() => act(api.stocks()).then((r) => r && setData(r)), [act]);
  useEffect(() => { load(); }, [load]);

  const cols = useMemo(() => {
    const used = new Set(Object.values(SAME).flat());
    const named = NAMED.map(([label, k]) => k === "description" ? { key: "description", label, wide: true } : { key: "a:" + label, label, wide: label !== "Date" });
    const rest = (data?.columns || []).filter((c) => !used.has(c.toLowerCase())).map((c) => ({ key: "a:" + c, label: c }));
    return [...LEAD, ...named.slice(0, 3), ...named.slice(3), ...rest];
  }, [data]);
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
    const body = key === "box" ? { box: text } : key.startsWith("a:") ? { attributes: { ...s.attributes, [attrKey(s, key.slice(2).toLowerCase()) ?? key.slice(2)]: text } } : { [key]: text };
    setError("");
    try {
      const res = await api.editStock(id, body);
      if (res) load();
    } catch (e) {
      if (e.message !== "OFFLINE") setError(e.message);
    }
  };
  const add = () => act(api.addStock({ name: "" })).then((r) => r && load());
  const [ask, askDialog] = useAsk();
  const remove = (s) => ask(`Delete ${s.label || s.barcode || "this row"}?`, "Delete").then((yes) => yes && act(api.deleteStock(s.id)).then(load));

  return (
    <div>
      {askDialog}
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
                {cols.map((c) => {
                  const editing = edit && edit.id === s.id && edit.key === c.key;
                  return (
                    <td key={c.key} className={(c.mono ? "mono " : "") + (c.wide ? "wide" : "")} title={String(cellValue(s, c.key))} onClick={() => !editing && c.key !== "barcode" && setEdit({ id: s.id, key: c.key, text: String(cellValue(s, c.key)) })}>
                      {editing
                        ? <input autoFocus value={edit.text} onChange={(e) => setEdit({ ...edit, text: e.target.value })} onBlur={save}
                                 onKeyDown={(e) => { if (e.key === "Enter") save(); if (e.key === "Escape") setEdit(null); }} />
                        : c.key === "barcode" ? (s.barcode ? short(s.barcode) : <span className="muted">planned</span>) : cellValue(s, c.key)}
                    </td>
                  );
                })}
                <td className="nowrap">
                  {s.rack && <button className="link" title="Open this box" onClick={() => onOpenBox(s.rack, s.well)}>open</button>}
                  <button className="link" title="Delete" onClick={() => remove(s)}><CloseIcon size={14} /></button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
