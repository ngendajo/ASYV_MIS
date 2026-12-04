// Phase 18 structured tables
export function structuredTable(result) {
  const t=result.structured_table;
  if (!t || !Array.isArray(t.columns) || !t.columns.length || !Array.isArray(t.records)) return null;
  if (!t.columns.every(c=>typeof c.key==='string' && typeof c.label==='string')) return null;
  return t;
}
export function tableRows(result) {
  const t=structuredTable(result);
  return t ? [t.columns.map(c=>c.label),...t.records.map(r=>t.columns.map(c=>r[c.key]??''))] : null;
}
