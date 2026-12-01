// The box as it lies on the scanner: letters A-H across, numbers 1-12 down, A1 at the top left,
// so it lines up with the picture of the box beside it.
export default function WellGrid({ letters = 8, numbers = 12, cell, sel, onSelect }) {
  const L = Array.from({ length: letters }, (_, i) => String.fromCharCode(65 + i));
  return (
    <div className="wgrid" style={{ gridTemplateColumns: `20px repeat(${letters}, minmax(0, 1fr))`, gridTemplateRows: `16px repeat(${numbers}, minmax(0, 1fr))` }}>
      <span />
      {L.map((l) => <b key={l}>{l}</b>)}
      {Array.from({ length: numbers }, (_, j) => [
        <b key={`n${j}`}>{j + 1}</b>,
        ...L.map((l) => {
          const well = `${l}${j + 1}`;
          const c = cell(well);
          return <div key={well} className={`wc ${c.cls || ""} ${sel === well ? "pick" : ""}`} title={c.title} onClick={() => onSelect(well)}>{c.text}</div>;
        }),
      ])}
    </div>
  );
}
