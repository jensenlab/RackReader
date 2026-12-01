import { useRef, useState } from "react";
import { api, url } from "../api";

const TEMPLATE = "Box,Box Position,Organism,Strain,Notes,Media,Date\nBox 05,A1,Escherichia coli,K-12,kanR,LB,2026-01-15\nBox 05,B1,Bacillus subtilis,168,,LB,2026-01-15\n";

// Upload a spreadsheet describing what is in a box (or several): drop a file, check it, create the boxes.
export default function ImportPanel({ act, box: initialBox = "", onDone, compact = false }) {
  const [file, setFile] = useState(null);
  const [res, setRes] = useState(null);
  const [sheet, setSheet] = useState("");
  const [box, setBox] = useState(initialBox);
  const [over, setOver] = useState(false);
  const ref = useRef();

  const check = (f, sh = "", b = box) => act(api.importFile(f, true, sh, b)).then((r) => r && setRes({ ...r, dry: true }));
  const pick = (f) => { if (!f) return; setFile(f); setSheet(""); setRes(null); check(f); };
  const create = () => act(api.importFile(file, false, sheet, box)).then((r) => {
    if (!r) return;
    setRes({ ...r, dry: false }); setFile(null); if (ref.current) ref.current.value = "";
    onDone && onDone(r, box);
  });
  const ok = res && !res.errors.length && (res.added || res.updated || res.attached);

  return (
    <div className={compact ? "" : "side"}>
      <h3>Add organisms / create boxes from a spreadsheet</h3>
      <label className={`drop ${over ? "over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
             onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]); }}>
        <input ref={ref} type="file" hidden accept=".xlsx,.xlsm,.csv,.tsv,.txt" onChange={(e) => pick(e.target.files[0])} />
        {file ? <b>{file.name}</b> : <span>Drop an .xlsx or .csv here, or click to choose</span>}
      </label>
      <p className="muted small">One row per position: <b>Box</b>, <b>Box Position</b> (A1…H12) and the tube’s <b>Organism</b>, <b>Strain</b>, <b>Notes</b>, <b>Media</b> and <b>Date</b>; any other column is kept and searchable.
        A plate map (rows A–H, columns 1–12) also works. <a download="box-template.csv" href={"data:text/csv;charset=utf-8," + encodeURIComponent(TEMPLATE)}>Download a template</a></p>
      <label>Box name <small>(needed for a plate map)</small>
        <input value={box} onChange={(e) => setBox(e.target.value)} onBlur={() => file && check(file, sheet)} placeholder="Box 05" />
      </label>
      {res?.sheets?.length > 1 && (
        <label>Sheet
          <select value={sheet || res.sheet} onChange={(e) => { setSheet(e.target.value); check(file, e.target.value); }}>
            {res.sheets.map((n) => <option key={n}>{n}</option>)}
          </select>
        </label>
      )}
      {res && (
        <div>
          <p className={res.dry ? "" : "ok-text"}>{res.dry ? "Ready to add" : "Added"}{res.sheet && ` from “${res.sheet}”`}: {res.added} new, {res.updated} updated, {res.racks} new box{res.racks === 1 ? "" : "es"}{res.skipped ? `, ${res.skipped} empty rows skipped` : ""}.</p>
          {res.errors.length > 0 && <ul className="blockers">{res.errors.slice(0, 6).map((e) => <li key={e}>{e}</li>)}</ul>}
        </div>
      )}
      <div className="row">
        <button className="primary" disabled={!file || !ok} onClick={create}>Create boxes</button>
        {!compact && <a className="btn" href={url.inventoryCsv()}>Export everything (CSV)</a>}
      </div>
    </div>
  );
}
