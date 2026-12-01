import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import ImportPanel from "./ImportPanel";

export default function SettingsTab({ act }) {
  return (
    <div className="cols2">
      <ImportPanel act={act} />
      <InventoryAddOn act={act} />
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
