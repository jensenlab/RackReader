// Column layout and cell access shared by the read-only Table tab and the box List view.
// Organism, Strain, Media and Date are free-form columns (attributes); Notes is the description.
export const NAMED = [["Organism", "organism"], ["Strain", "strain"], ["Notes", "description"], ["Media", "media"], ["Date", "date"]];
// other headings an import may carry for the same column
export const SAME = { organism: ["organism", "species"], strain: ["strain", "strain id", "strain_id"], media: ["media", "growth media", "growth_media"],
                      date: ["date", "date stored", "date_stored", "stored", "date frozen"] };
export const attrKey = (s, want) => Object.keys(s.attributes).find((k) => (SAME[want] || [want]).includes(k.toLowerCase()));
export const cellValue = (s, key) =>
  key === "box" ? (s.rack ? s.rack_name || s.rack : "")
    : key.startsWith("a:") ? s.attributes[attrKey(s, key.slice(2).toLowerCase()) ?? key.slice(2)] ?? ""
    : key === "barcode" ? s.barcode || "" : s[key] ?? "";
export const shortCode = (code) => (code.length > 8 ? "…" + code.slice(-6) : code);

// the editable data columns, in the lab's order, then any other column the stocks carry
export function dataColumns(columns) {
  const used = new Set(Object.values(SAME).flat());
  const named = NAMED.map(([label, k]) => k === "description" ? { key: "description", label, wide: true } : { key: "a:" + label, label, wide: label !== "Date" });
  const rest = (columns || []).filter((c) => !used.has(c.toLowerCase())).map((c) => ({ key: "a:" + c, label: c }));
  return [...named, ...rest];
}

// the request body that sets one cell of a stock to text
export function cellBody(s, key, text) {
  return key.startsWith("a:") ? { attributes: { ...s.attributes, [attrKey(s, key.slice(2).toLowerCase()) ?? key.slice(2)]: text } } : { [key]: text };
}
