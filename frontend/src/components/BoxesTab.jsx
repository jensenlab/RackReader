import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import WellGrid from "./WellGrid";
import BoxList from "./BoxList";
import ImportPanel from "./ImportPanel";
import { useAsk } from "./Ask";
import { BoxIcon, FolderIcon, GridIcon, ListIcon, LockIcon, PlusIcon, UnlockIcon } from "./Icons";

const SIZES = [["8 × 12 (96 tubes)", 8, 12], ["9 × 9 (81 tubes)", 9, 9], ["10 × 10 (100 tubes)", 10, 10], ["5 × 5 (25 tubes)", 5, 5]];
const join = (path, name) => (path === "/" ? "" : path) + "/" + name;

export default function BoxesTab({ open, setOpen, act }) {
  const [path, setPath] = useState("/");
  const [dir, setDir] = useState(null);
  const [mode, setMode] = useState(() => localStorage.getItem("rr-boxview") || "icons");
  const [menu, setMenu] = useState(false);
  const [dialog, setDialog] = useState(null); // "box" | "import"
  const [over, setOver] = useState("");
  const [sel, setSel] = useState("");          // "f:name" for a folder, "r:barcode" for a box
  const [renaming, setRenaming] = useState(""); // the key being renamed in place
  const [text, setText] = useState("");
  const [ctx, setCtx] = useState(null);         // right-click menu {x, y, key}
  const slow = useRef();
  const [ask, askDialog] = useAsk();
  const load = useCallback(() => act(api.browse(path)).then((d) => d && setDir(d)), [path, act]);
  useEffect(() => { load(); }, [load, open]);
  useEffect(() => { setSel(""); setRenaming(""); }, [path]);
  useEffect(() => {
    if (!ctx) return;
    const off = () => setCtx(null);
    window.addEventListener("click", off); window.addEventListener("keydown", off);
    return () => { window.removeEventListener("click", off); window.removeEventListener("keydown", off); };
  }, [ctx]);
  const setView = (m) => { setMode(m); localStorage.setItem("rr-boxview", m); };

  const segs = path.split("/").filter(Boolean);
  if (open) return <BoxView code={open.code} focus={open.well} onBack={(p) => { setPath(p || "/"); setOpen(null); }} act={act} onChanged={load} />;

  const items = [...(dir?.folders || []).map((f) => ({ key: "f:" + f.name, kind: "f", f })), ...(dir?.racks || []).map((r) => ({ key: "r:" + r.barcode, kind: "r", r }))];
  const itemOf = (key) => items.find((i) => i.key === key);
  const nameOf = (i) => (i.kind === "f" ? i.f.name : i.r.name || i.r.barcode);
  const openItem = (i) => (i.kind === "f" ? setPath(join(path, i.f.name)) : setOpen({ code: i.r.barcode }));

  const startRename = (key) => { const i = itemOf(key); if (i) { setSel(key); setText(nameOf(i)); setRenaming(key); } };
  const commit = () => {
    const key = renaming, i = itemOf(key), n = text.trim();
    setRenaming("");
    if (!i || !n || n === nameOf(i)) return;
    if (i.kind === "f") act(api.renameFolder(join(path, i.f.name), join(path, n))).then((r) => { if (r) { setSel("f:" + n); load(); } });
    else act(api.editBox(i.r.barcode, { name: n })).then(load);
  };
  const newFolder = async () => {
    const taken = new Set((dir?.folders || []).map((f) => f.name.toLowerCase()));
    let n = "untitled folder", k = 2;
    while (taken.has(n.toLowerCase())) n = `untitled folder ${k++}`;
    const r = await act(api.newFolder(join(path, n)));
    if (!r) return;
    const d = await act(api.browse(path));
    if (d) { setDir(d); setSel("f:" + n); setText(n); setRenaming("f:" + n); }
  };
  const deleteFolder = (f) => ask(f.racks ? `${f.name} still has ${f.racks} box${f.racks === 1 ? "" : "es"} in it. Move them out first, then delete the folder.` : `Delete the empty folder “${f.name}”?`, f.racks ? "OK" : "Delete")
    .then((yes) => yes && !f.racks && act(api.deleteFolder(join(path, f.name))).then(load));

  const moveTo = (code, folder) => act(api.editBox(code, { place: folder })).then(load);
  const drop = (folder) => (e) => { e.preventDefault(); setOver(""); const c = e.dataTransfer.getData("text/box"); if (c) moveTo(c, folder); };
  const target = (folder) => ({ onDragOver: (e) => { e.preventDefault(); setOver(folder); }, onDragLeave: () => setOver(""), onDrop: drop(folder) });
  const kind = (r) => (r.barcode.startsWith("~") ? "listed, not scanned yet" : `${r.scanned} tubes scanned`);
  const empty = dir && items.length === 0;

  // Finder-style: click selects, a second click on the name (or Enter) renames, double-click opens, arrows move, drag to a folder moves.
  const click = (i) => (e) => {
    e.stopPropagation();
    if (renaming) return;
    clearTimeout(slow.current);
    if (sel === i.key && e.target.closest("b")) slow.current = setTimeout(() => startRename(i.key), 450);
    setSel(i.key);
  };
  const props = (i) => ({
    className: [sel === i.key ? "sel" : "", i.kind === "f" && over === join(path, i.f.name) ? "over" : ""].join(" "),
    onClick: click(i),
    onDoubleClick: () => { clearTimeout(slow.current); if (!renaming) openItem(i); },
    onContextMenu: (e) => { e.preventDefault(); e.stopPropagation(); setSel(i.key); setCtx({ x: e.clientX, y: e.clientY, key: i.key }); },
    ...(i.kind === "r" ? { draggable: true, onDragStart: (e) => e.dataTransfer.setData("text/box", i.r.barcode) } : target(join(path, i.f.name))),
  });
  const label = (i) => renaming === i.key
    ? <input className="rename" autoFocus value={text} onFocus={(e) => e.target.select()} onClick={(e) => e.stopPropagation()} onDoubleClick={(e) => e.stopPropagation()}
             onChange={(e) => setText(e.target.value)} onBlur={commit}
             onKeyDown={(e) => { e.stopPropagation(); if (e.key === "Enter") commit(); if (e.key === "Escape") setRenaming(""); }} />
    : <b>{nameOf(i)}</b>;
  const sub = (i) => (i.kind === "f" ? `${i.f.racks} box${i.f.racks === 1 ? "" : "es"}` : `${i.r.rows}×${i.r.cols} · ${i.r.stocks} positions · ${kind(i.r)}`);

  const keys = (e) => {
    if (renaming) return;
    const at = items.findIndex((i) => i.key === sel);
    const meta = e.metaKey || e.ctrlKey;
    if (["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp"].includes(e.key) && !(meta && (e.key === "ArrowDown" || e.key === "ArrowUp"))) {
      e.preventDefault();
      const back = e.key === "ArrowLeft" || e.key === "ArrowUp";
      const next = items[Math.max(0, Math.min(items.length - 1, at < 0 ? 0 : at + (back ? -1 : 1)))];
      if (next) setSel(next.key);
    } else if (e.key === "Enter" && sel) { e.preventDefault(); startRename(sel); }
    else if (meta && e.key === "ArrowDown" && sel) { e.preventDefault(); openItem(itemOf(sel)); }
    else if (meta && e.key === "ArrowUp") { e.preventDefault(); setPath("/" + segs.slice(0, -1).join("/")); }
    else if ((e.key === "Delete" || e.key === "Backspace") && sel.startsWith("f:")) { e.preventDefault(); deleteFolder(itemOf(sel).f); }
    else if (e.key === "Escape") setSel("");
  };
  const menuItems = ctx && (ctx.key
    ? [["Open", () => openItem(itemOf(ctx.key))], ["Rename", () => startRename(ctx.key)], ...(ctx.key.startsWith("f:") ? [["Delete folder", () => deleteFolder(itemOf(ctx.key).f)]] : [])]
    : [["New folder", newFolder], ["New box…", () => setDialog("box")], ["Import a spreadsheet…", () => setDialog("import")]]);

  return (
    <div className="boxes" tabIndex={0} onKeyDown={keys} onClick={() => { setSel(""); }} onContextMenu={(e) => { e.preventDefault(); setCtx({ x: e.clientX, y: e.clientY, key: null }); }}>
      <div className="bar" onClick={(e) => e.stopPropagation()}>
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
              <li onClick={newFolder}>New folder</li>
              <li onClick={() => setDialog("box")}>New box…</li>
              <li onClick={() => setDialog("import")}>Import a spreadsheet…</li>
            </ul>
          )}
        </div>
      </div>

      {empty && <p className="muted">Nothing here yet. Use + to make a box or a folder, or import a spreadsheet of organisms.</p>}
      {mode === "icons" ? (
        <ul className="tiles">
          {items.map((i) => (
            <li key={i.key} {...props(i)}>
              <span className="ico">{i.kind === "f" ? <FolderIcon size={32} /> : <BoxIcon size={32} />}</span>{label(i)}<small>{sub(i)}</small>
            </li>
          ))}
        </ul>
      ) : (
        <table className="list">
          <thead><tr><th>Name</th><th>Size</th><th>Positions</th><th>Scanned</th></tr></thead>
          <tbody>
            {items.map((i) => (
              <tr key={i.key} {...props(i)}>
                <td>{i.kind === "f" ? <FolderIcon size={16} /> : <BoxIcon size={16} />} {label(i)}</td>
                <td>{i.kind === "f" ? "folder" : `${i.r.rows}×${i.r.cols}`}</td>
                <td>{i.kind === "f" ? `${i.f.racks} box${i.f.racks === 1 ? "" : "es"}` : i.r.stocks}</td>
                <td>{i.kind === "r" ? (i.r.barcode.startsWith("~") ? "not yet" : i.r.scanned) : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {askDialog}
      {ctx && (
        <ul className="menu ctx" style={{ position: "fixed", left: ctx.x, top: ctx.y }} onClick={(e) => e.stopPropagation()}>
          {menuItems.map(([l, f]) => <li key={l} onClick={() => { setCtx(null); f(); }}>{l}</li>)}
        </ul>
      )}
      {dialog && (
        <div className="modal" onClick={() => setDialog(null)}>
          <div className="modalbox" onClick={(e) => e.stopPropagation()}>
            {dialog === "import" && <ImportPanel act={act} compact onDone={() => { setDialog(null); load(); }} />}
            {dialog === "box" && <NewBox place={path} act={act} onDone={(b) => { setDialog(null); load(); b && setOpen({ code: b.barcode }); }} />}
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

function BoxView({ code, focus, onBack, act, onChanged }) {
  const [box, setBox] = useState(null);
  const [sel, setSel] = useState(focus || "A1");
  const [name, setName] = useState("");
  const [place, setPlace] = useState("");
  const [last, setLast] = useState("");
  const [view, setView] = useState("grid"); // the plate map, or a spreadsheet-style list of the positions
  const [unlocked, setUnlocked] = useState(false); // tubes can only be moved, added or removed while unlocked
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
  const moveTube = (from, to) => { const t = at[from]; if (t && !at[to]) act(api.editStock(t.id, { well: to })).then((r) => { if (r) { setSel(to); load(); onChanged(); } }); };
  const putTube = (code) => act(api.putTube(box.barcode, sel, code)).then((r) => { if (r) { setLast(`${sel}: ${r.action}`); load(); onChanged(); setSel(nextEmpty(sel)); } });
  return (
    <div className="boxview">
      <nav className="crumbs">
        <button onClick={() => onBack("/")}>All boxes</button>
        {box.place.split("/").filter(Boolean).map((s, i, a) => <button key={i} onClick={() => onBack("/" + a.slice(0, i + 1).join("/"))}>/ {s}</button>)}
        <span className="crumb-now">/ {box.name || box.barcode}</span>
      </nav>
      <div className="bar">
        <label>Box name<input value={name} onChange={(e) => setName(e.target.value)} onBlur={() => name !== box.name && save({ name })} /></label>
        <label>Where it is kept (folders, like /Freezer 2/Shelf 3)<input list="folders" value={place} onChange={(e) => setPlace(e.target.value)} onBlur={() => place !== box.place && save({ place })} /></label>
        <button className={unlocked ? "primary" : ""} title={unlocked ? "Lock to prevent accidental changes" : "Unlock to move, add or remove tubes. Editing information does not need this."} onClick={() => setUnlocked(!unlocked)}>
          {unlocked ? <UnlockIcon size={16} /> : <LockIcon size={16} />} {unlocked ? "Unlocked: lock" : "Locked: unlock to move tubes"}
        </button>
        <span className="seg" role="group" aria-label="Box view">
          <button className={view === "grid" ? "on" : ""} title="Plate map" onClick={() => setView("grid")}><GridIcon size={16} /></button>
          <button className={view === "list" ? "on" : ""} title="List, for editing like a spreadsheet" onClick={() => setView("list")}><ListIcon size={16} /></button>
        </span>
        <small className="muted mono">{box.linked ? box.barcode : "Listed in a spreadsheet: no rack has been scanned for it yet"}</small>
      </div>
      <datalist id="folders">{folders.map((f) => <option key={f} value={f} />)}</datalist>
      <div className="boxlistslot" hidden={view !== "list"}><BoxList box={box} unlocked={unlocked} act={act} sel={sel} onSelect={setSel} reload={() => { load(); onChanged(); }} /></div>
      {view === "grid" && <div className="rackcols boxcols">
        <div className="wells card" style={{ "--cols": box.cols, "--rows": box.rows }}>
          <WellGrid letters={box.rows} numbers={box.cols} sel={sel} onSelect={setSel} onMove={unlocked ? moveTube : undefined} cell={(well) => {
            const s = at[well];
            return { movable: !!s, empty: !s, cls: s ? (s.barcode ? "ok" : "suspect") : "empty", title: s ? s.label || s.barcode : "empty", text: s ? (s.label || s.barcode || "").slice(0, 6) : "·" };
          }} />
        </div>
        <div className="side card">
          <div className="legend"><span className="chip ok">tube scanned</span><span className="chip suspect">listed, not scanned</span><span className="chip">empty</span></div>
          {unlocked && (
          <div className="scanin">
            <label>Put a tube in {sel || "a position"}: scan or type its barcode
              <input key={sel} disabled={!sel || !!stock?.barcode} placeholder={stock?.barcode ? `${sel} is taken` : "barcode, then Enter"}
                     onKeyDown={(e) => { if (e.key === "Enter" && e.target.value.trim()) { putTube(e.target.value.trim()); e.target.value = ""; } }} autoFocus />
            </label>
            {last && <small className="muted">{last}. The cursor moves to the next empty position, so a hand scanner can fill the box.</small>}
          </div>
          )}
          {stock ? <StockPanel key={stock.id} stock={stock} act={act} onSaved={load} unlocked={unlocked} /> : <p className="muted">{sel ? `${sel} is empty.${unlocked ? "" : " Unlock the box to put a tube here."}` : "Click a position."}</p>}
        </div>
      </div>}
    </div>
  );
}

function StockPanel({ stock, act, onSaved, unlocked }) {
  const [name, setName] = useState(stock.name);
  const [desc, setDesc] = useState(stock.description);
  const [attrs, setAttrs] = useState(stock.attributes);
  const dirty = name !== stock.name || desc !== stock.description || JSON.stringify(attrs) !== JSON.stringify(stock.attributes);
  const [ask, askDialog] = useAsk();
  const remove = () => ask(`Remove ${stock.label || stock.barcode || stock.well} from the inventory?`, "Remove").then((yes) => yes && act(api.deleteStock(stock.id)).then(onSaved));
  return (
    <div>
      {askDialog}
      <h3>{stock.well}</h3>
      {(stock.name || "") !== "" && <label>Name (old)<input value={name} onChange={(e) => setName(e.target.value)} /></label>}
      <label>Notes<textarea rows={3} value={desc} onChange={(e) => setDesc(e.target.value)} /></label>
      {Object.entries(attrs).map(([k, v]) => (
        <label key={k}>{k}<input value={v} onChange={(e) => setAttrs({ ...attrs, [k]: e.target.value })} /></label>
      ))}
      <p className="muted small mono">{stock.barcode || "no barcode yet: scanning this box will attach one"}</p>
      <div className="row">
        <button className="primary" disabled={!dirty} onClick={() => act(api.editStock(stock.id, { name, description: desc, attributes: attrs })).then(onSaved)}>Save</button>
        {unlocked && <button onClick={remove}>Remove</button>}
      </div>
    </div>
  );
}
