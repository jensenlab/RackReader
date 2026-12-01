export default function ScanList({ scans, currentId, onOpen }) {
  return (
    <label title="Racks scanned before">Saved racks
      <select value={currentId || ""} onChange={(e) => e.target.value && onOpen(e.target.value)}>
        <option value="">{scans.length ? "Open a saved rack…" : "none yet"}</option>
        {scans.map((s) => <option key={s.id} value={s.id}>{s.box_code || "(no box code)"} · {s.state} · {new Date(s.created).toLocaleString()}</option>)}
      </select>
    </label>
  );
}
