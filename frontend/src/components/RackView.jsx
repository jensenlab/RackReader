import { useEffect, useState } from "react";
import { api, url } from "../api";
import WellPanel from "./WellPanel";
import WellGrid from "./WellGrid";
import ImportPanel from "./ImportPanel";

export default function RackView({ scan, onChange, act, onOpenBox }) {
  const [sel, setSel] = useState("A1");
  const [overlay, setOverlay] = useState(false);
  const [expected, setExpected] = useState("");
  const [user, setUser] = useState(() => localStorage.getItem("rr-user") || "");
  const [inv, setInv] = useState(null);
  const [link, setLink] = useState("");
  const [check, setCheck] = useState(null);
  const [diff, setDiff] = useState(null);
  const [importing, setImporting] = useState(false);
  const [boxName, setBoxName] = useState("");
  const [invConfigured, setInvConfigured] = useState(false);
  useEffect(() => { api.integration().then((c) => setInvConfigured(c.configured)).catch(() => {}); }, []);

  const boxKnown = scan.box?.known;
  const wantCheck = scan.rack && (link || boxKnown);
  useEffect(() => {
    if (!wantCheck) { setCheck(null); return; }
    api.boxCheck(scan.id, link).then(setCheck).catch(() => setCheck(null));
  }, [scan.id, link, wantCheck, scan.rack?.wells]);

  const locked = scan.state === "confirmed";
  const diffBox = link || scan.rack?.box_code || "";
  useEffect(() => {
    if (locked || !scan.rack || !diffBox) { setDiff(null); return; }
    api.catalogDiff(scan.id, diffBox).then(setDiff).catch(() => setDiff(null));
  }, [scan.id, diffBox, locked, scan.rack?.wells]);

  useEffect(() => { setBoxName(scan.box?.name || ""); }, [scan.id, scan.box?.name]);

  if (scan.state === "failed") return <div className="notice err">Scan failed: {scan.error}</div>;
  if (!scan.rack) return <p className="muted">{scan.state === "scanning" ? "Scanning… the flatbed takes about a minute." : "Reading barcodes…"}</p>;

  const { rack, blockers, comparison } = scan;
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
        <label>Box name
          <input value={boxName} disabled={locked} placeholder="e.g. Box 05" onChange={(e) => setBoxName(e.target.value)}
                 onBlur={() => boxName !== (scan.box?.name || "") && run(api.editRack(scan.id, { box_name: boxName }))} />
        </label>
        <span className="counts">{Object.entries(rack.counts).map(([k, v]) => <span key={k} className={`chip ${k}`}>{v} {k}</span>)}</span>
        <label className="chk"><input type="checkbox" checked={overlay} onChange={(e) => setOverlay(e.target.checked)} /> Overlay</label>
        {rack.orientation === "unknown" && !locked && (
          <span className="bad-text small">No box code found, so A1 is assumed top-left.{" "}
            <button onClick={() => run(api.editRack(scan.id, { orientation: "rotated_180" }))}>Flip 180°</button></span>
        )}
      </div>

      <div className="rackcols">
        <div className="leftcol">
          <div className="wells">
            <WellGrid sel={sel} onSelect={setSel} cell={(name) => {
              const w = byWell[name];
              const v = verdict[name]?.result;
              const cls = [w.status, check && (check.missing.includes(name) ? "v-missing" : check.unlisted.includes(name) ? "v-unexpected" : ""),
                           v ? "v-" + v : "", w.flags.includes("duplicate") ? "dup" : ""].join(" ");
              return { cls, title: `${name}: ${scan.names?.[w.code] || check?.names?.[name] || w.code || w.status}`,
                       text: w.code ? w.code.slice(-4) : w.status === "empty" ? "·" : "?" };
            }} />
          </div>
          <div className="pic"><img src={url.image(scan.id, overlay) + `&v=${rack.orientation}-${JSON.stringify(rack.counts)}`} alt="the box, A1 at top left" /></div>
        </div>

        <div className="side">
          {well && <WellPanel scan={scan} name={scan.names?.[well.code] || check?.names?.[well.well]} well={well} verdict={verdict[well.well]} locked={locked}
                              onEdit={(body) => run(api.editWell(scan.id, well.well, body))} />}

          <details className="expect">
          <summary>Expected layout (optional)</summary>
          <textarea rows={4} placeholder={"well,code\nA1,0123456789"} value={expected} onChange={(e) => setExpected(e.target.value)} />
          <button disabled={!expected.trim()} onClick={() => run(api.setExpected(scan.id, expected))}>Compare</button>
          {comparison && (
            <p className={comparison.ok ? "ok-text" : "bad-text"}>
              {comparison.ok ? "Matches the expected layout." : Object.entries(comparison.summary).map(([k, v]) => `${v} ${k.replace("_", " ")}`).join(", ")}
            </p>
          )}
          </details>

          <h3>Save</h3>
          {!locked && scan.box && !boxKnown && (
            <label>Which box is this?
              <select value={link} onChange={(e) => setLink(e.target.value)}>
                <option value="">A new box (not in any list)</option>
                {(scan.pending_boxes || []).map((b) => <option key={b.barcode} value={b.barcode}>{b.name} (listed, {b.stocks} positions)</option>)}
              </select>
            </label>
          )}
          {!locked && !boxKnown && <button onClick={() => setImporting(true)}>Import an organism list for this box…</button>}
          {!locked && boxKnown && <p className="muted small">Known box: {scan.box.name || rack.box_code}, {scan.box.listed} positions listed.</p>}
          {check && (check.missing.length > 0 || check.unlisted.length > 0) && !locked && (
            <div className="bad-text small">
              {check.missing.length > 0 && <p>The list has tubes, but none was found at: {check.missing.join(", ")} (dashed red).</p>}
              {check.unlisted.length > 0 && <p>A tube was found where the list has none: {check.unlisted.join(", ")} (dashed red).</p>}
            </div>
          )}
          {check && check.missing.length === 0 && check.unlisted.length === 0 && !locked && <p className="ok-text small">The tubes found match the positions in the list.</p>}
          {diff && diff.changes > 0 && !locked && <InventoryDiff diff={diff} />}
          {blockers.length > 0 && !locked && <ul className="blockers">{blockers.map((b) => <li key={b}>{b}</li>)}</ul>}
          {locked ? (
            <>
              <p className="ok-text">Confirmed {scan.confirmed_by && `by ${scan.confirmed_by}`}</p>
              <button onClick={() => run(api.reopen(scan.id))}>Reopen</button>
            </>
          ) : (
            <div className="row">
              <input placeholder="Your name" value={user} onChange={(e) => { setUser(e.target.value); localStorage.setItem("rr-user", e.target.value); }} />
              <button className="primary" disabled={blockers.length > 0} onClick={() => run(api.confirm(scan.id, user, link || null))}>Confirm rack</button>
            </div>
          )}
          <div className="row">
            <a className="btn" href={url.csv(scan.id)}>Download CSV</a>
            <a className="btn" href={url.json(scan.id)}>Download JSON</a>
          </div>

          {locked && (
            <>
              <p><button onClick={() => onOpenBox(rack.box_code)}>Open this box in the inventory</button></p>
              {invConfigured && (
                <>
                  <h3>CHESSInventory</h3>
                  <p className="muted small">Moves each tube into this rack’s container on the CHESSInventory server.</p>
                  <div className="row">
                    <button onClick={() => act(api.invPreview(scan.id)).then((r) => r && setInv({ plan: r }))}>Preview moves</button>
                    <button className="primary" disabled={!inv?.plan?.summary?.move} onClick={() => act(api.invApply(scan.id)).then((r) => r && setInv(r))}>
                      Move {inv?.plan?.summary?.move || 0} tubes
                    </button>
                  </div>
                  {inv && <p>{Object.entries(inv.plan.summary).map(([k, v]) => `${v} ${k.replace("_", " ")}`).join(", ")}
                    {inv.moved !== undefined && ` · moved ${inv.moved}`}</p>}
                  {inv?.failed?.length > 0 && <ul className="blockers">{inv.failed.map((f) => <li key={f.code}>{f.code}: {f.error}</li>)}</ul>}
                </>
              )}
            </>
          )}
        </div>
      </div>
      {importing && (
        <div className="modal" onClick={() => setImporting(false)}>
          <div className="modalbox" onClick={(e) => e.stopPropagation()}>
            <ImportPanel act={act} compact box={boxName} onDone={(r, name) => {
              setImporting(false);
              act(api.scan(scan.id)).then((fresh) => {
                if (!fresh) return;
                const b = (fresh.pending_boxes || []).find((p) => p.name === name);
                if (b) setLink(b.barcode);
                onChange(fresh);
              });
            }} />
            <button onClick={() => setImporting(false)}>Close</button>
          </div>
        </div>
      )}
    </div>
  );
}


function InventoryDiff({ diff }) {
  const groups = [
    ["moved_within", "Moved inside this box", (r) => `${r.name || r.code}: ${r.from} → ${r.to}`],
    ["moved_in", "Moved here from another box", (r) => `${r.name || r.code}: ${r.from_box} ${r.from} → ${r.to}`],
    ["returned", "Back in a box", (r) => `${r.name || r.code} → ${r.to}`],
    ["attached", "Listed positions that got their tube", (r) => `${r.name || r.code} at ${r.to}`],
    ["new", "New tubes (not in the inventory yet)", (r) => `${r.code} at ${r.to}`],
    ["removed", "No longer in this box", (r) => `${r.name || r.code} (was ${r.from})`],
  ];
  return (
    <div className="diff small">
      <b>Confirming will update the inventory ({diff.changes} change{diff.changes === 1 ? "" : "s"}):</b>
      {groups.filter(([k]) => diff[k].length).map(([k, title, fmt]) => (
        <details key={k} open={diff[k].length <= 6}>
          <summary>{title} ({diff[k].length})</summary>
          <ul>{diff[k].map((r, i) => <li key={i}>{fmt(r)}</li>)}</ul>
        </details>
      ))}
    </div>
  );
}
