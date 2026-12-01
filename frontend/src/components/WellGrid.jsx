// A plate map in the SBS layout: letters A-H down, numbers 1-12 across, A1 at the top left.
export default function WellGrid({ letters = 8, numbers = 12, cell, sel, onSelect }) {
  const L = Array.from({ length: letters }, (_, i) => String.fromCharCode(65 + i));
  return (
    <div className="wgrid" style={{ gridTemplateColumns: `18px repeat(${numbers}, minmax(0, 1fr))`, gridTemplateRows: `16px repeat(${letters}, minmax(0, 1fr))` }}>
      <span />
      {Array.from({ length: numbers }, (_, j) => <b key={j}>{j + 1}</b>)}
      {L.map((l) => [
        <b key={`l${l}`}>{l}</b>,
        ...Array.from({ length: numbers }, (_, j) => {
          const well = `${l}${j + 1}`;
          const c = cell(well);
          return <div key={well} className={`wc ${c.cls || ""} ${sel === well ? "pick" : ""}`} title={c.title} onClick={() => onSelect(well)}>{c.text}</div>;
        }),
      ])}
    </div>
  );
}
