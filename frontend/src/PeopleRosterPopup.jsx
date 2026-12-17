import HistoricalAcademicRecords from './HistoricalAcademicRecords';
import BatchTable from './BatchTable';
import CRCAlumniEditor from './CRCAlumniEditor';
// ASYV_ADMISSIONS_AND_PHOTOS_V1: profile images appear immediately after No.
// ASYV_EXEC_DROPPED_DECEASED_V1: deceased includes graduated alumni and other student statuses.
import React, {useState, useEffect, useRef} from 'react';
import {createPortal} from 'react-dom';
import {api} from './api';
import './KPIPopup.css';

export default function PeopleRosterPopup({token,scope,title,weekStart,weekEnd,term,onClose,allowAlumniEdit=false}) {
  const [selectedAlumni,setSelectedAlumni]=useState(null);
  const [rows,setRows]=useState([]), [count,setCount]=useState(0), [summary,setSummary]=useState(null);
  const [query,setQuery]=useState(''), [debounced,setDebounced]=useState('');
  // ASYV_LEAP_ABSENT_DRILLDOWN_V1: switch the modal to the unique-absentees list.
  const [absentView,setAbsentView]=useState(false);
  const activeScope=absentView?'leap_absent':scope;
  const showAbsent=()=>{setAbsentView(true);setQuery('')};
  const backToRoster=()=>{setAbsentView(false);setQuery('')};
  const [loading,setLoading]=useState(false), [more,setMore]=useState(false), [error,setError]=useState('');
  const requestNum=useRef(0), scrollRef=useRef(null), busyRef=useRef(false);
  useEffect(()=>{const timer=setTimeout(()=>setDebounced(query),250);return()=>clearTimeout(timer)},[query]);
  useEffect(()=>{const handler=e=>{if(e.key==='Escape'){if(selectedAlumni){e.stopPropagation();setSelectedAlumni(null)}else onClose()}};document.addEventListener('keydown',handler);return()=>document.removeEventListener('keydown',handler)},[onClose,selectedAlumni]);
  const makeUrl=(offset)=>`program-performance/people-popup/?${new URLSearchParams({scope:activeScope,q:debounced,start:weekStart||'',end:weekEnd||'',term:term||'',offset:String(offset)})}`;
  useEffect(()=>{
    let live=true; const id=++requestNum.current;busyRef.current=true;setRows([]);setCount(0);setSummary(null);setLoading(true);setError('');setMore(false);
    if(scrollRef.current)scrollRef.current.scrollTop=0;
    api(makeUrl(0),{token}).then(x=>{if(live&&id===requestNum.current){setRows(x.results||[]);setCount(x.total||0);setSummary(x.summary||null);setMore(!!x.has_more)}})
     .catch(e=>{if(live&&id===requestNum.current)setError(e.message||String(e))})
     .finally(()=>{if(live&&id===requestNum.current){setLoading(false);busyRef.current=false}});
    return()=>{live=false};
  },[token,activeScope,weekStart,weekEnd,term,debounced]);
  const loadMore=()=>{
    if(!more||busyRef.current)return;
    busyRef.current=true;setLoading(true);const id=requestNum.current;
    api(makeUrl(rows.length),{token}).then(x=>{if(id===requestNum.current){setRows(old=>[...old,...(x.results||[])]);setMore(!!x.has_more)}})
     .catch(e=>{if(id===requestNum.current)setError(e.message||String(e))})
     .finally(()=>{if(id===requestNum.current){busyRef.current=false;setLoading(false)}});
  };
  const onScroll=e=>{const t=e.currentTarget;if(t.scrollHeight-t.scrollTop-t.clientHeight<150)loadMore()};
  const leap=activeScope.startsWith('leap_');
  const showClass=!['alumni','dropped','deceased'].includes(activeScope);
  return createPortal(<div className="kpi-popup-overlay" onMouseDown={e=>{if(e.target===e.currentTarget)onClose()}}>
   <section className="kpi-popup" role="dialog" aria-modal="true" aria-label={title||'Student list'} style={{maxWidth:1250,width:'96vw'}}>
    <header className="kpi-popup-header"><div>{absentView&&<button type="button" className="perf-alt" onClick={backToRoster} style={{marginBottom:8}}>← Back to LEAP summary</button>}<h2>{absentView?'Absent LEAP students (unique)':(title||'Student list')}</h2>{leap&&<p className="perf-muted">Reporting period: {weekStart} to {weekEnd} · Unique students</p>}</div><button type="button" className="perf-alt" onClick={onClose}>✕ Close</button></header>
    {leap&&summary&&<div className="kpi-popup-stats" style={{display:'flex',flexWrap:'wrap',gap:12}}>
     <div className="perf-card"><span>Registered in LEAP</span><strong>{summary.registered}</strong></div>
     <button type="button" className="perf-card" onClick={showAbsent} disabled={absentView} title="View unique absent students" aria-label={`View ${summary.absent} unique absent LEAP students`} style={{cursor:absentView?'default':'pointer',textAlign:'left',font: 'inherit'}}><span>Absent (unique)</span><strong>{summary.absent}</strong></button>
     <div className="perf-card"><span>Attending</span><strong>{summary.attending}</strong></div>
     <div className="perf-card"><span>Attendance</span><strong>{summary.attendance==null?'No data':`${summary.attendance}%`}</strong></div>
    </div>}
    <input className="kpi-popup-search" type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search names in any order, registration, grade, family, class or program" aria-label="Search students"/>
    <p className="perf-muted">{absentView?'Unique absent LEAP students':'Unique students'}: {count} matching · Showing {rows.length} · 30 loaded per scroll</p>
    {error&&<p className="perf-error" role="alert">{error}</p>}
    <div ref={scrollRef} onScroll={onScroll} style={{maxHeight:'55vh',overflowY:'auto'}}>
     <BatchTable className="perf-table"><thead><tr><th>No.</th><th>Image</th><th>Reg. No.</th><th>Names</th><th>Gender</th><th>Grade</th><th>Family</th>{showClass&&<th>Class</th>}{scope==='deceased'&&<th>Record category</th>}{leap&&<th>LEAP programs / absence details</th>}</tr></thead>
      <tbody>{rows.map((r,i)=><tr key={r.id}><td>{i+1}</td><td><div style={{width:38,height:38,borderRadius:'50%',overflow:'hidden',background:'#eee7dc',display:'grid',placeItems:'center',color:'#6b665e'}}>
      {r.profile_image?<img src={r.profile_image} alt={''} loading="lazy" style={{width:'100%',height:'100%',objectFit:'cover'}} onError={e=>{e.currentTarget.style.display='none';e.currentTarget.parentElement.textContent='—'}}/>:'—'}
      </div></td><td>{r.registration||'—'}</td><td>{(allowAlumniEdit || ['alumni','deceased','dropped','students','current','admitted'].includes(activeScope)) ? <button type="button" title="Open student details and academic records" onClick={()=>setSelectedAlumni(r)} style={{background:'transparent',border:0,padding:'4px 0',color:'#285f48',font:'inherit',fontWeight:600,textDecoration:'underline',cursor:'pointer',textAlign:'left'}}>{r.name}</button> : r.name}</td><td>{r.gender}</td><td>{r.grade}</td><td>{r.family}</td>{showClass&&<td>{r.class_name}</td>}{scope==='deceased'&&<td>{r.death_category||'—'}</td>}{leap&&<td>{r.programs||'—'}{r.absent&&<div className="perf-muted" style={{marginTop:4,color:'#b44235'}}>Absent: {(r.absence_details||[]).map(a=>`${a.day} · ${a.program}${a.reason?` (${a.reason})`:''}`).join('; ')}</div>}</td>}</tr>)}
       {!rows.length&&!loading&&<tr><td colSpan={7+Number(showClass)+Number(scope==='deceased')+Number(leap)}>No matching students.</td></tr>}</tbody>
     </BatchTable>
     {loading&&<p className="perf-muted">Loading students…</p>}
     {more&&!loading&&<button type="button" className="perf-alt" onClick={loadMore}>Load next 30</button>}
    </div>
   </section>
   {/* ASYV_ALUMNI_MODAL_V2 */}
   {selectedAlumni && <div className="kpi-popup-overlay" style={{zIndex:10001}} onMouseDown={e=>{e.stopPropagation();if(e.target===e.currentTarget)setSelectedAlumni(null)}}>
     <section className="kpi-popup" role="dialog" aria-modal="true" aria-label={`${selectedAlumni.name} details`} style={{width:'min(1000px,96vw)',maxHeight:'88vh',overflowY:'auto'}}>
       <header className="kpi-popup-header"><div><h2>{selectedAlumni.name} — Student details</h2><p>Registration: {selectedAlumni.registration||'—'} · Gender: {selectedAlumni.gender||'—'} · Cohort: {selectedAlumni.grade||'—'} · Family: {selectedAlumni.family||'—'}</p></div><button autoFocus type="button" className="perf-alt" onClick={()=>setSelectedAlumni(null)}>✕ Close details</button></header>
       {/* ASYV_ALUMNI_HISTORY_POPUP_V1 */}{(activeScope==='alumni'||allowAlumniEdit) ? <CRCAlumniEditor key={selectedAlumni.id} token={token} person={selectedAlumni} onClose={()=>setSelectedAlumni(null)} readOnly={!allowAlumniEdit} embedded/> : <HistoricalAcademicRecords key={selectedAlumni.id} token={token} studentId={selectedAlumni.id}/>}
     </section>
   </div>}
  </div>, document.body);
}
