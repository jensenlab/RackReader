import { useEffect, useState } from "react";
import { api, url } from "../api";

// The picture of the box, A1 top left, with a ring drawn on every position. Click a ring to select that well; problems stand out by colour.
export default function RackPicture({ scan, sel, onSelect, info }) {
  const [lay, setLay] = useState(null);
  const sig = `${scan.rack.orientation}-${Object.entries(scan.rack.counts).map(([k, n]) => k + n).join("-")}`;
  useEffect(() => { api.layout(scan.id).then(setLay).catch(() => setLay(null)); }, [scan.id, sig]);
  if (!lay) return <div className="picwrap card pic" style={{ "--ar": 1.5 }} />;
  const move = (e) => {
    const m = /^([A-Z]+)(\d+)$/.exec(sel || "A1"), step = { ArrowRight: [0, 1], ArrowLeft: [0, -1], ArrowDown: [1, 0], ArrowUp: [-1, 0] }[e.key];
    if (!m || !step) return;
    e.preventDefault();
    const next = String.fromCharCode(m[1].charCodeAt(0) + step[0]) + (+m[2] + step[1]);
    if (lay.points[next]) onSelect(next);
  };
  const ring = (well, [x, y]) => {
    const i = info(well);
    return (
      <circle key={well} cx={x} cy={y} r={lay.radius} className={`ring ${i.cls} ${sel === well ? "pick" : ""}`} onClick={() => onSelect(well)}>
        <title>{i.title}</title>
      </circle>
    );
  };
  const entries = Object.entries(lay.points);
  return (
    <div className="picwrap card pic" style={{ "--ar": lay.width / lay.height }} tabIndex={0} onKeyDown={move}>
      <svg viewBox={`0 0 ${lay.width} ${lay.height}`} preserveAspectRatio="xMidYMin meet" role="img" aria-label="the box, A1 at the top left">
        <image href={url.image(scan.id, false) + `&v=${encodeURIComponent(sig)}`} width={lay.width} height={lay.height} />
        {entries.filter(([w]) => w !== sel).map(([w, p]) => ring(w, p))}
        {sel && lay.points[sel] && ring(sel, lay.points[sel])}
      </svg>
    </div>
  );
}
