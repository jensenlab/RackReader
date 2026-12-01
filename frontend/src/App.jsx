import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import SavedRacks from "./components/SavedRacks";
import RackView from "./components/RackView";
import BoxesTab from "./components/BoxesTab";
import SheetTab from "./components/SheetTab";
import SettingsTab from "./components/SettingsTab";

const BUSY = new Set(["scanning", "processing"]);

export default function App() {
  const [scanner, setScanner] = useState(null);
  const [listKey, setListKey] = useState(0); // bump to make the Saved racks list reload
  const refreshList = useCallback(() => setListKey((k) => k + 1), []);
  const [current, setCurrent] = useState(null);
  const [dpi, setDpi] = useState(300);
  const [error, setError] = useState("");
  const [tab, setTab] = useState("boxes");
  const [box, setBox] = useState(null);
  const [viewing, setViewing] = useState(false); // a saved rack is open (rather than the list of them)
  const fileRef = useRef();

  const open = useCallback((id) => api.scan(id).then(setCurrent).catch((e) => setError(e.message)), []);
  const show = useCallback((id) => { setTab("racks"); setViewing(true); open(id); }, [open]);

  useEffect(() => {
    api.config().then((c) => setDpi(c.dpi)).catch(() => {});
    refreshList();
  }, [refreshList]);

  // poll the scanner and any scan that is still working
  useEffect(() => {
    const tick = () => {
      api.scanner().then(setScanner).catch(() => setScanner({ ready: false, kind: "offline", detail: "The RackReader service is not running on this computer. Run the installer once (see the README); after that it starts by itself when you log in." }));
      if (current && BUSY.has(current.state)) open(current.id).then(refreshList);
    };
    tick();
    const t = setInterval(tick, 2500);
    return () => clearInterval(t);
  }, [current, open, refreshList]);

  const act = useCallback((p) => p.then((r) => { setError(""); return r; }).catch((e) => { if (e.message !== "OFFLINE") setError(e.message); }), []);
  const startScan = () => act(api.startScan(dpi).then((r) => { show(r.id); refreshList(); }));
  const upload = (e) => {
    const f = e.target.files[0];
    e.target.value = "";
    if (f) act(api.upload(f, dpi).then((r) => { show(r.id); refreshList(); }));
  };

  const busy = (current && BUSY.has(current.state)) || scanner?.kind === "scanning";
  return (
    <div className="app">
      <header>
        <h1>RackReader</h1>
        <span className={`pill ${scanner?.ready ? "good" : "bad"}`} title={scanner?.detail}>
          {scanner ? (scanner.ready ? `Scanner ready: ${scanner.name}` : `Scanner: ${scanner.kind}`) : "Checking scanner…"}
        </span>
        <span className="grow" />
        <label>DPI
          <select value={dpi} onChange={(e) => setDpi(+e.target.value)}>
            {[200, 300, 600].map((d) => <option key={d}>{d}</option>)}
          </select>
        </label>
        <button className="primary" disabled={busy || !scanner?.ready} onClick={startScan}>Scan rack</button>
        <button disabled={busy} onClick={() => fileRef.current.click()}>Open image…</button>
        <input ref={fileRef} type="file" accept="image/*" hidden onChange={upload} />
      </header>
      {scanner && !scanner.ready && scanner.detail && <div className="notice">{scanner.detail}</div>}
      {error && <div className="notice err" onClick={() => setError("")}>{error}</div>}
      <nav className="tabs">
        {[["boxes", "Boxes"], ["table", "Table"], ["racks", "Saved racks"], ["settings", "Settings"]].map(([k, l]) => (
          <button key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l}</button>
        ))}
      </nav>
      <div className="content">
      {tab === "racks" && (viewing && current ? (
        <main>
          <nav className="crumbs">
            <button onClick={() => setViewing(false)}>Saved racks</button>
            <span className="crumb-now">/ {current.rack?.box_code || current.box_code || "rack"}</span>
          </nav>
          <section>
            <RackView scan={current} onChange={(s) => { setCurrent(s); refreshList(); }} act={act} onOpenBox={(code) => { setBox({ code }); setTab("boxes"); }} />
          </section>
        </main>
      ) : <SavedRacks reloadKey={listKey} act={act} currentId={current?.id} onOpen={show} />)}
      {tab === "table" && <SheetTab act={act} onOpenBox={(code, well) => { setBox({ code, well }); setTab("boxes"); }} />}
      {tab === "boxes" && <BoxesTab open={box} setOpen={setBox} act={act} />}
      {tab === "settings" && <SettingsTab act={act} />}
      </div>
    </div>
  );
}
