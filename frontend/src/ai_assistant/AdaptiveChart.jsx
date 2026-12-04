import React from 'react';
import {orderedTimeRows,timePosition,chartOptions} from './chartLogic.mjs';
const palette=['#16745c','#3568b5','#c47b18','#7958a6','#b45065','#427b89','#897344','#64748b'];
const format=(v,unit)=>`${Number(v).toLocaleString(undefined,{maximumFractionDigits:2})}${unit==='%'?'%':''}`;
export default function AdaptiveChart({result,chart}) {
  const rows=result.rows||[], unit=result.unit||'';
  if(!chartOptions(result).includes(chart)) return null;
  if(chart==='pie') {
    const total=rows.reduce((s,r)=>s+r.value,0); let offset=0;
    return <div style={{margin:'12px 0'}}><svg viewBox="0 0 120 120" role="img" aria-label="Share of displayed category quantities" style={{width:'min(100%,190px)',display:'block',margin:'auto'}}><circle cx="60" cy="60" r="43" fill="none" stroke="#e7efeb" strokeWidth="20"/>{rows.map((r,i)=>{const pct=r.value/total*100;const start=offset;offset+=pct;return <circle key={r.label} cx="60" cy="60" r="43" fill="none" stroke={palette[i]} strokeWidth="20" pathLength="100" strokeDasharray={`${pct} ${100-pct}`} strokeDashoffset={-start} transform="rotate(-90 60 60)"><title>{r.label}: {format(r.value,unit)} ({pct.toFixed(1)}%)</title></circle>})}<text x="60" y="58" textAnchor="middle" fontSize="13" fill="currentColor">{format(total,unit)}</text><text x="60" y="72" textAnchor="middle" fontSize="8" fill="currentColor">displayed total</text></svg><div>{rows.map((r,i)=><div key={r.label} style={{display:'flex',alignItems:'center',gap:8,margin:'6px 0'}}><span aria-hidden="true" style={{background:palette[i],width:10,height:10,borderRadius:2,flexShrink:0}}/><span style={{flex:1}}>{r.label}</span><strong>{format(r.value,unit)} ({(100*r.value/total).toFixed(1)}%)</strong></div>)}</div><small>Shares of displayed category quantities, not necessarily unique people or complete population totals.</small></div>;
  }
  if(chart==='line') {
    const data=orderedTimeRows(rows); if(!data)return null;
    const max=unit==='%'?100:Math.max(1,...data.map(r=>r.value));
    const x=r=>48+timePosition(r.label,data[0].label,data.at(-1).label)*260;
    const y=r=>145-r.value/max*116;
    return <div style={{margin:'12px 0'}}><svg viewBox="0 0 330 185" role="img" aria-label="Chronological trend of recorded values" style={{width:'100%',height:'auto'}}>{[0,.25,.5,.75,1].map(f=><g key={f}><line x1="48" x2="308" y1={145-f*116} y2={145-f*116} stroke="#dce8e3"/><text x="42" y={149-f*116} fontSize="9" fill="currentColor" textAnchor="end">{format(f*max,unit)}</text></g>)}<polyline points={data.map(r=>`${x(r)},${y(r)}`).join(' ')} fill="none" stroke="#16745c" strokeWidth="2.5"/>{data.map((r,i)=><g key={r.label}><circle cx={x(r)} cy={y(r)} r="3.5" fill="#16745c"><title>{r.label}: {format(r.value,unit)}</title></circle>{(i===0||i===data.length-1||data.length<=4)&&<text x={x(r)} y={164+(i%2)*10} textAnchor="middle" fill="currentColor" fontSize="9">{r.label}</text>}</g>)}</svg><small>Recorded periods only; missing dates are not treated as zero. Lines connect recorded observations.</small></div>;
  }
  return null;
}
