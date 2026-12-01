import { useEffect, useState } from "react";
import { api, url } from "../api";
import WellPanel from "./WellPanel";
import RackPicture from "./RackPicture";
import ImportPanel from "./ImportPanel";
import { StateChip } from "./SavedRacks";

export default function RackView({ scan, onChange, act, onOpenBox, onBack, onOpenScan, dpi }) {
  const [sel, setSel] = useState("A1");
  const [inv, setInv] = useState(null);
  const [link, setLink] = useState("");
  const [check, setCheck] = useState(null);
  const [diff, setDiff] = useState(null);
  const [importing, setImporting] = useState(false);
  const [boxName, setBoxName] = useState("");
  const [rejectWhy, setRejectWhy] = useState("");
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
  const rejected = scan.state === "rejected";
  const rescanning = scan.rescans?.some((r) => r.state === "scanning" || r.state === "processing");
  const merged = scan.state === "merged";
  const frozen = locked || rejected || merged;      // nothing on the rack can be edited
  const diffBox = link || scan.rack?.box_code || "";
  useEffect(() => {
    if (frozen || !scan.rack || !diffBox) { setDiff(null); return; }
    api.catalogDiff(scan.id, diffBox).then(setDiff).catch(() => setDiff(null));
  }, [scan.id, diffBox, frozen, scan.rack?.wells]);

  useEffect(() => { setBoxName(scan.box?.name || ""); }, [scan.id, scan.box?.name]);

  if (scan.state === "failed") return (
    <div className="notice err">Scan failed: {scan.error}{" "}
      <button onClick={() => act(api.reject(scan.id, "scan failed: " + (scan.error || ""))).then((r) => r && onChange(r))}>Reject it</button></div>
  );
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
          <input key={rack.box_code} defaultValue={rack.box_code} disabled={frozen}
                 onBlur={(e) => e.target.value !== rack.box_code && run(api.editRack(scan.id, { box_code: e.target.value }))} />
        </label>
        <label>Box name
          <input list="pending-boxes" value={boxName} disabled={frozen} placeholder="e.g. Box 05" onChange={(e) => nameBox(e.target.value)}
                 onBlur={() => boxName !== (scan.box?.name || "") && run(api.editRack(scan.id, { box_name: boxName }))} />
          <datalist id="pending-boxes">{pending.map((b) => <option key={b.barcode} value={b.name} />)}</datalist>
        </label>
        {!frozen && !boxKnown && !link && <button onClick={() => setImporting(true)} title="Upload a spreadsheet of what is in this box">Import organisms…</button>}
        {!frozen && link && <span className="ok-text small hint">Linked to the listed box “{boxName}”.</span>}
        <span className="grow" />
        <StateChip state={scan.state} />
        {locked && <button onClick={() => run(api.reopen(scan.id))}>Reopen to edit</button>}
        {rejected && <button onClick={() => run(api.reopen(scan.id))} title="Take the rejection back and review this scan again">Restore for review</button>}
        {!frozen && <button disabled={rescanning} title="Scan the same rack again (turn it 180° first if tubes were unreadable); the two scans are combined"
                            onClick={() => run(api.rescan(scan.id, dpi))}>{rescanning ? "Rescanning…" : "Rescan to fill gaps"}</button>}
        {!frozen && <button className="danger" title="Throw this whole scan out; it stays in the saved-rack log" onClick={() => toggle("reject")}>Reject scan</button>}
        {!frozen && (
          <button className="primary" disabled={blockers.length > 0} title={blockers.length ? "Fix the items listed first" : "Save this rack to the inventory"}
                  onClick={() => run(api.confirm(scan.id, "", link || null))}>Confirm rack</button>
        )}
      </div>

      {/* 2. What was found, and anything that needs a look */}
      <div className="statusrow">
        {Object.entries(rack.counts).filter(([, v]) => v).map(([k, v]) => <span key={k} className={`chip ${k}`}>{v} {COUNT[k] || k}</span>)}
        {!frozen && rack.counts.unreadable > 0 && scan.dpi < 600 && (
          <span className="muted" title="Dot-peened tube codes can be hard to read from one angle: the glare and shadows on the dots change when the rack is turned">
            Unreadable tubes? Turn the rack 180° on the glass and scan again; if that does not help, try 600 in the DPI box.
          </span>
        )}
        {rack.orientation === "unknown" && !frozen && (
          <span className="bad-text">No box code found, so A1 is assumed top-left. <button onClick={() => run(api.editRack(scan.id, { orientation: "rotated_180" }))}>Flip 180°</button></span>
        )}
        {locked && <span className="ok-text">Confirmed{scan.confirmed_by && ` by ${scan.confirmed_by}`}.</span>}
        {merged && <span className="muted">This scan was combined into an earlier scan of the same rack{scan.error ? ` (${scan.error})` : ""}. <button onClick={() => onOpenScan(scan.rescan_of)}>Open that scan</button></span>}
        {!frozen && scan.rescans?.length > 0 && <span className="muted">{scan.rescans.length} rescan{scan.rescans.length === 1 ? "" : "s"} combined. Positions filled by a rescan are marked as such; where the scans disagree the position is flagged.</span>}
        {rejected && <span className="bad-text">Rejected{scan.rejected_by && ` by ${scan.rejected_by}`}{scan.rejected && ` on ${new Date(scan.rejected).toLocaleString()}`}{scan.reject_reason && `: ${scan.reject_reason}`}. Nothing from this scan was saved to the inventory.</span>}
        {locked && <button onClick={() => onOpenBox(rack.box_code)}>Open this box in the inventory</button>}
        {locked && invConfigured && <button onClick={() => toggle("chess")}>CHESSInventory…</button>}
        {!frozen && boxKnown && <span className="muted">Known box: {scan.box.name || rack.box_code}, {scan.box.listed} positions listed.</span>}
        {!frozen && issues.length > 0 && <button className="status bad" onClick={() => toggle("issues")}>{issues.length} thing{issues.length === 1 ? "" : "s"} to look at</button>}
        {!frozen && check && issues.length === 0 && <span className="ok-text">The tubes match the box list.</span>}
        {changes > 0 && <button className="status" onClick={() => toggle("changes")}>Confirming makes {changes} change{changes === 1 ? "" : "s"} to the inventory</button>}
        <span className="grow" />
        <a className="btn" href={url.csv(scan.id)}>Download CSV</a>
        <a className="btn" href={url.json(scan.id)}>JSON</a>
        {pop === "issues" && <div className="pop"><b>To look at before confirming</b><ul className="blockers">{issues.map((b) => <li key={b}>{b}</li>)}</ul></div>}
        {pop === "reject" && (
          <div className="pop">
            <b>Reject this whole scan</b>
            <p className="muted">It stays in the saved-rack log with your reason, and nothing from it reaches the inventory. You can restore it later.</p>
            <div className="row">
              <input autoFocus value={rejectWhy} placeholder="Why? (e.g. glare, rack was loaded wrong)" onChange={(e) => setRejectWhy(e.target.value)}
                     onKeyDown={(e) => e.key === "Enter" && run(api.reject(scan.id, rejectWhy)).then(() => { setPop(""); setRejectWhy(""); })} />
              <button className="danger" onClick={() => run(api.reject(scan.id, rejectWhy)).then(() => { setPop(""); setRejectWhy(""); })}>Reject scan</button>
            </div>
          </div>
        )}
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
        <RackPicture scan={scan} sel={sel} onSelect={setSel} info={(name) => {
          const w = byWell[name];
          const why = [];
          if (w.status === "unreadable") why.push("could not be read");
          if (w.status === "suspect") why.push("the read does not look like a valid tube code");
          if (w.flags.includes("duplicate")) why.push("the same code was read in another well");
          const bad = why.length > 0;
          if (!bad) {
            const d = diff?.wells?.[name];
            const r = verdict[name]?.result;
            if (d === "differ") why.push(w.code ? "the inventory has something else at this position, or this tube is recorded elsewhere" : "the inventory has a tube at this position but none was found");
            if (check?.missing.includes(name)) why.push("the box list has a tube here but none was found");
            if (check?.unlisted.includes(name)) why.push("a tube was found where the box list has none");
            if (r && r !== "match") why.push("differs from the expected layout (" + r.replaceAll("_", " ") + ")");
          }
          const cls = bad ? "bad" : why.length ? "warn" : w.status === "empty" ? "empty" : "ok";
          const who = scan.names?.[w.code] || check?.names?.[name] || w.code;
          return { cls, title: `${name}: ${who || w.status}${why.length ? " (" + why.join("; ") + ")" : ""}` };
        }} />
        <div className="side card">
          <Legend />
          {well && <WellPanel scan={scan} name={scan.names?.[well.code] || check?.names?.[well.well]} well={well} verdict={verdict[well.well]} recorded={diff?.recorded?.[well.well]} locked={frozen}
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

// What the coloured rings on the picture mean.
function Legend() {
  return (
    <div className="ringkey">
      <span><i className="dot ok" /> Read correctly, and agrees with the inventory (or the inventory has no entry for it)</span>
      <span><i className="dot warn" /> Read correctly, but disagrees with the inventory</span>
      <span><i className="dot bad" /> Not read correctly: unreadable, an invalid code, or a duplicate</span>
      <span><i className="dot empty" /> Empty position</span>
    </div>
  );
}
