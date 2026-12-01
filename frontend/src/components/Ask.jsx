import { useState } from "react";

// An in-page yes/no question (the browser's own confirm() is blocked in some embedded windows).
// const [ask, dialog] = useAsk();  ask("Delete it?", "Delete").then((yes) => ...);  render {dialog} somewhere.
export function useAsk() {
  const [q, setQ] = useState(null);
  const ask = (text, yes = "OK") => new Promise((resolve) => setQ({ text, yes, resolve }));
  const done = (v) => { q.resolve(v); setQ(null); };
  const dialog = q && (
    <div className="modal" onClick={() => done(false)}>
      <div className="modalbox small" onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.key === "Escape" && done(false)}>
        <p>{q.text}</p>
        <div className="row"><button autoFocus className="primary" onClick={() => done(true)}>{q.yes}</button><button onClick={() => done(false)}>Cancel</button></div>
      </div>
    </div>
  );
  return [ask, dialog];
}
