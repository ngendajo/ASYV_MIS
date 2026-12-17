import BatchTable from './BatchTable';
import React, {useEffect,useState} from 'react';
import {createPortal} from 'react-dom';
import {api} from './api';
import './KPIPopup.css';

export default function KPIPopup({token,indicator,weekStart,weekEnd,onClose}) {
 const [result,setResult]=useState(null),[error,setError]=useState('');
 const [caseQuery,setCaseQuery]=useState('');
 const [crcSection,setCrcSection]=useState('all');
 useEffect(()=>{
  if(!indicator)return;
  let alive=true;setResult(null);setError('');setCaseQuery('');setCrcSection('all');
  const params=new URLSearchParams({indicator:indicator.key,start:weekStart||'',end:weekEnd||''});
  api(`program-performance/kpi-detail/?${params}`,{token}).then(v=>{if(alive)setResult(v)}).catch(e=>{if(alive)setError(e.message||String(e))});
  return()=>{alive=false};
 },[token,indicator?.key,weekStart,weekEnd]);
 useEffect(()=>{const fn=e=>{if(e.key==='Escape')onClose()};document.addEventListener('keydown',fn);return()=>document.removeEventListener('keydown',fn)},[onClose]);
 if(!indicator)return null;
 const matching=(values,query)=>values.some(v=>String(v??'').toLowerCase().includes(query.trim().toLowerCase()));
 const isPublicHealth=result?.department==='public_health';
 const filteredCases=(result?.records||[]).filter(x=>matching([x.day,x.severity,x.type,x.student,x.registration,x.grade,x.class_name,x.family,x.status],caseQuery));
 const filteredActivities=(result?.records||[]).filter(x=>matching([x.day,x.type,x.activity,x.status],caseQuery));
 // ASYV_ACTIVE_LEAP_PROGRAMS_POPUP_V1: show current program enrollments, not an unsupported-case message.
 if(result?.detail_type==='leap_programs'){
   const searchWords=caseQuery.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
   const programs=(result.programs||[]).filter(p=>{
     const haystack=[p.name,p.category,p.type,...(p.grades||[]).map(g=>g.grade)].join(' ').toLocaleLowerCase();
     return searchWords.every(w=>haystack.includes(w));
   });
   return createPortal(<div className="kpi-popup-overlay" onMouseDown={e=>{if(e.target===e.currentTarget)onClose()}}>
     <section className="kpi-popup" role="dialog" aria-modal="true" aria-label="Active LEAP programs">
       <header className="kpi-popup-header"><div><h2>{indicator.label}</h2><p className="perf-muted">Programs with current students enrolled</p></div><button type="button" className="perf-alt" onClick={onClose} aria-label="Close details">✕ Close</button></header>
       <div className="kpi-popup-stats">
         <div className="perf-card"><span>Active LEAP programs</span><strong>{result.total_programs}</strong></div>
         <div className="perf-card"><span>Unique current LEAP students</span><strong>{result.registered_students}</strong></div>
       </div>
       <p className="perf-muted">Programs are active when they have at least one currently enrolled ongoing student. A student in several programs counts once per program, but once in the overall student total.</p>
       <input className="kpi-popup-search" type="search" placeholder="Search program, category or grade" aria-label="Search LEAP programs" value={caseQuery} onChange={e=>setCaseQuery(e.target.value)}/>
       <div className="perf-scroll" style={{maxHeight:'55vh',overflowY:'auto'}}><BatchTable className="perf-table"><thead><tr><th>No.</th><th>LEAP program</th><th>Category</th><th>Current enrolled students</th><th>Grades (cohorts)</th></tr></thead><tbody>
         {programs.map((p,i)=><tr key={p.id}><td>{i+1}</td><td>{p.name}</td><td>{p.category}</td><td>{p.current_students}</td><td>{(p.grades||[]).map(g=>`${g.grade} (${g.students})`).join(', ')||'—'}</td></tr>)}
         {!programs.length&&<tr><td colSpan={5}>No matching programs with current student enrollments.</td></tr>}
       </tbody></BatchTable></div>
     </section>
   </div>, document.body);
 } // ASYV_CRC_KPI_POPUP_V1
 if(result?.detail_type==='crc_activities'){
   // ASYV_CRC_GROUPED_DETAILS_V2
   const sections=[['CRC_SUCCESS','Success'],['ALUMNI','Alumni Activities Done'],['PARTNERSHIP','Partnership Updates'],['CRC_CHALLENGE','Challenges & Actions Taken'],['CRC_RECOMMENDATION','Recommendations']];
   const rows=(result.records||[]).filter(x=>matching([x.reference_date,x.week_start,x.week_end,x.section_label,x.description,x.prepared_by],caseQuery));
   return createPortal(<div className="kpi-popup-overlay" onMouseDown={e=>{if(e.target===e.currentTarget)onClose()}}>
     <section className="kpi-popup" role="dialog" aria-modal="true" aria-label="CRC activities recorded">
       <header className="kpi-popup-header"><div><h2>{indicator.label}</h2><p className="perf-muted">Reporting period: {weekStart} to {weekEnd}</p></div><button type="button" className="perf-alt" onClick={onClose} aria-label="Close details">✕ Close</button></header>
       <div className="kpi-popup-stats">
         <div className="perf-card"><span>Total recorded activities</span><strong>{result.total_activities??0}</strong></div>
         <div className="perf-card"><span>Alumni activities</span><strong>{result.alumni_activities??0}</strong></div>
         <div className="perf-card"><span>Partnership activities</span><strong>{result.partnership_activities??0}</strong></div>
         <div className="perf-card"><span>Success</span><strong>{result.success_activities??0}</strong></div>
         <div className="perf-card"><span>Challenges</span><strong>{result.challenges??0}</strong></div>
         <div className="perf-card"><span>Recommendations</span><strong>{result.recommendations??0}</strong></div>
       </div>
       <p className="perf-muted">Activities count includes Success, Alumni and Partnership items. Challenges and Recommendations are listed separately and do not increase the activity total.</p>
       <input className="kpi-popup-search" type="search" aria-label="Search CRC activities" placeholder="Search activity, section, reporting week or preparer" value={caseQuery} onChange={e=>setCaseQuery(e.target.value)}/>
       <label style={{display:'block',margin:'10px 0'}}>Report item type <select value={crcSection} onChange={e=>setCrcSection(e.target.value)} style={{maxWidth:'100%'}}><option value="all">All types</option>{sections.map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
       <div style={{maxHeight:'55vh',overflowY:'auto',minWidth:0}}>
       {sections.filter(([key])=>crcSection==='all'||crcSection===key).map(([key,label])=>{
         const entries=rows.filter(x=>x.section===key);
         const total=(result.records||[]).filter(x=>x.section===key).length;
         return <section key={key} style={{marginBottom:20,minWidth:0}}>
           <h3>{label} ({total})</h3>
           <div className="perf-scroll" style={{overflowX:'auto',maxWidth:'100%'}}><BatchTable className="perf-table"><thead><tr><th>No.</th><th>Reporting week</th><th>Details</th><th>Prepared by</th></tr></thead><tbody>
             {entries.map((x,i)=><tr key={x.id}><td>{i+1}</td><td>{x.week_start} to {x.week_end}</td><td style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',minWidth:180}}>{x.description}</td><td>{x.prepared_by||'—'}</td></tr>)}
             {!entries.length&&<tr><td colSpan={4}>{caseQuery?'No matching entries.':'0 recorded items.'}</td></tr>}
           </tbody></BatchTable></div>
         </section>;
       })}
       </div>
     </section>
   </div>, document.body);
 }

 return createPortal(<div className="kpi-popup-overlay" onMouseDown={e=>{if(e.target===e.currentTarget)onClose()}}>
  <section className="kpi-popup" role="dialog" aria-modal="true" aria-label={`${indicator.label} details`}>
   <header className="kpi-popup-header"><div><h2>{indicator.label}</h2><p className="perf-muted">Reporting period: {weekStart} to {weekEnd}</p></div><button type="button" className="perf-alt" onClick={onClose} aria-label="Close details">✕ Close</button></header>
   {error&&<p className="perf-error" role="alert">{error}</p>}
   {!error&&!result&&<p>Loading records and summaries…</p>}
   {result&&!result.supported&&<p>{result.message}</p>}
   {result?.supported&&isPublicHealth&&<>
    <div className="kpi-popup-stats">
     <div className="perf-card"><span>Total activities</span><strong>{result.total_activities}</strong></div>
     <div className="perf-card"><span>Completed activities</span><strong>{result.completed_activities}</strong></div>
    </div>
    <h3>Activities by type</h3>
    <div className="perf-scroll"><BatchTable className="perf-table"><thead><tr><th>Activity type</th><th>Total</th></tr></thead><tbody>
     {(result.activity_summary||[]).map(r=><tr key={r.type}><td>{r.type}</td><td>{r.total}</td></tr>)}
     {!result.activity_summary?.length&&<tr><td colSpan={2}>No activities recorded.</td></tr>}
     <tr><th>Total</th><th>{result.total_activities}</th></tr>
    </tbody></BatchTable></div>
    <h3>Recorded Public Health Activities</h3>
    <input className="kpi-popup-search" type="search" aria-label="Search public health activities" placeholder="Search activity type, description, date or status" value={caseQuery} onChange={e=>setCaseQuery(e.target.value)}/>
    <div className="perf-scroll"><BatchTable className="perf-table"><thead><tr><th>Date</th><th>Activity type</th><th>Activity / Description</th><th>Status</th></tr></thead><tbody>
     {filteredActivities.map(r=><tr key={r.id}><td>{r.day}</td><td>{r.type}</td><td>{r.activity}</td><td>{r.status}</td></tr>)}
     {!filteredActivities.length&&<tr><td colSpan={4}>No matching activities.</td></tr>}
    </tbody></BatchTable></div>
    {result.records_limited&&<p className="perf-muted">Showing the latest 200 activities. The summary includes all activities in the selected period.</p>}
   </>}
   {result?.supported&&!isPublicHealth&&<>
    <div className="kpi-popup-stats"><div className="perf-card"><span>Total recorded cases</span><strong>{result.total_cases}</strong></div><div className="perf-card"><span>Individual students</span><strong>{result.unique_students}</strong></div></div>
    {result.restricted&&<p className="perf-muted">Student names and individual clinical records are restricted to authorized staff. Only aggregate grade summaries are shown.</p>}
    {!result.restricted&&<>
     <h3>Cases received in consultations — by clinical severity</h3>
     <div className="perf-scroll"><BatchTable className="perf-table"><thead><tr><th>Clinical severity</th><th>Total cases</th></tr></thead><tbody>
      {(result.severity_summary||[]).map(r=><tr key={r.severity}><td>{r.severity}</td><td>{r.total}</td></tr>)}
      {!(result.severity_summary||[]).length&&<tr><td colSpan={2}>No recorded cases.</td></tr>}
      <tr><th>Total</th><th>{result.total_cases}</th></tr>
     </tbody></BatchTable></div>
    </>}
    <h3>Cases received by grade</h3><div className="perf-scroll"><BatchTable className="perf-table"><thead><tr><th>Grade</th><th>Cases</th><th>Individual students</th></tr></thead><tbody>
     {result.grade_summary.map(r=><tr key={r.grade}><td>{r.grade}</td><td>{r.cases}</td><td>{r.individuals}</td></tr>)}
     <tr><th>Total</th><th>{result.total_cases}</th><th>{result.unique_students}</th></tr>
    </tbody></BatchTable></div>
    {!result.restricted&&<>
     <h3>Students affected & recorded cases</h3>
     <p className="perf-muted">One row per recorded case. A student with multiple visits appears on multiple rows; the individual-student total above counts each student only once.</p>
     <input className="kpi-popup-search" type="search" aria-label="Search recorded cases and students" placeholder="Search severity, type, student, registration, grade, class or family" value={caseQuery} onChange={e=>setCaseQuery(e.target.value)}/>
     <div className="perf-scroll"><BatchTable className="perf-table"><thead><tr><th>Date</th><th>Type</th><th>Clinical severity</th><th>Student</th><th>Reg. No.</th><th>Grade</th><th>Class</th><th>Family</th><th>Status</th></tr></thead><tbody>
      {filteredCases.map(r=><tr key={r.id}><td>{r.day}</td><td>{r.type}</td><td>{r.severity||'Pending clinical review'}</td><td>{r.student||'—'}</td><td>{r.registration||'—'}</td><td>{r.grade}</td><td>{r.class_name||'Not recorded'}</td><td>{r.family||'Not recorded'}</td><td>{r.status==='open' ? 'Pending' : r.status}</td></tr>)}
      {!filteredCases.length&&<tr><td colSpan={9}>No matching cases.</td></tr>}
     </tbody></BatchTable></div>
     {result.records_limited&&<p className="perf-muted">Showing the latest 200 cases. Aggregate summaries include all cases in the selected period.</p>}
    </>}
    {!result.total_cases&&<p className="perf-muted">No operational cases were recorded for this indicator in the selected period.</p>}
   </>}
  </section>
 </div>, document.body);
}
