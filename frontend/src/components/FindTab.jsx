import { useEffect, useRef, useState } from "react";
import { api } from "../api";

export default function FindTab({ onOpenBox, act }) {
  const [q, setQ] = useState("");
  const [res, setRes] = useState(null);
  const [sum, setSum] = useState(null);
  const input = useRef();

  useEffect(() => { input.current?.focus(); api.summary().then(setSum).catch(() => {}); }, []);
  useEffect(() => {
    const t = setTimeout(() => act(api.search(q)).then((r) => r && setRes(r)), 200);
    return () => clearTimeout(t);
  }, [q, act]);

  const cols = res ? [...new Set(res.hits.flatMap((h) => Object.keys(h.attributes)))] : [];
  return (
    <div>
      <div className="bar">
        <label className="grow">Find a stock: scan a tube barcode, or type a name, strain, media…
          <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && setQ(e.target.value.trim())}
                 placeholder="e.g. coli LB, or scan a tube" />
        </label>
        {sum && <span className="muted">{sum.stocks} stocks in {sum.racks} boxes</span>}
      </div>
      {sum && sum.stocks === 0 && <p className="muted">Nothing here yet. Import your stock list under Settings, or confirm a scanned rack.</p>}
      {res && res.count > 0 && (
        <table className="table">
          <thead><tr><th>Name</th><th>Box</th><th>Position</th><th>Where</th>{cols.map((c) => <th key={c}>{c}</th>)}<th>Barcode</th></tr></thead>
          <tbody>
            {res.hits.map((h) => (
              <tr key={h.id} className={h.rack ? "click" : ""} onClick={() => h.rack && onOpenBox(h.rack, h.well)}>
                <td>{h.name || <span className="muted">(no name)</span>}{h.description && <small className="block muted">{h.description}</small>}</td>
                <td>{h.rack ? (h.rack_name || h.rack) : <span className="muted">not in a box</span>}</td>
                <td className="mono">{h.well}</td>
                <td>{h.rack_place}</td>
                {cols.map((c) => <td key={c}>{h.attributes[c]}</td>)}
                <td className="mono small">{h.barcode || <span className="muted">planned</span>}{h.planned ? "" : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {res && res.count === 0 && q && <p className="muted">No match for “{q}”.</p>}
    </div>
  );
}
