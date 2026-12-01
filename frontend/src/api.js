// Served by the RackReader service itself: same origin. Served from GitHub Pages: talk to the service on this computer.
const local = ["localhost", "127.0.0.1"].includes(location.hostname);
export const BASE = import.meta.env.VITE_API_BASE ?? (local ? "" : "http://127.0.0.1:8000");

async function call(path, opts = {}) {
  let r;
  try {
    r = await fetch(`${BASE}/api${path}`, opts);
  } catch {
    throw new Error("OFFLINE");
  }
  if (!r.ok) {
    let msg = r.statusText;
    try {
      const b = await r.json();
      const d = b.detail ?? b;
      msg = typeof d === "string" ? d : [d.message, ...(d.blockers || [])].filter(Boolean).join(": ");
    } catch { /* keep statusText */ }
    throw new Error(msg);
  }
  return r.json();
}
const json = (method, body) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  config: () => call("/config"),
  scanner: () => call("/scanner"),
  scans: () => call("/scans"),
  scan: (id) => call(`/scans/${id}`),
  startScan: (dpi) => call(`/scans?dpi=${dpi}`, { method: "POST" }),
  upload: (file, dpi) => {
    const f = new FormData();
    f.append("file", file);
    return call(`/scans/upload?dpi=${dpi}`, { method: "POST", body: f });
  },
  editWell: (id, well, body) => call(`/scans/${id}/wells/${well}`, json("PATCH", body)),
  editRack: (id, body) => call(`/scans/${id}`, json("PATCH", body)),
  setExpected: (id, text) => call(`/scans/${id}/expected`, json("PUT", { text })),
  confirm: (id, user) => call(`/scans/${id}/confirm`, json("POST", { user })),
  reopen: (id) => call(`/scans/${id}/reopen`, { method: "POST" }),
  inventory: (id) => call(`/scans/${id}/inventory`),
};
export const url = {
  image: (id, overlay) => `${BASE}/api/scans/${id}/image?overlay=${overlay}`,
  well: (id, well, v) => `${BASE}/api/scans/${id}/wells/${well}/image?v=${v}`,
  csv: (id) => `${BASE}/api/scans/${id}/export.csv`,
  json: (id) => `${BASE}/api/scans/${id}/export.json`,
};
