// Every rack scanned or opened from an image, newest first. Click a row to open it.
export default function SavedRacks({ scans, currentId, onOpen }) {
  if (!scans.length) return <p className="muted">No racks yet. Use “Scan rack” or “Open image…” at the top.</p>;
  return (
    <table className="list">
      <thead><tr><th>Rack barcode</th><th>State</th><th>Scanned</th></tr></thead>
      <tbody>
        {scans.map((s) => (
          <tr key={s.id} className={s.id === currentId ? "cur" : ""} onClick={() => onOpen(s.id)}>
            <td className="mono">{s.box_code || "(no box code)"}</td>
            <td><span className={`chip ${s.state === "confirmed" ? "ok" : ""}`}>{s.state}</span></td>
            <td>{new Date(s.created).toLocaleString()}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
