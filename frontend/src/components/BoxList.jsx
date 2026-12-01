import { useMemo, useRef, useState } from "react";
import { api } from "../api";
import { cellBody, cellValue, dataColumns, shortCode } from "../sheet";

// The List view of one box: a row for every position in a fixed order, edited like a spreadsheet.
// Position and Tube are protected (they say where a tube is); everything else can be typed or pasted over.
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
  const [tubesOn, setTubesOn] = useState(false); // allow changing which tube is where
  const [paste, setPaste] = useState(null);      // a pending paste waiting for approval: {changes, error, ...}
  const [undo, setUndo] = useState(null);
  const [msg, setMsg] = useState("");
  const wrap = useRef();

  const row = Math.max(0, wells.indexOf(sel));
  const text = (w, c) => { const s = at[w]; return c.key === "well" ? w : s ? String(cellValue(s, c.key)) : ""; };
  const editable = (c) => unlocked && (c.protect === "tube" ? tubesOn : !c.protect);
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
        else changes.push({ well: t.well, c, old: text(t.well, c), val: v.replace(/\r$/, ""), tube: c.protect === "tube" });
      });
    }
    if (changes.error) return { error: changes.error };
    const tube = changes.some((x) => x.tube);
    if (tube && !tubesOn) return { error: "This paste includes the Tube column, which is protected. Turn on “Allow changing tubes” first." };
    const real = changes.filter((x) => x.old !== x.val);
    return { changes: real, same: changes.length - real.length, tube, overwrite: real.filter((x) => x.old).length, cols: [...new Set(changes.map((x) => x.c.label))], span: byPosition ? "the listed positions" : `${targets[0].well}–${targets.at(-1).well}` };
  };

  const start = (grid, r0 = row, c0 = col) => {
    setMsg("");
    if (!unlocked) { setMsg("The box is locked. Unlock it to edit."); return; }
    const p = plan(grid, r0, c0);
    if (p.error) setMsg(p.error);
    else if (!p.changes.length) setMsg("Nothing to change: the pasted values are the same as what is there.");
    else setPaste(p);
  };

  // ---- writing the changes
  const apply = async (p) => {
    setPaste(null); setMsg("");
    const failed = [], before = [], made = [];
    let cur = at;
    try {
      const tubes = p.changes.filter((x) => x.tube);
      for (const x of tubes) {
        const s = cur[x.well];
        const r = await (s ? api.editStock(s.id, { barcode: x.val }) : api.putTube(box.barcode, x.well, x.val));
        if (!r) return;
      }
      if (tubes.length) { const fresh = await api.box(box.barcode); cur = Object.fromEntries(fresh.stocks.map((s) => [s.well, s])); }
      const by = {};
      p.changes.filter((x) => !x.tube).forEach((x) => (by[x.well] ||= []).push(x));
      for (const [w, list] of Object.entries(by)) {
        let s = cur[w], body = { attributes: { ...(s?.attributes || {}) }, description: s?.description || "" };
        for (const x of list) {
          const b = cellBody({ attributes: body.attributes }, x.c.key, x.val);
          if (b.attributes) body.attributes = b.attributes; else body.description = x.val;
        }
        try {
          if (s) { before.push({ id: s.id, attributes: s.attributes, description: s.description }); await api.editStock(s.id, body); }
          else made.push((await api.addStock({ name: "", ...body, box: box.barcode, well: w })).id);
        } catch (e) { failed.push(`${w}: ${e.message}`); }
      }
    } catch (e) { failed.push(e.message); }
    setUndo(!p.tube && (before.length || made.length) ? { before, made } : null);
    setMsg(failed.length ? `Some changes were not saved: ${failed.join("; ")}` : `Changed ${p.changes.length} cell${p.changes.length === 1 ? "" : "s"}.${p.tube ? " Tube changes cannot be undone here." : ""}`);
    reload();
  };
  const undoLast = async () => {
    const u = undo; setUndo(null);
    for (const b of u.before) await api.editStock(b.id, { attributes: b.attributes, description: b.description });
    for (const id of u.made) await api.deleteStock(id);
    setMsg("Undone."); reload();
  };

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
    else if (e.key === "Enter" || e.key === "F2") { if (editable(c)) setEdit(text(sel, c)); else if (unlocked) setMsg(`${c.label} is protected.`); }
    else if ((e.key === "Delete" || e.key === "Backspace") && unlocked) start(wells.slice(box_.r0, box_.r1 + 1).map(() => cols.slice(box_.c0, box_.c1 + 1).map(() => "")), box_.r0, box_.c0);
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
      <div className="bar">
        <span className="muted">{unlocked ? "Click a cell, type to edit, or paste from a spreadsheet. Tab and Enter move on; Esc cancels." : "Locked. Unlock the box to edit; you can still click around and copy."}</span>
        <span className="grow" />
        {undo && <button onClick={undoLast}>Undo last change</button>}
        {unlocked && (
          <label className={`check ${tubesOn ? "danger" : ""}`} title="Position and Tube say where each tube is. They rarely need to change, so they are protected unless you turn this on.">
            <input type="checkbox" checked={tubesOn} onChange={(e) => setTubesOn(e.target.checked)} /> Allow changing tubes
          </label>
        )}
      </div>
      {tubesOn && unlocked && <div className="flag">Tube column is editable. Changing or pasting barcodes changes which tube is recorded in each position, and cannot be undone here.</div>}
      {msg && <div className={`flag ${/^(Changed|Undone)/.test(msg) ? "good" : ""}`} onClick={() => setMsg("")}>{msg}</div>}
      <div className="sheetwrap listwrap" ref={wrap} tabIndex={0} onKeyDown={onKey} onPaste={onPaste} onCopy={onCopy} onMouseUp={() => { drag.current = false; }} onMouseLeave={() => { drag.current = false; }}>
        <table className="table sheet">
          <thead><tr>{cols.map((c) => <th key={c.key}>{c.label}{c.protect && <span className="lockmark" title="protected"> ·</span>}</th>)}</tr></thead>
          <tbody>
            {wells.map((w, ri) => (
              <tr key={w} className={w === sel && !multi ? "cur" : ""}>
                {cols.map((c, j) => {
                  const here = w === sel && j === col, inb = multi && inBlock(ri, j);
                  return (
                    <td key={c.key} className={`${c.protect ? "prot " : ""}${c.key === "well" ? "mono " : ""}${c.wide ? "wide " : ""}${here ? "here" : ""}${inb ? " inblock" : ""}`} title={text(w, c)}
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
      {paste && (
        <div className="modal" onClick={() => setPaste(null)}>
          <div className="modalbox" onClick={(e) => e.stopPropagation()}>
            <h3>Paste {paste.changes.length} cell{paste.changes.length === 1 ? "" : "s"}?</h3>
            <p>Into {paste.span}, column{paste.cols.length === 1 ? "" : "s"} {paste.cols.join(", ")}.
              {paste.overwrite > 0 && <> <b>{paste.overwrite} will replace existing values.</b></>}
              {paste.same > 0 && <> {paste.same} already match.</>}</p>
            {paste.tube && <div className="flag">This changes which tube is in each position and cannot be undone here.</div>}
            <ul className="pastelist">
              {paste.changes.slice(0, 8).map((x, i) => <li key={i}><b>{x.well}</b> {x.c.label}: {x.old ? <s>{x.old}</s> : <i>blank</i>} → {x.val || <i>blank</i>}</li>)}
              {paste.changes.length > 8 && <li className="muted">…and {paste.changes.length - 8} more</li>}
            </ul>
            <div className="row">
              <button className="primary" onClick={() => apply(paste)}>Apply</button>
              <button onClick={() => setPaste(null)}>Cancel</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
