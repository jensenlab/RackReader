import { useEffect, useState } from "react";
import { api, url } from "../api";
import WellPanel from "./WellPanel";
import WellGrid from "./WellGrid";
import ImportPanel from "./ImportPanel";
import { StateChip } from "./SavedRacks";

export default function RackView({ scan, onChange, act, onOpenBox, onBack }) {
  const [sel, setSel] = useState("A1");
  const [overlay, setOverlay] = useState(false);
  const [inv, setInv] = useState(null);
  const [link, setLink] = useState("");
  const [check, setCheck] = useState(null);
  const [diff, setDiff] = useState(null);
  const [importing, setImporting] = useState(false);
  const [boxName, setBoxName] = useState("");
  const [pop, setPop] = useState("");           // which popover above the save bar is open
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

  const issues = [...blockers, ...(check && !locked ? [
    ...(check.missing.length ? [`The list has tubes, but none was found at: ${check.missing.join(", ")}`] : []),
    ...(check.unlisted.length ? [`A tube was found where the list has none: ${check.unlisted.join(", ")}`] : []),
  ] : [])];
  const changes = diff && !locked ? diff.changes : 0;
  const toggle = (k) => setPop(pop === k ? "" : k);
  const pending = scan.pending_boxes || [];
  // typing the name of a box that came from a spreadsheet links this rack to it
  const nameBox = (v) => { setBoxName(v); setLink((pending.find((p) => p.name.toLowerCase() === v.trim().toLowerCase()) || {}).barcode || ""); };
  const COUNT = { ok: "tubes read", manual: "typed by hand", empty: "empty positions", suspect: "uncertain reads", unreadable: "unreadable" };
  const total = rack.wells.length;

  return (
    <div className="rack">
      {/* 1. Which rack is this, and the one thing to do with it */}
      <div className="bar rackhead">
        <button className="back" title="Back to the list of saved racks" onClick={onBack}>‹ Saved racks</button>
        <label>Rack barcode
          <input key={rack.box_code} defaultValue={rack.box_code} disabled={locked}
                 onBlur={(e) => e.target.value !== rack.box_code && run(api.editRack(scan.id, { box_code: e.target.value }))} />
        </label>
        <label>Box name
          <input list="pending-boxes" value={boxName} disabled={locked} placeholder="e.g. Box 05" onChange={(e) => nameBox(e.target.value)}
                 onBlur={() => boxName !== (scan.box?.name || "") && run(api.editRack(scan.id, { box_name: boxName }))} />
          <datalist id="pending-boxes">{pending.map((b) => <option key={b.barcode} value={b.name} />)}</datalist>
        </label>
        {!locked && !boxKnown && !link && <button onClick={() => setImporting(true)} title="Upload a spreadsheet of what is in this box">Import organisms…</button>}
        {!locked && link && <span className="ok-text small hint">Linked to the listed box “{boxName}”.</span>}
        <span className="grow" />
        <StateChip state={scan.state} />
        {locked ? (
          <button onClick={() => run(api.reopen(scan.id))}>Reopen to edit</button>
        ) : (
          <button className="primary" disabled={blockers.length > 0} title={blockers.length ? "Fix the items listed first" : "Save this rack to the inventory"}
                  onClick={() => run(api.confirm(scan.id, "", link || null))}>Confirm rack</button>
        )}
      </div>

      {/* 2. What was found, and anything that needs a look */}
      <div className="statusrow">
        {Object.entries(rack.counts).filter(([, v]) => v).map(([k, v]) => <span key={k} className={`chip ${k}`}>{v} {COUNT[k] || k}</span>)}
        {rack.orientation === "unknown" && !locked && (
          <span className="bad-text">No box code found, so A1 is assumed top-left. <button onClick={() => run(api.editRack(scan.id, { orientation: "rotated_180" }))}>Flip 180°</button></span>
        )}
        {locked && <span className="ok-text">Confirmed{scan.confirmed_by && ` by ${scan.confirmed_by}`}.</span>}
        {locked && <button onClick={() => onOpenBox(rack.box_code)}>Open this box in the inventory</button>}
        {locked && invConfigured && <button onClick={() => toggle("chess")}>CHESSInventory…</button>}
        {!locked && boxKnown && <span className="muted">Known box: {scan.box.name || rack.box_code}, {scan.box.listed} positions listed.</span>}
        {!locked && issues.length > 0 && <button className="status bad" onClick={() => toggle("issues")}>{issues.length} thing{issues.length === 1 ? "" : "s"} to look at</button>}
        {!locked && check && issues.length === 0 && <span className="ok-text">The tubes match the box list.</span>}
        {changes > 0 && <button className="status" onClick={() => toggle("changes")}>Confirming makes {changes} change{changes === 1 ? "" : "s"} to the inventory</button>}
        <span className="grow" />
        <label className="chk"><input type="checkbox" checked={overlay} onChange={(e) => setOverlay(e.target.checked)} /> Show read results on the picture</label>
        <a className="btn" href={url.csv(scan.id)}>Download CSV</a>
        <a className="btn" href={url.json(scan.id)}>JSON</a>
        {pop === "issues" && <div className="pop"><b>To look at before confirming</b><ul className="blockers">{issues.map((b) => <li key={b}>{b}</li>)}</ul></div>}
        {pop === "changes" && diff && <div className="pop"><InventoryDiff diff={diff} /></div>}
        {pop === "chess" && (
          <div className="pop">
            <b>CHESSInventory</b>
            <p className="muted">Moves each tube into this rack’s container on the CHESSInventory server.</p>
            <div className="row">
              <button onClick={() => act(api.invPreview(scan.id)).then((r) => r && setInv({ plan: r }))}>Preview moves</button>
              <button className="primary" disabled={!inv?.plan?.summary?.move} onClick={() => act(api.invApply(scan.id)).then((r) => r && setInv(r))}>
                Move {inv?.plan?.summary?.move || 0} tubes
              </button>
            </div>
            {inv && <p>{Object.entries(inv.plan.summary).map(([k, v]) => `${v} ${k.replace("_", " ")}`).join(", ")}{inv.moved !== undefined && ` · moved ${inv.moved}`}</p>}
            {inv?.failed?.length > 0 && <ul className="blockers">{inv.failed.map((f) => <li key={f.code}>{f.code}: {f.error}</li>)}</ul>}
          </div>
        )}
      </div>

      {/* 3. Review: the plate map, the picture, and the selected well */}
      <div className="rackcols">
        <div className="leftcol">
          <div className="wells card">
            <WellGrid sel={sel} onSelect={setSel} cell={(name) => {
              const w = byWell[name];
              const v = verdict[name]?.result;
              const cls = [w.status, check && (check.missing.includes(name) ? "v-missing" : check.unlisted.includes(name) ? "v-unexpected" : ""),
                           v ? "v-" + v : "", w.flags.includes("duplicate") ? "dup" : ""].join(" ");
              return { cls, title: `${name}: ${scan.names?.[w.code] || check?.names?.[name] || w.code || w.status}`,
                       text: w.code ? w.code.slice(-4) : w.status === "empty" ? "·" : "?" };
            }} />
          </div>
          <div className="pic card"><img src={url.image(scan.id, overlay) + `&v=${rack.orientation}-${JSON.stringify(rack.counts)}`} alt="the box, A1 at top left" /></div>
        </div>
        <div className="side card">
          {well && <WellPanel scan={scan} name={scan.names?.[well.code] || check?.names?.[well.well]} well={well} verdict={verdict[well.well]} locked={locked}
                              onEdit={(body) => run(api.editWell(scan.id, well.well, body))} />}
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
