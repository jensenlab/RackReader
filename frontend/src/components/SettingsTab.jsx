import { useEffect, useRef, useState } from "react";
import { api, url } from "../api";

export default function SettingsTab({ act }) {
  return (
    <div className="cols2">
      <ImportPanel act={act} />
      <InventoryAddOn act={act} />
    </div>
  );
}

function ImportPanel({ act }) {
  const [file, setFile] = useState(null);
  const [res, setRes] = useState(null);
  const [sheet, setSheet] = useState("");
  const [box, setBox] = useState("");
  const ref = useRef();
  const run = (dry, sh = sheet) => act(api.importFile(file, dry, sh, box)).then((r) => r && setRes({ ...r, dry }));
  return (
    <div className="side">
      <h3>Import a box spreadsheet</h3>
      <p className="muted small">Describe what is in your boxes, then scan them. Two layouts work (.xlsx or .csv):</p>
      <ul className="muted small">
        <li><b>A list</b>, one row per position: a box name (“Box”, “Box ID”) or box barcode, a position (“Box Position”, like A1), and a name (“Name”, “Culture ID”).
          Any other column (strain, media, date…) is kept and searchable. A tube barcode column (“Scan Barcode”) is optional.</li>
        <li><b>A plate map</b>: columns 1–12, rows A–H, each cell the name of what is in that position. Give the box a name below; a sheet’s name is used otherwise.</li>
      </ul>
      <p className="muted small">Positions written as <code>---</code> or left blank are empty. Boxes appear under Boxes as “not scanned yet” until you scan the rack and tell the
        scan which listed box it is; the barcodes found are then attached to the listed positions. Importing again updates matching rows and never blanks a filled value.</p>
      <input ref={ref} type="file" accept=".xlsx,.xlsm,.csv,.tsv,.txt" onChange={(e) => { setFile(e.target.files[0]); setRes(null); setSheet(""); }} />
      <label>Box name, for a plate map<input value={box} onChange={(e) => setBox(e.target.value)} placeholder="Box 03" /></label>
      {res?.sheets?.length > 1 && (
        <label>Sheet
          <select value={sheet || res.sheet} onChange={(e) => { setSheet(e.target.value); run(true, e.target.value); }}>
            {res.sheets.map((n) => <option key={n}>{n}</option>)}
          </select>
        </label>
      )}
      <div className="row">
        <button disabled={!file} onClick={() => run(true)}>Check file</button>
        <button className="primary" disabled={!file} onClick={() => run(false).then(() => { ref.current.value = ""; setFile(null); })}>Import</button>
      </div>
      {res && (
        <div>
          <p className={res.dry ? "" : "ok-text"}>{res.dry ? "Would import" : "Imported"}{res.sheet && ` from sheet “${res.sheet}”`}: {res.added} new, {res.updated} updated, {res.attached} barcodes attached, {res.racks} new boxes, {res.skipped} skipped.</p>
          {res.errors.length > 0 && <ul className="blockers">{res.errors.map((e) => <li key={e}>{e}</li>)}</ul>}
        </div>
      )}
      <h3>Export</h3>
      <a className="btn" href={url.inventoryCsv()}>Download the whole inventory (CSV)</a>
    </div>
  );
}

function InventoryAddOn({ act }) {
  const [conf, setConf] = useState(null);
  const [addr, setAddr] = useState("");
  const [token, setToken] = useState("");
  const [msg, setMsg] = useState("");
  useEffect(() => { api.integration().then((c) => { setConf(c); setAddr(c.url); }).catch(() => {}); }, []);
  const save = () => act(api.setIntegration({ url: addr, ...(token ? { token } : {}) })).then((c) => { if (c) { setConf(c); setToken(""); setMsg("Saved."); } });
  const test = () => act(api.testIntegration()).then((r) => r && setMsg(`Connected as ${r.user?.name || r.user?.user || "a user"}.`));
  return (
    <div className="side">
      <h3>CHESSInventory (optional add-on)</h3>
      <p className="muted small">Not needed for the inventory above. If your lab runs a CHESSInventory server, a confirmed rack can move its tubes into the rack’s
        container there. The tubes and the rack must already exist in CHESSInventory under their barcodes. Nothing is created there from here.</p>
      <label>Server address<input value={addr} placeholder="http://inventory.lab:8080" onChange={(e) => setAddr(e.target.value)} /></label>
      <label>User token {conf?.has_token && <small>(saved; leave empty to keep it)</small>}<input type="password" value={token} onChange={(e) => setToken(e.target.value)} /></label>
      <div className="row"><button className="primary" onClick={save}>Save</button><button disabled={!conf?.configured} onClick={test}>Test connection</button></div>
      {msg && <p className="ok-text">{msg}</p>}
    </div>
  );
}
