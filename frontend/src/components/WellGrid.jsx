// A plate map in the SBS layout: letters A-H down, numbers 1-12 across, A1 at the top left.
import { useState } from "react";

// cell(well) may also return movable (a tube that can be dragged) and empty (a free spot that accepts a drop); onMove(from, to) then runs.
export default function WellGrid({ letters = 8, numbers = 12, cell, sel, onSelect, onMove }) {
  const [over, setOver] = useState("");
  const L = Array.from({ length: letters }, (_, i) => String.fromCharCode(65 + i));
  return (
    <div className="wgrid" style={{ "--n": numbers, "--l": letters, gridTemplateColumns: `18px repeat(${numbers}, minmax(0, 1fr))`, gridTemplateRows: `16px repeat(${letters}, minmax(0, 1fr))` }}>
      <span />
      {Array.from({ length: numbers }, (_, j) => <b key={j}>{j + 1}</b>)}
      {L.map((l) => [
        <b key={`l${l}`}>{l}</b>,
        ...Array.from({ length: numbers }, (_, j) => {
          const well = `${l}${j + 1}`;
          const c = cell(well);
          const drag = onMove && c.movable ? { draggable: true, onDragStart: (e) => { e.dataTransfer.setData("text/well", well); onSelect(well); } } : {};
          const drop = onMove && c.empty ? {
            onDragOver: (e) => { e.preventDefault(); setOver(well); }, onDragLeave: () => setOver(""),
            onDrop: (e) => { e.preventDefault(); setOver(""); const from = e.dataTransfer.getData("text/well"); if (from && from !== well) onMove(from, well); },
          } : {};
          return <div key={well} className={`wc ${c.cls || ""} ${sel === well ? "pick" : ""} ${over === well ? "dropover" : ""} ${drag.draggable ? "movable" : ""}`} title={c.title} onClick={() => onSelect(well)} {...drag} {...drop}>{c.text}</div>;
        }),
      ])}
    </div>
  );
}
