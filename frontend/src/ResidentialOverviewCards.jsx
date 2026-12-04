import BatchTable from './BatchTable';
import React, {useEffect, useMemo, useState} from 'react';
import {api} from './api';
import './ResidentialOverviewCards.css';

const AREAS = [
  ['wellbeing','Student Wellbeing & Support'],
  ['engagement','Family & Guardian Engagement'],
  ['dna','Behavioural Support & DNA'],
  ['home','Residential Care & Home Routines'],
  ['tbri','TBRI Implementation'],
];
const fmt = n => Number(n ?? 0).toLocaleString();
export default function ResidentialOverviewCards({token,start,end,attendanceIndicator,onOpen,onAttendanceClick}) {
 const [summary,setSummary] = useState(null);
 const [error,setError] = useState('');
 const [detail,setDetail] = useState(null);
 const [records,setRecords] = useState(null);
 useEffect(()=>{
  if(!start||!end){setSummary(null);return;}
  let active=true;setSummary(null);setError('');setDetail(null);
  api(`residential-care/summary/?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`,{token})
   .then(d=>{if(active)setSummary(d)})
   .catch(e=>{if(active)setError(e.message||'Residential summary unavailable')});
  return ()=>{active=false};
 },[token,start,end]);
 const areaMap=useMemo(()=>Object.fromEntries((summary?.area_details||[]).map(x=>[x.key,x])),[summary]);
 const open=(key,label)=>{
  if(key==='attendance') {onAttendanceClick?.();return;}
  setDetail({key,label});setRecords(null);
  // Only staff authorized by the backend will receive individual records.
  // Executives and other supervisors receive aggregate summaries, never private narratives.
  api(`residential-care/activities/?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`,{token})
   .then(d=>setRecords((d.results||[]).filter(x=>x.area===key)))
   .catch(()=>setRecords([]));
 };
 const tiles=[
  {key:'attendance',label:'Family Attendance',count:`${fmt(attendanceIndicator?.value)}%`,
   target:attendanceIndicator?.target??95,unit:'%',progress:attendanceIndicator?.value==null?null:Math.min(100,Number(attendanceIndicator.value)/Math.max(1,Number(attendanceIndicator?.target??95))*100),
   metric:'Attendance rate',description:'Existing family attendance register'},
  ...AREAS.map(([key,label])=>{
   const a=areaMap[key]||{};
   return {key,label,count:summary?.by_area?.find(x=>x.key===key)?.count??0,target:a.target,unit:a.target_unit||'',
    progress:a.progress,metric:a.metric||'Progress target not yet available',description:a.target_note||''};
  })
 ];
 const selected=detail && tiles.find(x=>x.key===detail.key);
 const selectedInfo=detail && areaMap[detail.key];
 return <section className="rc-overview" aria-label="Parental Wholeness and Residential Care overview">
  <div className="rc-overview-heading"><div><h3>Parental Wholeness / Residential Care</h3></div>
   {onOpen&&<button type="button" onClick={onOpen}>Open reporting hub</button>}</div>
  {error&&<p className="rc-overview-error" role="alert">Residential care data unavailable: {error}</p>}
  <div className="rc-overview-grid">
   {tiles.map(t=><button key={t.key} type="button" className="rc-overview-card" onClick={()=>open(t.key,t.label)} title={`View ${t.label} details`}>
    <span>{t.label}</span><strong>{t.count}</strong>
    <small>{t.metric}{t.target!=null?` · Target: ${fmt(t.target)}${t.unit}`:''}</small>
    <div className="rc-progress" aria-label={t.progress==null?'Target progress unavailable':`${Math.round(t.progress)} percent of target`}>
     <i style={{width:`${t.progress==null?0:t.progress}%`}}/>
    </div><small>{t.progress==null?'Progress awaiting approved target/data':`${Math.round(t.progress)}% of target achieved`}</small>
   </button>)}
  </div>
  {summary&&<p className="rc-overview-foot">{summary.activities} activities · {summary.completed} completed · {summary.pending} pending · {summary.follow_ups_due} follow-ups due · {summary.students_supported} students supported · {summary.families_engaged} families engaged</p>}
  {detail&&<div className="rc-modal-shade" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget)setDetail(null)}}>
   <section className="rc-modal" role="dialog" aria-modal="true" aria-label={`${detail.label} details`}>
    <div className="rc-modal-head"><div><h3>{detail.label}</h3><p>{start} to {end}</p></div><button type="button" onClick={()=>setDetail(null)}>Close</button></div>
    <div className="rc-modal-summary"><strong>{selected?.count}</strong><div><b>{selected?.metric}</b><p>{selected?.target!=null?`Target: ${fmt(selected.target)}${selected.unit}`:'No validated target available'}</p><p>{selected?.progress==null?'Progress cannot yet be calculated':`${Math.round(selected.progress)}% of target achieved`}</p></div></div>
    {selectedInfo?.target_note&&<p className="rc-modal-note">{selectedInfo.target_note}</p>}
    <h4>Breakdown by activity type</h4>
    {selectedInfo?.by_type?.length?<div className="rc-modal-table"><BatchTable><thead><tr><th>Activity</th><th>Count</th></tr></thead><tbody>{selectedInfo.by_type.map(x=><tr key={x.type}><td>{x.type}</td><td>{x.count}</td></tr>)}</tbody></BatchTable></div>:<p>No activity records in the selected period.</p>}
    <p className="rc-modal-note">{selectedInfo?`${selectedInfo.completed} completed · ${selectedInfo.pending} pending · ${selectedInfo.follow_ups_due} follow-ups due`:'The attendance detail uses the existing attendance register.'}</p>
    {records?.length>0&&<><h4>Recorded actions (authorized staff)</h4><div className="rc-modal-records">{records.map(r=><div key={r.id} className="rc-modal-record"><b>{r.activity_type}</b><small>{r.date} · {r.family||'Village-wide'} · {r.status.replaceAll('_',' ')}</small><p>{r.description}</p></div>)}</div></>}
    <div className="rc-modal-actions">{onOpen&&<button type="button" onClick={()=>{setDetail(null);onOpen()}}>Open reporting hub</button>}<button type="button" onClick={()=>setDetail(null)}>Done</button></div>
   </section>
  </div>}
 </section>;
}
