// ASYV Intelligence: deterministic chart selection, no external dependencies.
export function validRows(rows) {
  return Array.isArray(rows) && rows.length > 0 && rows.every(r => typeof r.label === 'string' && r.label.trim() && typeof r.value === 'number' && Number.isFinite(r.value) && r.value >= 0) && new Set(rows.map(r=>r.label)).size === rows.length;
}
function periodKey(label) {
  if (!/^\d{4}-\d{2}(?:-\d{2})?$/.test(label)) return null;
  const day=label.length===7?label+'-01':label;
  const time=Date.parse(day+'T00:00:00Z');
  return Number.isFinite(time) && new Date(time).toISOString().slice(0,10)===day ? time : null;
}
export function orderedTimeRows(rows) {
  if(!validRows(rows)||rows.length<2||rows.length>60) return null;
  if(!rows.every(r=>r.label.length===rows[0].label.length&&periodKey(r.label)!==null)) return null;
  return [...rows].sort((a,b)=>periodKey(a.label)-periodKey(b.label));
}
export function chartOptions(result) {
  const rows=result.rows;
  if(!validRows(rows)||rows.length>30 || (result.unit==='%'&&rows.some(r=>r.value>100))) return ['table'];
  const options=['bar','table'];
  if(orderedTimeRows(rows)) options.push('line');
  // Only known mutually exclusive displayed categories; never percentages/rates.
  const title=String(result.title||'').toLowerCase();
  const composition=/assessment quantities by type|project (?:progress|status)|alumni employment|student population.*gender|students by gender/.test(title);
  if(composition && result.unit!=='%' && rows.length>=2 && rows.length<=8 && rows.reduce((s,r)=>s+r.value,0)>0) options.push('pie');
  return options;
}
export function chooseChart(result) {
  if(result.output==='text') return 'text';
  if(result.output==='table') return 'table';
  const opts=chartOptions(result);
  if(opts.includes('line') && result.rows.length>=3) return 'line';
  if(opts.includes('pie')) return 'pie';
  return opts.includes('bar')?'bar':'table';
}
export function timePosition(label, first, last) {
  const a=periodKey(first), b=periodKey(last), c=periodKey(label);
  return a!==null&&b!==null&&c!==null&&b>a?(c-a)/(b-a):0;
}
