import { useMemo, useRef, useState } from "react";
import { api } from "../api";
import { useAsk } from "./Ask";
import { cellBody, cellValue, dataColumns, shortCode } from "../sheet";

// The List view of one box: a row for every position in a fixed order, edited like a spreadsheet.
// Typing or pasting stages changes (highlighted) and the Save button commits them, like the Save in the grid view's side panel.
// The lock only guards where tubes are: Position never changes here, and the Tube column is editable only while the box is unlocked.
export default function BoxList({ box, unlocked, act, reload, sel, onSelect }) {
  const wells = useMemo(() => {
    const all = [];
    for (let r = 0; r < box.rows; r++) for (let c = 1; c <= box.cols; c++) all.push(String.fromCharCode(65 + r) + c);
    return all;
  }, [box.rows, box.cols]);
  const at = useMemo(() => Object.fromEntries(box.stocks.map((s) => [s.well, s])), [box.stocks]);
  const cols = useMemo(() => [
    { key: "well", label: "Position", protect: "position" },
    { key: "barcode", label: "Tube", protect: "tube" },
    ...dataColumns([...new Set(box.stocks.flatMap((s) => Object.keys(s.attributes)))]),
  ], [box.stocks]);

  const [col, setCol] = useState(2);
  const [anchor, setAnchor] = useState(null); // other corner of a highlighted block of cells: {r, c}; null = just the current cell
  const drag = useRef(false); // the mouse button is down on the list, so moving over cells extends the block
  const [edit, setEdit] = useState(null);        // text being typed into the current cell
  const [pending, setPending] = useState({});  // unsaved changes: {well: {columnKey: new text}}
  const [ask, askDialog] = useAsk();
  const [msg, setMsg] = useState("");
  const wrap = useRef();

  const row = Math.max(0, wells.indexOf(sel));
  const stored = (w, c) => { const s = at[w]; return c.key === "well" ? w : s ? String(cellValue(s, c.key)) : ""; };
  const text = (w, c) => pending[w]?.[c.key] ?? stored(w, c);
  const editable = (c) => c.protect === "tube" ? unlocked : !c.protect;
  const dirtyCount = Object.values(pending).reduce((n, o) => n + Object.keys(o).length, 0);
  const tubeCount = Object.values(pending).reduce((n, o) => n + ("barcode" in o ? 1 : 0), 0);
  const go = (dr, dc, extend) => {
    if (extend) setAnchor(anchor || { r: row, c: col }); else setAnchor(null);
    onSelect(wells[Math.min(wells.length - 1, Math.max(0, row + dr))]); setCol(Math.min(cols.length - 1, Math.max(0, col + dc)));
  };
  // the highlighted block: from the anchor to the current cell
  const a = anchor || { r: row, c: col };
  const box_ = { r0: Math.min(a.r, row), r1: Math.max(a.r, row), c0: Math.min(a.c, col), c1: Math.max(a.c, col) };
  const inBlock = (ri, j) => ri >= box_.r0 && ri <= box_.r1 && j >= box_.c0 && j <= box_.c1;
  const multi = box_.r1 > box_.r0 || box_.c1 > box_.c0;
  const blockText = () => wells.slice(box_.r0, box_.r1 + 1).map((w) => cols.slice(box_.c0, box_.c1 + 1).map((c) => text(w, c)).join("\t")).join("\n");
  const keep = () => wrap.current?.focus();

  // ---- turning pasted text (or one typed value) into a list of changes
  const plan = (grid, r0, c0) => {
    if (grid.length > 1 && grid[0].map((x) => x.trim().toLowerCase()).every((x, j) => cols[c0 + j] && x === cols[c0 + j].label.toLowerCase())) grid = grid.slice(1); // header row
    const byPosition = cols[c0].key === "well";
    let targets;
    if (byPosition) {
      const bad = grid.filter((g) => !wells.includes(g[0].trim().toUpperCase()));
      if (bad.length) return { error: `The first column should hold positions in this box (A1 to ${wells.at(-1)}), but "${bad[0][0]}" is not one.` };
      targets = grid.map((g) => ({ well: g[0].trim().toUpperCase(), cells: g.slice(1), c0: c0 + 1 }));
    } else {
      if (r0 + grid.length > wells.length) return { error: `${grid.length} rows do not fit: starting at ${wells[r0]} there are only ${wells.length - r0} positions left in this box. Select an earlier cell, or paste fewer rows.` };
      targets = grid.map((g, i) => ({ well: wells[r0 + i], cells: g, c0 }));
    }
    const changes = [];
    for (const t of targets) {
      if (t.c0 + t.cells.length > cols.length) return { error: `The pasted data has ${t.cells.length} columns but only ${cols.length - t.c0} are available from "${cols[t.c0].label}" to the right.` };
      t.cells.forEach((v, j) => {
        const c = cols[t.c0 + j];
        if (c.protect === "position") { changes.error = "Positions cannot be changed here."; }
        else changes.push({ well: t.well, c, old: stored(t.well, c), val: v.replace(/\r$/, ""), tube: c.protect === "tube" });
      });
    }
    if (changes.error) return { error: changes.error };
    const tube = changes.some((x) => x.tube);
    if (tube && !unlocked) return { error: "The Tube column says where each tube is, so it can only change while the box is unlocked." };
    return { changes, tube };
  };

  const start = (grid, r0 = row, c0 = col) => {
    setMsg("");
    const p = plan(grid, r0, c0);
    if (p.error) { setMsg(p.error); return; }
    setPending((cur) => {
      const next = { ...cur };
      for (const x of p.changes) {
        const o = { ...(next[x.well] || {}) };
        if (x.val === x.old) delete o[x.c.key]; else o[x.c.key] = x.val;
        if (Object.keys(o).length) next[x.well] = o; else delete next[x.well];
      }
      return next;
    });
  };

  // ---- saving the staged changes
  const flat = () => Object.entries(pending).flatMap(([well, o]) => Object.entries(o).map(([key, val]) => ({ well, c: cols.find((c) => c.key === key), val, tube: key === "barcode" })));
  const save = async () => {
    const changes = flat();
    if (tubeCount && !(await ask(`This changes which tube is recorded in ${tubeCount} position${tubeCount === 1 ? "" : "s"}. Save?`, "Save"))) return;
    setMsg("");
    const failed = {};
    let cur = at;
    try {
      const tubes = changes.filter((x) => x.tube);
      for (const x of tubes) {
        try {
          const s = cur[x.well];
          await (s ? api.editStock(s.id, { barcode: x.val }) : api.putTube(box.barcode, x.well, x.val));
        } catch (e) { (failed[x.well] ||= []).push(`${x.well}: ${e.message}`); }
      }
      if (tubes.length) { const fresh = await api.box(box.barcode); cur = Object.fromEntries(fresh.stocks.map((s) => [s.well, s])); }
      const by = {};
      changes.filter((x) => !x.tube).forEach((x) => (by[x.well] ||= []).push(x));
      for (const [w, list] of Object.entries(by)) {
        const s = cur[w];
        const body = { attributes: { ...(s?.attributes || {}) }, description: s?.description || "" };
        for (const x of list) {
          const b = cellBody({ attributes: body.attributes }, x.c.key, x.val);
          if (b.attributes) body.attributes = b.attributes; else body.description = x.val;
        }
        try {
          if (s) await api.editStock(s.id, body);
          else await api.addStock({ name: "", ...body, box: box.barcode, well: w });
        } catch (e) { (failed[w] ||= []).push(`${w}: ${e.message}`); }
      }
    } catch (e) { setMsg(e.message === "OFFLINE" ? "" : e.message); return; }
    setPending((cur) => Object.fromEntries(Object.entries(cur).filter(([w]) => failed[w])));
    const bad = Object.values(failed).flat();
    setMsg(bad.length ? `Some changes were not saved (still highlighted): ${bad.join("; ")}` : `Saved ${changes.length} change${changes.length === 1 ? "" : "s"}.`);
    reload();
  };
  const discard = () => { setPending({}); setMsg(""); setEdit(null); };

  const commit = (dr, dc) => {
    if (edit !== null) {
      const c = cols[col];
      if (edit !== text(sel, c)) start([[edit]], row, col);
      setEdit(null);
    }
    go(dr, dc); keep();
  };
  const onKey = (e) => {
    if (edit !== null) {
      if (e.key === "Enter") { e.preventDefault(); commit(1, 0); }
      else if (e.key === "Tab") { e.preventDefault(); commit(0, e.shiftKey ? -1 : 1); }
      else if (e.key === "Escape") { setEdit(null); keep(); }
      return;
    }
    const c = cols[col];
    const ext = e.shiftKey && e.key.startsWith("Arrow");
    if (e.key === "ArrowDown") go(1, 0, ext); else if (e.key === "ArrowUp") go(-1, 0, ext);
    else if (e.key === "ArrowRight") go(0, 1, ext); else if (e.key === "ArrowLeft") go(0, -1, ext);
    else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "a") { setAnchor({ r: 0, c: 0 }); onSelect(wells.at(-1)); setCol(cols.length - 1); }
    else if (e.key === "Tab") go(0, e.shiftKey ? -1 : 1);
    else if (e.key === "Enter" || e.key === "F2") { if (editable(c)) setEdit(text(sel, c)); else setMsg(c.protect === "tube" ? "Unlock the box to change tubes." : "Positions cannot be changed here."); }
    else if ((e.key === "Delete" || e.key === "Backspace") && box_.c1 >= 2) { const c0 = Math.max(box_.c0, unlocked ? 1 : 2); start(wells.slice(box_.r0, box_.r1 + 1).map(() => cols.slice(c0, box_.c1 + 1).map(() => "")), box_.r0, c0); }
    else if (e.key.length === 1 && !e.metaKey && !e.ctrlKey) { if (editable(c)) setEdit(e.key); else return; }
    else return;
    e.preventDefault();
  };
  const onCopy = (e) => {
    if (edit !== null) return; // copying inside the cell being typed is the browser's job
    e.clipboardData.setData("text/plain", blockText()); e.preventDefault();
    setMsg(`Copied ${(box_.r1 - box_.r0 + 1) * (box_.c1 - box_.c0 + 1)} cell${multi ? "s" : ""}.`);
  };
  const onPaste = (e) => {
    const t = e.clipboardData.getData("text");
    if (edit !== null && !/[\t\n]/.test(t.replace(/\r?\n$/, ""))) return; // a plain value pasted inside the cell being typed
    e.preventDefault(); setEdit(null);
    const grid = t.replace(/\r?\n$/, "").split(/\r?\n/).map((l) => l.split("\t"));
    start(grid, box_.r0, box_.c0);
    keep();
  };

  return (
    <div className="boxlist">
      {askDialog}
      <div className="bar">
        <span className="muted">Click a cell, type or paste. Changes are highlighted until you save them. Tab and Enter move on; Esc cancels.</span>
        <span className="grow" />
        {dirtyCount > 0 && <span className="muted">{dirtyCount} unsaved change{dirtyCount === 1 ? "" : "s"}</span>}
        <button disabled={!dirtyCount} onClick={discard}>Discard</button>
        <button className="primary" disabled={!dirtyCount} onClick={save}>Save changes</button>
      </div>
      {tubeCount > 0 && <div className="flag">{tubeCount} change{tubeCount === 1 ? "" : "s"} to which tube is in a position. Check these before saving.</div>}
      {msg && <div className={`flag ${/^Saved/.test(msg) ? "good" : ""}`} onClick={() => setMsg("")}>{msg}</div>}
      <div className="sheetwrap listwrap" ref={wrap} tabIndex={0} onKeyDown={onKey} onPaste={onPaste} onCopy={onCopy} onMouseUp={() => { drag.current = false; }} onMouseLeave={() => { drag.current = false; }}>
        <table className="table sheet">
          <thead><tr>{cols.map((c) => <th key={c.key}>{c.label}{c.protect && <span className="lockmark" title="protected"> ·</span>}</th>)}</tr></thead>
          <tbody>
            {wells.map((w, ri) => (
              <tr key={w} className={w === sel && !multi ? "cur" : ""}>
                {cols.map((c, j) => {
                  const here = w === sel && j === col, inb = multi && inBlock(ri, j);
                  return (
                    <td key={c.key} className={`${c.protect ? "prot " : ""}${c.key === "well" ? "mono " : ""}${c.wide ? "wide " : ""}${here ? "here" : ""}${inb ? " inblock" : ""}${pending[w]?.[c.key] !== undefined ? (c.protect ? " dirty tube" : " dirty") : ""}`} title={text(w, c)}
                        onMouseDown={(e) => {
                          if (e.button !== 0 || (here && edit !== null)) return;
                          if (edit !== null) commit(0, 0);
                          if (e.shiftKey) setAnchor(anchor || { r: row, c: col }); else setAnchor(null);
                          onSelect(w); setCol(j); drag.current = !e.shiftKey; keep();
                        }}
                        onMouseOver={() => { if (drag.current && (w !== sel || j !== col)) { setAnchor((x) => x || { r: row, c: col }); onSelect(w); setCol(j); } }}
                        onDoubleClick={() => editable(c) && setEdit(text(w, c))}>
                      {here && edit !== null
                        ? <input autoFocus value={edit} onChange={(e) => setEdit(e.target.value)} onKeyDown={onKey} />
                          : c.key === "barcode" && at[w]?.barcode ? shortCode(at[w].barcode) : text(w, c) || (c.key === "barcode" && !at[w] ? <span className="muted">empty</span> : "")}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
