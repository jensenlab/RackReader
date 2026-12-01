import { useEffect, useState } from "react";
import { url } from "../api";

export default function WellPanel({ scan, name, well, verdict, locked, onEdit, recorded }) {
  const [code, setCode] = useState("");
  useEffect(() => setCode(well.code), [well.well, well.code]);
  const edited = well.source === "manual";
  return (
    <div className="well">
      <h3>Well {well.well} <span className={`chip ${well.status}`}>{well.status}</span></h3>
      {name && <p><b>{name}</b></p>}
      <img src={url.well(scan.id, well.well, scan.id)} alt={`well ${well.well}`} />
      <div className="row">
        <input value={code} disabled={locked} placeholder="Type the code" onChange={(e) => setCode(e.target.value)}
               onKeyDown={(e) => e.key === "Enter" && code.trim() && onEdit({ code })} />
        <button disabled={locked || !code.trim() || code === well.code} onClick={() => onEdit({ code })}>Set</button>
      </div>
      <div className="row">
        <button disabled={locked} onClick={() => onEdit({ empty: true })}>No tube</button>
        <button disabled={locked || !edited} onClick={() => onEdit({ clear: true })}>Undo edit</button>
      </div>
      {recorded && recorded !== well.code && !locked && (
        <div className="row">
          <button onClick={() => onEdit({ code: recorded })} title="Use the tube the inventory has on record for this position">
            Accept inventory record: {recorded}
          </button>
        </div>
      )}
      {well.flags.length > 0 && <p className="bad-text">{well.flags.join(", ").replaceAll("_", " ")}</p>}
      {edited && well.scan_code && <small>Scan read: {well.scan_code}</small>}
      {verdict && verdict.result !== "match" && (
        <p className="bad-text">
          {verdict.result.replace("_", " ")}{verdict.expected && ` (expected ${verdict.expected})`}
          {verdict.elsewhere?.length > 0 && ` – found in ${verdict.elsewhere.join(", ")}`}
        </p>
      )}
    </div>
  );
}
