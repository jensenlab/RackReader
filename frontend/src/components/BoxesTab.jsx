import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import WellGrid from "./WellGrid";
import ImportPanel from "./ImportPanel";

export default function BoxesTab({ open, setOpen, act }) {
  const [path, setPath] = useState("/");
  const [dir, setDir] = useState(null);
  const [importing, setImporting] = useState(false);
  const load = useCallback(() => act(api.browse(path)).then((d) => d && setDir(d)), [path, act]);
  useEffect(() => { load(); }, [load, open]);

  const segs = path.split("/").filter(Boolean);
  if (open) return <BoxView code={open.code} focus={open.well} onBack={() => setOpen(null)} act={act} onChanged={load} />;
  return (
    <div>
      <div className="bar"><button className="primary" onClick={() => setImporting(!importing)}>{importing ? "Close" : "Add organisms / new box…"}</button></div>
      {importing && <div className="side narrow"><ImportPanel act={act} compact onDone={() => load()} /></div>}
      <nav className="crumbs">
        <button onClick={() => setPath("/")}>All boxes</button>
        {segs.map((s, i) => <button key={i} onClick={() => setPath("/" + segs.slice(0, i + 1).join("/"))}>/ {s}</button>)}
      </nav>
      {dir && dir.folders.length === 0 && dir.racks.length === 0 && <p className="muted">No boxes here. Boxes appear when you import a stock list or confirm a scan.</p>}
      <ul className="tiles">
        {dir?.folders.map((f) => (
          <li key={f.name} onClick={() => setPath((path === "/" ? "" : path) + "/" + f.name)}>
            <span className="ico">📁</span><b>{f.name}</b><small>{f.racks} box{f.racks === 1 ? "" : "es"}</small>
          </li>
        ))}
        {dir?.racks.map((r) => (
          <li key={r.barcode} onClick={() => setOpen({ code: r.barcode })}>
            <span className="ico">🧊</span><b>{r.name || r.barcode}</b><small>{r.stocks} positions{r.barcode.startsWith("~") ? " · not scanned yet" : ` · ${r.scanned} tubes scanned`}</small>
          </li>
        ))}
      </ul>
    </div>
  );
}

function BoxView({ code, focus, onBack, act, onChanged }) {
  const [box, setBox] = useState(null);
  const [sel, setSel] = useState(focus || "");
  const [name, setName] = useState("");
  const [place, setPlace] = useState("");
  const load = useCallback(() => act(api.box(code)).then((b) => { if (b) { setBox(b); setName(b.name); setPlace(b.place); } }), [code, act]);
  useEffect(() => { load(); }, [load]);
  if (!box) return <p className="muted">Loading…</p>;

  const at = Object.fromEntries(box.stocks.map((s) => [s.well, s]));
  const save = (body) => act(api.editBox(code, body)).then((b) => { if (b) { setBox(b); onChanged(); } });
  const stock = at[sel];
  return (
    <div>
      <nav className="crumbs"><button onClick={onBack}>← All boxes</button></nav>
      <div className="bar">
        <label>Box name<input value={name} onChange={(e) => setName(e.target.value)} onBlur={() => name !== box.name && save({ name })} /></label>
        <label>Where it is kept (folders, like /Freezer 2/Shelf 3)<input value={place} onChange={(e) => setPlace(e.target.value)} onBlur={() => place !== box.place && save({ place })} /></label>
        <small className="muted mono">{box.linked ? box.barcode : "Listed in a spreadsheet: no rack has been scanned for it yet"}</small>
      </div>
      <div className="rackcols boxcols">
        <div className="wells">
          <WellGrid letters={box.rows} numbers={box.cols} sel={sel} onSelect={setSel} cell={(well) => {
            const s = at[well];
            return { cls: s ? (s.barcode ? "ok" : "suspect") : "empty", title: s ? s.name || s.barcode : "empty", text: s ? (s.name || s.barcode || "").slice(0, 6) : "·" };
          }} />
        </div>
        <div className="side">
          <div className="legend"><span className="chip ok">tube scanned</span><span className="chip suspect">listed, not scanned</span><span className="chip">empty</span></div>
          {stock ? <StockPanel key={stock.id} stock={stock} act={act} onSaved={load} /> : <p className="muted">{sel ? `${sel} is empty.` : "Click a position."}</p>}
        </div>
      </div>
    </div>
  );
}

function StockPanel({ stock, act, onSaved }) {
  const [name, setName] = useState(stock.name);
  const [desc, setDesc] = useState(stock.description);
  const [attrs, setAttrs] = useState(stock.attributes);
  const dirty = name !== stock.name || desc !== stock.description || JSON.stringify(attrs) !== JSON.stringify(stock.attributes);
  const remove = () => confirm(`Remove ${stock.name || stock.barcode} from the inventory?`) && act(api.deleteStock(stock.id)).then(onSaved);
  return (
    <div>
      <h3>{stock.well}</h3>
      <label>Name<input value={name} onChange={(e) => setName(e.target.value)} /></label>
      <label>Description<textarea rows={2} value={desc} onChange={(e) => setDesc(e.target.value)} /></label>
      {Object.entries(attrs).map(([k, v]) => (
        <label key={k}>{k}<input value={v} onChange={(e) => setAttrs({ ...attrs, [k]: e.target.value })} /></label>
      ))}
      <p className="muted small mono">{stock.barcode || "no barcode yet: scanning this box will attach one"}</p>
      <div className="row">
        <button className="primary" disabled={!dirty} onClick={() => act(api.editStock(stock.id, { name, description: desc, attributes: attrs })).then(onSaved)}>Save</button>
        <button onClick={remove}>Remove</button>
      </div>
    </div>
  );
}
