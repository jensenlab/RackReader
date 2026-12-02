import { useState } from "react";

// every scanner state the app can tell apart: tone drives the colour, text is the pill, hint is the advice in the popover
const STATES = {
  checking: ["unknown", "Checking scanner…", "Looking for the scanner."],
  ready: ["ready", "Scanner ready", "Found and idle. Put the rack on the glass and press Scan rack."],
  scanning: ["work", "Scanning…", "A scan is in progress. Leave the rack where it is."],
  processing: ["work", "Reading tubes…", "The scan is finished and the tubes are being read."],
  waking: ["wait", "Scanner waking up…", "The scanner did not answer at first; retrying, which can take up to a minute."],
  busy: ["wait", "Scanner busy", "Another program is using the scanner. Close the scanner’s own software and any other scanning app."],
  none: ["fail", "No scanner", "No scanner found. Check that it is plugged in by USB and switched on."],
  timeout: ["fail", "Scanner error", "The scanner stopped answering. Unplug it, plug it back in, and try again."],
  failed: ["fail", "Scanner error", "The scanner reported an error."],
  unsupported: ["fail", "Scanner unsupported", "Scanning is not supported on this computer; you can still open saved images."],
  offline: ["fail offline", "RackReader not running", "The RackReader service is not running on this computer."],
  demo: ["demo", "Mock scanner", "Test mode: scans use sample images instead of a real scanner."],
};

const GLYPH = { ready: "✓", work: "●", wait: "◐", fail: "✕", unknown: "…", demo: "◇" };

export function scannerState(scanner, processing) {
  if (!scanner) return "checking";
  if (scanner.kind === "scanning" || scanner.kind === "waking") return scanner.kind;
  if (processing) return "processing";
  if (scanner.ready) return /^mock/i.test(scanner.name || "") ? "demo" : "ready";
  return STATES[scanner.kind] ? scanner.kind : "failed";
}

export default function ScannerPill({ scanner, processing, onRecheck }) {
  const [open, setOpen] = useState(false);
  const key = scannerState(scanner, processing);
  const [tone, text, hint] = STATES[key];
  const name = scanner?.ready && scanner.name ? ` · ${scanner.name}` : "";
  return (
    <span className="pillwrap">
      <button className={`pill ${tone}`} aria-expanded={open} title="Scanner status" onClick={() => setOpen(!open)}>
        <span className="dot" aria-hidden="true">{GLYPH[tone.split(" ")[0]]}</span>{text}{name}
      </button>
      {open && (
        <div className="pillpop" role="status">
          <b>{text}</b>
          <span>{hint}</span>
          {scanner?.detail && key !== "ready" && <small className="muted">{scanner.detail}</small>}
          <div className="row"><button onClick={onRecheck}>Check again</button><button onClick={() => setOpen(false)}>Close</button></div>
        </div>
      )}
    </span>
  );
}
