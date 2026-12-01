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
  const ref = useRef();
  const run = (dry) => act(api.importFile(file, dry)).then((r) => r && setRes({ ...r, dry }));
  return (
    <div className="side">
      <h3>Import a stock list</h3>
      <p className="muted small">An .xlsx or .csv with one row per tube. Recognised columns: barcode (“Scan Barcode”), box barcode (“Box Barcode”), box name (“Box ID”),
        position (“Box Position”), name (“Culture ID”), description. Every other column is kept and searchable. Rows without a barcode are saved as slots;
        scanning that box later attaches the barcodes. Importing again updates matching rows and never blanks a filled value.</p>
      <input ref={ref} type="file" accept=".xlsx,.xlsm,.csv,.tsv,.txt" onChange={(e) => { setFile(e.target.files[0]); setRes(null); }} />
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
