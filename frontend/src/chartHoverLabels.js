// ASYV MIS shared chart hover labels. No third-party dependencies.
// Adds mouse, keyboard and touch-friendly details to the application's
// custom SVG charts and target achievement bars. Does not change chart data.
import './chartHoverLabels.css';

const TOOLTIP_ID = 'asyv-shared-chart-tooltip';
let tooltip;
let previousPoint;
let previousFocus;

function getTooltip() {
  if (tooltip) return tooltip;
  tooltip = document.createElement('div');
  tooltip.id = TOOLTIP_ID;
  tooltip.className = 'asyv-chart-tooltip';
  tooltip.setAttribute('role', 'tooltip');
  tooltip.setAttribute('aria-hidden', 'true');
  document.body.appendChild(tooltip);
  return tooltip;
}
function textOf(node) { return node?.textContent?.trim() || ''; }
function svgTitle(node) {
  // Only direct SVG <title> children, not an unrelated chart title.
  return textOf(Array.from(node?.children || []).find(x => x.localName === 'title'));
}
function pointScreenPosition(svg, point) {
  const matrix = svg.getScreenCTM?.();
  if (!matrix) return null;
  const x = Number(point.getAttribute('cx'));
  const y = Number(point.getAttribute('cy'));
  if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
  return {x: matrix.a*x + matrix.c*y + matrix.e, y: matrix.b*x + matrix.d*y + matrix.f};
}
function nearestPoint(svg, clientX, clientY) {
  let best = null;
  for (const node of svg.querySelectorAll('circle')) {
    const label = node.getAttribute('data-chart-tooltip') || svgTitle(node);
    if (!label) continue;
    const pos = pointScreenPosition(svg, node);
    if (!pos) continue;
    const d = Math.hypot(pos.x-clientX,pos.y-clientY);
    if (!best || d < best.distance) best = {node, label, distance:d};
  }
  return best && best.distance <= 32 ? best : null;
}
function departmentBarInfo(target, svg) {
  if (!svg.getAttribute('aria-label')?.toLowerCase().includes('department performance score comparison')) return null;
  const row = target.closest('g');
  if (!row || !row.querySelector('rect')) return null;
  const labels = Array.from(row.children).filter(x=>x.localName==='text');
  if (labels.length < 2) return null;
  const name = textOf(labels[0]);
  const value = textOf(labels[labels.length-1]);
  return name && value ? {node:target,label:`${name}: ${value}`} : null;
}
function findDatum(target, x, y) {
  if (!(target instanceof Element)) return null;
  const explicit = target.closest('[data-chart-tooltip]');
  if (explicit?.getAttribute('data-chart-tooltip')) return {node:explicit,label:explicit.getAttribute('data-chart-tooltip')};

  const achievement = target.closest('.perf-achievement');
  if (achievement) {
    const name = textOf(achievement.querySelector('span'));
    const value = textOf(achievement.querySelector('strong'));
    if (name && value) return {node:achievement,label:`${name}: ${value}`};
  }

  const svg = target.closest('svg.perf-trend, svg[data-chart]');
  if (!svg) return null;
  // Prefer a native SVG title when the hovered object carries one.
  const direct = svgTitle(target);
  if (direct) return {node:target,label:direct};
  const bar = departmentBarInfo(target,svg);
  if (bar) return bar;
  return nearestPoint(svg,x,y);
}
function clearPoint() {
  if (previousPoint) previousPoint.classList.remove('asyv-chart-active-point');
  previousPoint = null;
}
function hide() {
  if (tooltip) { tooltip.classList.remove('is-visible'); tooltip.setAttribute('aria-hidden','true'); }
  clearPoint();
}
function show(datum,x,y) {
  if (!datum?.label) {hide();return;}
  const el=getTooltip();
  el.textContent=datum.label;
  el.setAttribute('aria-hidden','false');
  el.classList.add('is-visible');
  if (previousPoint !== datum.node) {
    clearPoint();
    previousPoint=datum.node;
    if (previousPoint?.matches?.('circle')) previousPoint.classList.add('asyv-chart-active-point');
  }
  const bounds=el.getBoundingClientRect();
  const left=Math.max(8,Math.min(window.innerWidth-bounds.width-8,x+14));
  const above=y-bounds.height-14;
  const top=above>=8?above:Math.min(window.innerHeight-bounds.height-8,y+18);
  el.style.left=`${left}px`;
  el.style.top=`${Math.max(8,top)}px`;
}
function update(e) {
  const datum=findDatum(e.target,e.clientX,e.clientY);
  if (datum) show(datum,e.clientX,e.clientY); else hide();
}
function onFocus(e) {
  if (!(e.target instanceof Element)) return;
  const node=e.target;
  if (!node.matches('[data-chart-tooltip], .perf-achievement, circle[tabindex], rect[tabindex]')) return;
  const r=node.getBoundingClientRect();
  const datum=findDatum(node,r.left+r.width/2,r.top+r.height/2);
  if (datum) {previousFocus=node;show(datum,r.left+r.width/2,r.top+r.height/2);}
}
function setup() {
  if (typeof window==='undefined' || window.__asyvChartHoverInstalled) return;
  window.__asyvChartHoverInstalled=true;
  document.addEventListener('pointermove',update,{passive:true});
  document.addEventListener('pointerdown',e=>{
    if (e.pointerType !== 'touch') return;
    const datum=findDatum(e.target,e.clientX,e.clientY);
    if (datum) show(datum,e.clientX,e.clientY); else hide();
  },{passive:true});
  document.addEventListener('focusin',onFocus);
  document.addEventListener('focusout',e=>{if (e.target===previousFocus){previousFocus=null;hide();}});
  document.addEventListener('keydown',e=>{if(e.key==='Escape')hide();});
  window.addEventListener('scroll',hide,{passive:true,capture:true});
}
setup();
