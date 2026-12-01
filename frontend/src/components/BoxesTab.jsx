import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import WellGrid from "./WellGrid";
import ImportPanel from "./ImportPanel";
import { BoxIcon, CloseIcon, EditIcon, FolderIcon, GridIcon, ListIcon, PlusIcon } from "./Icons";

const SIZES = [["8 × 12 (96 tubes)", 8, 12], ["9 × 9 (81 tubes)", 9, 9], ["10 × 10 (100 tubes)", 10, 10], ["5 × 5 (25 tubes)", 5, 5]];
const join = (path, name) => (path === "/" ? "" : path) + "/" + name;

export default function BoxesTab({ open, setOpen, act }) {
  const [path, setPath] = useState("/");
  const [dir, setDir] = useState(null);
  const [mode, setMode] = useState(() => localStorage.getItem("rr-boxview") || "icons");
  const [menu, setMenu] = useState(false);
  const [dialog, setDialog] = useState(null); // "box" | "folder" | "import"
  const [over, setOver] = useState("");
  const load = useCallback(() => act(api.browse(path)).then((d) => d && setDir(d)), [path, act]);
  useEffect(() => { load(); }, [load, open]);
  const setView = (m) => { setMode(m); localStorage.setItem("rr-boxview", m); };

  const segs = path.split("/").filter(Boolean);
  if (open) return <BoxView code={open.code} focus={open.well} onBack={(p) => { setPath(p || "/"); setOpen(null); }} act={act} onChanged={load} />;

  const moveTo = (code, folder) => act(api.editBox(code, { place: folder })).then(load);
  const drop = (folder) => (e) => { e.preventDefault(); setOver(""); const c = e.dataTransfer.getData("text/box"); if (c) moveTo(c, folder); };
  const target = (folder) => ({ onDragOver: (e) => { e.preventDefault(); setOver(folder); }, onDragLeave: () => setOver(""), onDrop: drop(folder) });
  const renameFolder = (f) => { const n = prompt("Rename folder", f.name); if (n && n !== f.name) act(api.renameFolder(join(path, f.name), join(path, n.trim()))).then(load); };
  const deleteFolder = (f) => confirm(`Delete the empty folder ${f.name}?`) && act(api.deleteFolder(join(path, f.name))).then(load);
  const kind = (r) => (r.barcode.startsWith("~") ? "listed, not scanned yet" : `${r.scanned} tubes scanned`);
  const empty = dir && dir.folders.length === 0 && dir.racks.length === 0;

  return (
    <div className="boxes">
      <div className="bar">
        <nav className="crumbs">
          <button className={over === "/" ? "over" : ""} onClick={() => setPath("/")} {...target("/")}>All boxes</button>
          {segs.map((s, i) => {
            const p = "/" + segs.slice(0, i + 1).join("/");
            return <button key={i} className={over === p ? "over" : ""} onClick={() => setPath(p)} {...target(p)}>/ {s}</button>;
          })}
        </nav>
        <span className="grow" />
        <div className="seg" role="group" aria-label="View">
          <button className={mode === "icons" ? "on" : ""} title="Icons" onClick={() => setView("icons")}><GridIcon size={16} /></button>
          <button className={mode === "list" ? "on" : ""} title="List" onClick={() => setView("list")}><ListIcon size={16} /></button>
        </div>
        <div className="plus">
          <button className="primary" title="Add" onClick={() => setMenu(!menu)}><PlusIcon size={18} /></button>
          {menu && (
            <ul className="menu" onClick={() => setMenu(false)}>
              <li onClick={() => setDialog("box")}>New box…</li>
              <li onClick={() => setDialog("folder")}>New folder…</li>
              <li onClick={() => setDialog("import")}>Import a spreadsheet…</li>
            </ul>
          )}
        </div>
      </div>

      {empty && <p className="muted">Nothing here yet. Use + to make a box or a folder, or import a spreadsheet of organisms.</p>}
      {mode === "icons" ? (
        <ul className="tiles">
          {dir?.folders.map((f) => (
            <li key={f.name} className={over === join(path, f.name) ? "over" : ""} onClick={() => setPath(join(path, f.name))} {...target(join(path, f.name))}>
              <span className="ico"><FolderIcon size={32} /></span><b>{f.name}</b><small>{f.racks} box{f.racks === 1 ? "" : "es"}</small>
              <span className="acts" onClick={(e) => e.stopPropagation()}>
                <button title="Rename" onClick={() => renameFolder(f)}><EditIcon size={14} /></button>
                <button title="Delete (if empty)" onClick={() => deleteFolder(f)}><CloseIcon size={14} /></button>
              </span>
            </li>
          ))}
          {dir?.racks.map((r) => (
            <li key={r.barcode} draggable onDragStart={(e) => e.dataTransfer.setData("text/box", r.barcode)} onClick={() => setOpen({ code: r.barcode })}>
              <span className="ico"><BoxIcon size={32} /></span><b>{r.name || r.barcode}</b><small>{r.rows}×{r.cols} · {r.stocks} positions · {kind(r)}</small>
            </li>
          ))}
        </ul>
      ) : (
        <table className="list">
          <thead><tr><th>Name</th><th>Size</th><th>Positions</th><th>Scanned</th><th></th></tr></thead>
          <tbody>
            {dir?.folders.map((f) => (
              <tr key={f.name} className={over === join(path, f.name) ? "over" : ""} onClick={() => setPath(join(path, f.name))} {...target(join(path, f.name))}>
                <td><FolderIcon size={16} /> <b>{f.name}</b></td><td>folder</td><td>{f.racks} box{f.racks === 1 ? "" : "es"}</td><td></td>
                <td className="acts" onClick={(e) => e.stopPropagation()}><button title="Rename" onClick={() => renameFolder(f)}><EditIcon size={14} /></button><button title="Delete (if empty)" onClick={() => deleteFolder(f)}><CloseIcon size={14} /></button></td>
              </tr>
            ))}
            {dir?.racks.map((r) => (
              <tr key={r.barcode} draggable onDragStart={(e) => e.dataTransfer.setData("text/box", r.barcode)} onClick={() => setOpen({ code: r.barcode })}>
                <td><BoxIcon size={16} /> <b>{r.name || r.barcode}</b></td><td>{r.rows}×{r.cols}</td><td>{r.stocks}</td><td>{r.barcode.startsWith("~") ? "not yet" : r.scanned}</td><td></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {dialog && (
        <div className="modal" onClick={() => setDialog(null)}>
          <div className="modalbox" onClick={(e) => e.stopPropagation()}>
            {dialog === "import" && <ImportPanel act={act} compact onDone={() => { setDialog(null); load(); }} />}
            {dialog === "box" && <NewBox place={path} act={act} onDone={(b) => { setDialog(null); load(); b && setOpen({ code: b.barcode }); }} />}
            {dialog === "folder" && <NewFolder path={path} act={act} onDone={() => { setDialog(null); load(); }} />}
            <button onClick={() => setDialog(null)}>Close</button>
          </div>
        </div>
      )}
    </div>
  );
}

function NewBox({ place, act, onDone }) {
  const [name, setName] = useState("");
  const [size, setSize] = useState(0);
  const [where, setWhere] = useState(place === "/" ? "" : place);
  const make = () => act(api.newBox({ name, place: where, rows: SIZES[size][1], cols: SIZES[size][2] })).then((b) => b && onDone(b));
  return (
    <div>
      <h3>New box</h3>
      <label>Name<input autoFocus value={name} placeholder="e.g. Box 12" onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && name.trim() && make()} /></label>
      <label>Size<select value={size} onChange={(e) => setSize(+e.target.value)}>{SIZES.map(([l], i) => <option key={l} value={i}>{l}</option>)}</select></label>
      <label>Folder<input value={where} placeholder="/Freezer 2/Shelf 3 (optional)" onChange={(e) => setWhere(e.target.value)} /></label>
      <p className="muted small">An empty box. Fill it by scanning a rack, importing a list, or typing or hand-scanning tube barcodes into positions.</p>
      <button className="primary" disabled={!name.trim()} onClick={make}>Create box</button>
    </div>
  );
}

function NewFolder({ path, act, onDone }) {
  const [name, setName] = useState("");
  const make = () => act(api.newFolder(join(path, name.trim()))).then((r) => r && onDone());
  return (
    <div>
      <h3>New folder{path !== "/" && <small className="muted"> in {path}</small>}</h3>
      <label>Name (a freezer or a shelf)<input autoFocus value={name} placeholder="e.g. -80 Freezer A" onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && name.trim() && make()} /></label>
      <button className="primary" disabled={!name.trim()} onClick={make}>Create folder</button>
    </div>
  );
}

function BoxView({ code, focus, onBack, act, onChanged }) {
  const [box, setBox] = useState(null);
  const [sel, setSel] = useState(focus || "A1");
  const [name, setName] = useState("");
  const [place, setPlace] = useState("");
  const [last, setLast] = useState("");
  const [folders, setFolders] = useState([]);
  useEffect(() => { api.folders().then((r) => setFolders(r.folders)).catch(() => {}); }, []);
  const load = useCallback(() => act(api.box(code)).then((b) => { if (b) { setBox(b); setName(b.name); setPlace(b.place); } }), [code, act]);
  useEffect(() => { load(); }, [load]);
  if (!box) return <p className="muted">Loading…</p>;

  const at = Object.fromEntries(box.stocks.map((s) => [s.well, s]));
  const save = (body) => act(api.editBox(code, body)).then((b) => { if (b) { setBox(b); onChanged(); } });
  const stock = at[sel];
  const nextEmpty = (from) => {
    const all = [];
    for (let r = 0; r < box.rows; r++) for (let c = 1; c <= box.cols; c++) all.push(String.fromCharCode(65 + r) + c);
    const i = all.indexOf(from);
    return all.slice(i + 1).find((w) => !at[w]) || all.find((w) => !at[w]) || from;
  };
  const putTube = (code) => act(api.putTube(box.barcode, sel, code)).then((r) => { if (r) { setLast(`${sel}: ${r.action}`); load(); onChanged(); setSel(nextEmpty(sel)); } });
  return (
    <div>
      <nav className="crumbs">
        <button onClick={() => onBack("/")}>All boxes</button>
        {box.place.split("/").filter(Boolean).map((s, i, a) => <button key={i} onClick={() => onBack("/" + a.slice(0, i + 1).join("/"))}>/ {s}</button>)}
        <span className="crumb-now">/ {box.name || box.barcode}</span>
      </nav>
      <div className="bar">
        <label>Box name<input value={name} onChange={(e) => setName(e.target.value)} onBlur={() => name !== box.name && save({ name })} /></label>
        <label>Where it is kept (folders, like /Freezer 2/Shelf 3)<input list="folders" value={place} onChange={(e) => setPlace(e.target.value)} onBlur={() => place !== box.place && save({ place })} /></label>
        <small className="muted mono">{box.linked ? box.barcode : "Listed in a spreadsheet: no rack has been scanned for it yet"}</small>
      </div>
      <datalist id="folders">{folders.map((f) => <option key={f} value={f} />)}</datalist>
      <div className="rackcols boxcols">
        <div className="wells" style={{ aspectRatio: (box.cols + 1) / (box.rows + 1), maxWidth: `calc((100dvh - 250px) * ${(box.cols + 1) / (box.rows + 1)})` }}>
          <WellGrid letters={box.rows} numbers={box.cols} sel={sel} onSelect={setSel} cell={(well) => {
            const s = at[well];
            return { cls: s ? (s.barcode ? "ok" : "suspect") : "empty", title: s ? s.label || s.barcode : "empty", text: s ? (s.label || s.barcode || "").slice(0, 6) : "·" };
          }} />
        </div>
        <div className="side">
          <div className="legend"><span className="chip ok">tube scanned</span><span className="chip suspect">listed, not scanned</span><span className="chip">empty</span></div>
          <div className="scanin">
            <label>Put a tube in {sel || "a position"}: scan or type its barcode
              <input key={sel} disabled={!sel || !!stock?.barcode} placeholder={stock?.barcode ? `${sel} is taken` : "barcode, then Enter"}
                     onKeyDown={(e) => { if (e.key === "Enter" && e.target.value.trim()) { putTube(e.target.value.trim()); e.target.value = ""; } }} autoFocus />
            </label>
            {last && <small className="muted">{last}. The cursor moves to the next empty position, so a hand scanner can fill the box.</small>}
          </div>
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
  const remove = () => confirm(`Remove ${stock.label || stock.barcode} from the inventory?`) && act(api.deleteStock(stock.id)).then(onSaved);
  return (
    <div>
      <h3>{stock.well}</h3>
      {(stock.name || "") !== "" && <label>Name (old)<input value={name} onChange={(e) => setName(e.target.value)} /></label>}
      <label>Notes<textarea rows={3} value={desc} onChange={(e) => setDesc(e.target.value)} /></label>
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
