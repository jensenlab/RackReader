async function call(path, opts = {}) {
  const r = await fetch(`/api${path}`, opts);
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
  image: (id, overlay) => `/api/scans/${id}/image?overlay=${overlay}`,
  well: (id, well, v) => `/api/scans/${id}/wells/${well}/image?v=${v}`,
  csv: (id) => `/api/scans/${id}/export.csv`,
  json: (id) => `/api/scans/${id}/export.json`,
};
