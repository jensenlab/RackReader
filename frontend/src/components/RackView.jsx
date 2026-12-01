import { useState } from "react";
import { api, url } from "../api";
import WellPanel from "./WellPanel";

const LETTERS = "ABCDEFGH";

export default function RackView({ scan, onChange, act }) {
  const [sel, setSel] = useState("A1");
  const [overlay, setOverlay] = useState(false);
  const [expected, setExpected] = useState("");
  const [user, setUser] = useState(() => localStorage.getItem("rr-user") || "");
  const [inv, setInv] = useState(null);

  if (scan.state === "failed") return <div className="notice err">Scan failed: {scan.error}</div>;
  if (!scan.rack) return <p className="muted">{scan.state === "scanning" ? "Scanning… the flatbed takes about a minute." : "Reading barcodes…"}</p>;

  const { rack, blockers, comparison } = scan;
  const locked = scan.state === "confirmed";
  const byWell = Object.fromEntries(rack.wells.map((w) => [w.well, w]));
  const verdict = comparison?.verdict || {};
  const well = byWell[sel];
  const run = (p) => act(p).then((s) => s && onChange(s));

  return (
    <div className="rack">
      <div className="bar">
        <label>Rack barcode
          <input key={rack.box_code} defaultValue={rack.box_code} disabled={locked}
                 onBlur={(e) => e.target.value !== rack.box_code && run(api.editRack(scan.id, { box_code: e.target.value }))} />
        </label>
        <label>Orientation
          <select value={rack.orientation} disabled={locked} onChange={(e) => run(api.editRack(scan.id, { orientation: e.target.value }))}>
            <option value="normal">A1 top-left (normal)</option>
            <option value="rotated_180">Loaded 180°</option>
            {!["normal", "rotated_180"].includes(rack.orientation) && <option value={rack.orientation}>unknown: choose</option>}
          </select>
        </label>
        <span className="counts">{Object.entries(rack.counts).map(([k, v]) => <span key={k} className={`chip ${k}`}>{v} {k}</span>)}</span>
        <label className="chk"><input type="checkbox" checked={overlay} onChange={(e) => setOverlay(e.target.checked)} /> Overlay</label>
      </div>

      <div className="cols">
        <div>
          <table className="grid">
            <thead><tr><th />{Array.from({ length: 12 }, (_, j) => <th key={j}>{j + 1}</th>)}</tr></thead>
            <tbody>
              {[...LETTERS].map((L) => (
                <tr key={L}>
                  <th>{L}</th>
                  {Array.from({ length: 12 }, (_, j) => {
                    const w = byWell[`${L}${j + 1}`];
                    const v = verdict[`${L}${j + 1}`]?.result;
                    return (
                      <td key={j} className={`${w.status} ${v ? "v-" + v : ""} ${sel === w.well ? "pick" : ""} ${w.flags.includes("duplicate") ? "dup" : ""}`}
                          onClick={() => setSel(w.well)} title={`${w.well}: ${w.code || w.status}`}>
                        {w.code ? w.code.slice(-4) : w.status === "empty" ? "·" : "?"}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          <div className="legend">
            {["ok", "manual", "suspect", "unreadable", "empty"].map((s) => <span key={s} className={`chip ${s}`}>{s}</span>)}
            <small>Cells show the last 4 digits. Red outline = duplicate code.</small>
          </div>
          <img className="scanimg" src={url.image(scan.id, overlay)} alt="scan" />
        </div>

        <div className="side">
          {well && <WellPanel scan={scan} well={well} verdict={verdict[well.well]} locked={locked}
                              onEdit={(body) => run(api.editWell(scan.id, well.well, body))} />}

          <h3>Expected layout</h3>
          <textarea rows={4} placeholder={"well,code\nA1,0123456789"} value={expected} onChange={(e) => setExpected(e.target.value)} />
          <button disabled={!expected.trim()} onClick={() => run(api.setExpected(scan.id, expected))}>Compare</button>
          {comparison && (
            <p className={comparison.ok ? "ok-text" : "bad-text"}>
              {comparison.ok ? "Matches the expected layout." : Object.entries(comparison.summary).map(([k, v]) => `${v} ${k.replace("_", " ")}`).join(", ")}
            </p>
          )}

          <h3>Save</h3>
          {blockers.length > 0 && !locked && <ul className="blockers">{blockers.map((b) => <li key={b}>{b}</li>)}</ul>}
          {locked ? (
            <>
              <p className="ok-text">Confirmed {scan.confirmed_by && `by ${scan.confirmed_by}`}</p>
              <button onClick={() => run(api.reopen(scan.id))}>Reopen</button>
            </>
          ) : (
            <div className="row">
              <input placeholder="Your name" value={user} onChange={(e) => { setUser(e.target.value); localStorage.setItem("rr-user", e.target.value); }} />
              <button className="primary" disabled={blockers.length > 0} onClick={() => run(api.confirm(scan.id, user))}>Confirm rack</button>
            </div>
          )}
          <div className="row">
            <a className="btn" href={url.csv(scan.id)}>Download CSV</a>
            <a className="btn" href={url.json(scan.id)}>Download JSON</a>
          </div>

          <h3>CHESSInventory</h3>
          <button onClick={() => act(api.inventory(scan.id)).then((r) => r && setInv(r))}>Look up barcodes</button>
          {inv && <p>{inv.codes && Object.keys(inv.codes).length - inv.unknown.length} known, {inv.unknown.length} not in Inventory.</p>}
        </div>
      </div>
    </div>
  );
}
