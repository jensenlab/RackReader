import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import ImportPanel from "./ImportPanel";

export default function SettingsTab({ act }) {
  return (
    <div className="cols2">
      <ImportPanel act={act} />
      <InventoryAddOn act={act} />
      <Calibration act={act} />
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

function Calibration({ act }) {
  const [c, setC] = useState(null);
  const [stamp, setStamp] = useState(0);
  const fileRef = useRef();
  const refresh = () => api.calibration().then((r) => { setC(r); setStamp(Date.now()); }).catch(() => {});
  useEffect(() => { refresh(); }, []);
  useEffect(() => {
    if (c?.state !== "scanning") return;
    const t = setInterval(refresh, 2000);
    return () => clearInterval(t);
  }, [c?.state]);
  const take = (p) => act(p).then((r) => { if (r) { setC(r); setStamp(Date.now()); } });
  const p = c?.proposal;
  const saved = c?.saved;
  const same = !!(p?.area && saved?.area && p.area.every((v, i) => Math.abs(v - saved.area[i]) < 0.005));
  const fmt = (a) => `${a[2]}″ × ${a[3]}″ at ${a[0]}″ across, ${a[1]}″ down`;
  return (
    <div className="side">
      <h3>Scan area (optional)</h3>
      <p className="muted small">Racks are found wherever they sit on the glass, so this is not needed. If you scan only the part of the glass around the
        rack holder, scans are faster and smaller. Put the holder with a rack in it on the scanner and calibrate; do it again whenever the holder is moved or turned.</p>
      <p>{saved ? <span className="ok-text">Scanning only {fmt(saved.area)}.</span> : c?.env_area ? <span>Set by the RACKREADER_SCAN_AREA setting: {c.env_area} (inches).</span> : <span>Currently scanning the whole glass.</span>}</p>
      <div className="row">
        <button className="primary" disabled={c?.state === "scanning"} onClick={() => take(api.calibrationScan())}>{c?.state === "scanning" ? "Scanning the glass…" : "Calibrate: scan the glass"}</button>
        <button onClick={() => fileRef.current.click()}>Use an image…</button>
        <input ref={fileRef} type="file" accept="image/*" hidden onChange={(e) => { const f = e.target.files[0]; e.target.value = ""; if (f) take(api.calibrationUpload(f, 100)); }} />
        {(saved) && <button onClick={() => take(api.calibrationClear())}>Scan the whole glass again</button>}
      </div>
      {c?.state === "failed" && <p className="bad-text">{c.error}</p>}
      {p && !p.found && <p className="bad-text">{p.reason}</p>}
      {p?.found && c.image && (
        <>
          <div className="calpic">
            <img src={`/api/calibration/image?t=${stamp}`} alt="the scanner glass" />
            <svg viewBox={`0 0 ${p.bed[0]} ${p.bed[1]}`} preserveAspectRatio="none">
              <rect x={p.area[0]} y={p.area[1]} width={p.area[2]} height={p.area[3]} />
            </svg>
          </div>
          <p>Holder found{p.portrait ? " (standing upright)" : ""}{Math.abs(p.tilt_deg) >= 0.5 ? `, turned ${Math.abs(p.tilt_deg)}°` : ""}. Scan area: {fmt(p.area)} ({Math.round(p.fraction * 100)}% of the glass).</p>
          {p.warning && <p className="bad-text">{p.warning}</p>}
          <div className="row">
            {same
              ? <span className="ok-text">✓ Saved. Every scan now covers this area.</span>
              : <button className="primary" onClick={() => take(api.calibrationSave(p.area))}>Use this area</button>}
          </div>
        </>
      )}
    </div>
  );
}
