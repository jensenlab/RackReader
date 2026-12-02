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
  scans: (p = {}) => call("/scans?" + new URLSearchParams(Object.fromEntries(Object.entries(p).filter(([, v]) => v !== "" && v != null)))),
  layout: (id) => call(`/scans/${id}/layout`),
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
  confirm: (id, user, link_box) => call(`/scans/${id}/confirm`, json("POST", { user, link_box })),
  boxCheck: (id, box) => call(`/scans/${id}/box-check?box=${encodeURIComponent(box)}`),
  catalogDiff: (id, box) => call(`/scans/${id}/catalog-diff?box=${encodeURIComponent(box || "")}`),
  reject: (id, reason) => call(`/scans/${id}/reject`, json("POST", { reason })),
  rescan: (id, dpi) => call(`/scans/${id}/rescan?dpi=${dpi}`, { method: "POST" }),
  calibration: () => call("/calibration"),
  calibrationScan: () => call("/calibration/scan", { method: "POST" }),
  calibrationUpload: (file, dpi) => { const f = new FormData(); f.append("file", file); return call(`/calibration/upload?dpi=${dpi}`, { method: "POST", body: f }); },
  calibrationSave: (area) => call("/calibration", json("PUT", { area })),
  calibrationClear: () => call("/calibration", { method: "DELETE" }),
  reopen: (id) => call(`/scans/${id}/reopen`, { method: "POST" }),
  invPreview: (id) => call(`/scans/${id}/inventory`),
  invApply: (id) => call(`/scans/${id}/inventory`, { method: "POST" }),
  integration: () => call("/integration"),
  setIntegration: (body) => call("/integration", json("PUT", body)),
  testIntegration: () => call("/integration/test", { method: "POST" }),
  summary: () => call("/catalog/summary"),
  search: (q) => call(`/catalog/search?q=${encodeURIComponent(q)}`),
  browse: (path) => call(`/catalog/browse?path=${encodeURIComponent(path)}`),
  box: (code) => call(`/catalog/racks/${encodeURIComponent(code)}`),
  editBox: (code, body) => call(`/catalog/racks/${encodeURIComponent(code)}`, json("PUT", body)),
  editStock: (id, body) => call(`/catalog/stocks/${id}`, json("PUT", body)),
  newBox: (body) => call("/catalog/boxes", json("POST", body)),
  putTube: (code, well, barcode) => call(`/catalog/racks/${encodeURIComponent(code)}/tube`, json("POST", { well, barcode })),
  folders: () => call("/catalog/folders"),
  newFolder: (path) => call("/catalog/folders", json("POST", { path })),
  renameFolder: (path, new_path) => call("/catalog/folders", json("PUT", { path, new_path })),
  deleteFolder: (path) => call(`/catalog/folders?path=${encodeURIComponent(path)}`, { method: "DELETE" }),
  stocks: () => call("/catalog/stocks"),
  addStock: (body) => call("/catalog/stocks", json("POST", body)),
  deleteStock: (id) => call(`/catalog/stocks/${id}`, { method: "DELETE" }),
  importFile: (file, dry, sheet = "", box = "") => {
    const f = new FormData();
    f.append("file", file);
    return call(`/catalog/import?dry_run=${dry}&sheet=${encodeURIComponent(sheet)}&box=${encodeURIComponent(box)}`, { method: "POST", body: f });
  },
};
export const url = {
  image: (id, overlay) => `${BASE}/api/scans/${id}/image?overlay=${overlay}`,
  well: (id, well, v) => `${BASE}/api/scans/${id}/wells/${well}/image?v=${v}`,
  csv: (id) => `${BASE}/api/scans/${id}/export.csv`,
  inventoryCsv: () => `${BASE}/api/catalog/export.csv`,
  json: (id) => `${BASE}/api/scans/${id}/export.json`,
};
