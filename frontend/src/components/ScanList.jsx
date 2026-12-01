export default function ScanList({ scans, currentId, onOpen }) {
  return (
    <aside>
      <h2>Saved racks</h2>
      {scans.length === 0 && <p className="muted">Nothing yet.</p>}
      <ul>
        {scans.map((s) => (
          <li key={s.id} className={s.id === currentId ? "sel" : ""} onClick={() => onOpen(s.id)}>
            <b>{s.box_code || "(no box code)"}</b>
            <span className={`state ${s.state}`}>{s.state}</span>
            <small>{new Date(s.created).toLocaleString()}</small>
          </li>
        ))}
      </ul>
    </aside>
  );
}
