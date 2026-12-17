// ASYV_PHASE9_ANALYTICS
import HistoricalAnalytics from './HistoricalAnalytics';
import AcademicPerformanceReports from './AcademicPerformanceReports';
import {LayoutDashboard, ClipboardList, GraduationCap, ChartNoAxesCombined, Target, ListChecks, House, CalendarDays, Users, ChartColumn} from 'lucide-react';
import BatchTable from './BatchTable';
import LibraryDashboard from './LibraryDashboard';
import {CRC} from './LFHSReportsHub';
import UnifiedPerformanceAnalytics from './UnifiedPerformanceAnalytics';
import ResidentialCareHub from './ResidentialCareHub';
import ResidentialTargetSettings from './ResidentialTargetSettings';
import ResidentialOverviewCards from './ResidentialOverviewCards';
import KPIPopup from './KPIPopup';
import PeopleRosterPopup from './PeopleRosterPopup';
import CRCAlumniDashboard from './CRCAlumniDashboard';
// ASYV_PEOPLE_LEAP_DRILLDOWN_V1
import React, {useEffect,useMemo,useState} from 'react';
import {api} from './api';
import './ProgramPerformance.css';

const DEPTS=[['clinic','Clinic'],['public_health','Public Health'],['academics','Academics (LFHS)'],['crc','Career Resources Centre'],['student_support','Student Life — Parental Wholeness / Residential Care'],['leap','Student Life — LEAP']];

// Present the same existing KPI cards in six named subdepartments.
// Grouping changes neither card design nor indicator values.
const KPI_SUBDEPARTMENTS = [
  {key:'clinic', label:'Clinic', parent:'Healthy Living'},
  {key:'public_health', label:'Public Health', parent:'Healthy Living'},
  {key:'academics', label:'Academics (LFHS)', parent:'School'},
  {key:'crc', label:'Career Resource Center (CRC)', parent:'School'},
  {key:'student_support', label:'Parental Wholeness / Residential Care', parent:'Student Life'},
  {key:'leap', label:'LEAP', parent:'Student Life'},
];
const SUPERVISOR_KPI_SCOPES = {
  healthy_living: ['clinic', 'public_health'],
  school_supervision: ['academics', 'crc'],
  student_life_supervision: ['student_support', 'leap'],
};
function SubdepartmentKPICards({indicators=[],onOpen,department="overview",hideStudentLife=false,academicTile=null}) {
  const allowed = department === 'overview'
    ? KPI_SUBDEPARTMENTS.map(s => s.key)
    : SUPERVISOR_KPI_SCOPES[department] || [department];
  const visibleKeys = new Set(allowed);

  const known = new Set(KPI_SUBDEPARTMENTS.map(item => item.key));
  // ASYV_DEPARTMENT_KPI_LAYOUT_V1
  return <div className={`perf-subdepartment-layout ${department==='overview'?'perf-subdepartment-executive':'perf-subdepartment-supervisor'}`}>
    {KPI_SUBDEPARTMENTS.filter(({key}) => visibleKeys.has(key) && !(hideStudentLife && (key === 'student_support' || key === 'leap'))).map(({key,label,parent}) => {
      const items = indicators.filter(k => k.department === key && !(key === 'student_support' && k.key === 'family_attendance'));
      if (key === 'student_support' && !items.length) return null; // ASYV_RC_DEDUP_TARGETS_V1
      return <section key={key} aria-label={`${label} indicators`} className="perf-subdepartment-panel">
        <h3 style={{margin:'0 0 12px'}}>{label} <small style={{fontWeight:400, opacity:0.72}}>· {parent}</small></h3>
        {(items.length || (key==='academics'&&academicTile)) ? <div className="perf-grid-4">{items.map(k => <KPICard key={k.key} indicator={k} onOpen={onOpen}/>)}{key==='academics'&&academicTile}</div>
          : <p style={{opacity:0.7}}>No indicators configured for this subdepartment.</p>}
      </section>;
    })}
    {department === 'overview' && indicators.some(k => !known.has(k.department)) &&
      <section aria-label="Other indicators" className="perf-subdepartment-panel">
        <h3>Other indicators</h3>
        <div className="perf-grid-4">{indicators.filter(k => !known.has(k.department)).map(k => <KPICard key={k.key} indicator={k} onOpen={onOpen}/>)}</div>
      </section>}
  </div>;
}

const SUPERVISOR_DASHBOARDS={
 healthy_living:'Healthy Living',
 school_supervision:'School',
 student_life_supervision:'Student Life',
};
const EVENT_GROUPS={
 clinic:[['clinic_visit','Clinic visit'],['hospital_referral','Hospital referral'],['emergency','Emergency case'],['referral_followup','Referral follow-up']],
 public_health:[['public_health_activity','Public health activity'],['life_skills','Life Skills session'],['missed_meal','Student missing a meal'],['hygiene_inspection','Hygiene inspection']],
};
const EVENT_HEALTH=new Set(['clinic_visit','hospital_referral','emergency','referral_followup']);
const dayToday=()=>{const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`};
const plainError=e=>e?.message||String(e);
const statusText={on_target:'On target',near_target:'Near target',below_target:'Below target',no_data:'No data'};
const formatValue=(v,unit='')=>`${asNumber(v)}${unit}`;
const asNumber=(v)=>Number.isFinite(Number(v))?Number(v):0;

function HistoryChart({series=[],indicator}){
  const vals=series.map(w=>asNumber(w.values?.[indicator.key]));
  const target=Number(indicator.target);
  const present=vals.filter(v=>v!==null);
  if(!present.length)return <div className="perf-empty">No reported values are available for this indicator yet.</div>;
  const ceiling=Math.max(1,target,...present)*1.12;
  const w=660,h=230, left=36,right=18,top=22,bottom=35;
  const px=i=>left+(i*(w-left-right)/Math.max(1,vals.length-1));
  const py=v=>top+(ceiling-v)*(h-top-bottom)/ceiling;
  const segs=[];let segment=[];
  vals.forEach((v,i)=>{if(v===null){if(segment.length)segs.push(segment);segment=[];}else segment.push([px(i),py(v)])});
  if(segment.length)segs.push(segment);
  return <svg className="perf-trend" viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`Eight week trend for ${indicator.label}`}>
    {[0,.25,.5,.75,1].map(f=><g key={f}><line x1={left} x2={w-right} y1={py(ceiling*f)} y2={py(ceiling*f)} stroke="#e8dfd2"/><text x={left-6} y={py(ceiling*f)+4} fontSize="10" textAnchor="end" fill="#82776d">{Math.round(ceiling*f)}</text></g>)}
    <line x1={left} x2={w-right} y1={py(target)} y2={py(target)} stroke="#c0483a" strokeDasharray="6 5" strokeWidth="2"/>
    {segs.map((coords,i)=><polyline key={i} points={coords.map(x=>x.join(',')).join(' ')} fill="none" stroke="#4f7f52" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/>)}
    {vals.map((v,i)=>v===null?null:<circle key={i} cx={px(i)} cy={py(v)} r="4" fill="#4f7f52"><title>{series[i].week}: {v}</title></circle>)}
    {series.map((row,i)=><text key={row.week} x={px(i)} y={h-12} fontSize="10" textAnchor="middle" fill="#82776d">{row.week.slice(5)}</text>)}
    <text x={w-right} y={py(target)-5} fontSize="11" textAnchor="end" fill="#c0483a">Target {target}{indicator.unit}</text>
  </svg>;
}

// Executive comparison charts use real PostgreSQL KPI values from the existing dashboard API.
// Missing values never count as zero; a department with no reported indicators has no score.
const DEPARTMENT_COLORS={clinic:'#4f7f52',public_health:'#6d956b',academics:'#6b4a32',crc:'#9b7351',student_support:'#d98a4e',leap:'#d9a13b'};
function achievementRatio(indicator,value){
 if(value===null||value===undefined||!Number.isFinite(Number(value)))return null;
 const target=Number(indicator.target),v=Number(value);
 if(!Number.isFinite(target)||target<0)return null;
 if(indicator.direction==='min')return target===0?1:Math.max(0,v/target);
 if(v<=target)return 1;
 return v===0?1:Math.max(0,target/v);
}
function departmentScore(indicators,values){
 const valid=indicators.map(k=>achievementRatio(k,values?values[k.key]:k.value)).filter(v=>v!==null);
 return valid.length?Math.round(100*valid.reduce((s,v)=>s+Math.min(1,v),0)/valid.length):null;
}
function DepartmentComparison({departments=[],indicators=[]}){
 const rows=departments.map(d=>({name:d.name,key:d.key,score:departmentScore(indicators.filter(k=>k.department===d.key))}));
 
 const w=660,h=Math.max(230,rows.length*38+36),left=155,right=52,top=13,bottom=15;
 const width=w-left-right;
 return <svg className="perf-trend" viewBox={`0 0 ${w} ${h}`} role="img" aria-label="Department performance score comparison">
  {[0,25,50,75,100].map(v=><g key={v}><line x1={left+width*v/100} x2={left+width*v/100} y1={top} y2={h-bottom} stroke="#e8dfd2"/><text x={left+width*v/100} y={h-3} fontSize="10" fill="#82776d" textAnchor="middle">{v}%</text></g>)}
  {rows.map((r,i)=>{const y=top+i*38+3;return <g key={r.key}><text x={left-8} y={y+16} textAnchor="end" fontSize="12" fill="#2b2118">{r.name}</text><rect x={left} y={y} width={width} height="20" rx="4" fill="#f0ebe4"/>{r.score!==null&&<rect x={left} y={y} width={width*r.score/100} height="20" rx="4" fill={DEPARTMENT_COLORS[r.key]||'#4f7f52'}/>}<text x={w-4} y={y+16} textAnchor="end" fontSize="12" fontWeight="bold" fill="#2b2118">{`${r.score??0}%`}</text></g>})}
 </svg>;
}
function DepartmentTrend({departments=[],indicators=[],trends=[]}){
 if(!trends.length)return <div className="perf-empty">No reporting weeks available yet.</div>;
 const series=departments.map(d=>({key:d.key,name:d.name,color:DEPARTMENT_COLORS[d.key]||'#4f7f52',values:trends.map(t=>departmentScore(indicators.filter(k=>k.department===d.key),t.values||{})??0)}));
 
 const w=660,h=260,left=38,right=15,top=16,bottom=42;
 const px=i=>left+i*(w-left-right)/Math.max(1,trends.length-1);
 const py=v=>top+(100-v)*(h-top-bottom)/100;
 const legendHeight=Math.ceil(departments.length/3)*19;
 return <div><svg className="perf-trend" viewBox={`0 0 ${w} ${h}`} role="img" aria-label="Department performance weekly trends">
  {[0,25,50,75,100].map(v=><g key={v}><line x1={left} x2={w-right} y1={py(v)} y2={py(v)} stroke="#e8dfd2"/><text x={left-7} y={py(v)+4} textAnchor="end" fontSize="10" fill="#82776d">{v}%</text></g>)}
  {trends.map((t,i)=><text key={`${t.week}-${i}`} x={px(i)} y={h-18} textAnchor="middle" fontSize="10" fill="#82776d">{(t.week||'').slice(5)}</text>)}
  {series.map(s=>{const segments=[];let seg=[];s.values.forEach((v,i)=>{if(v===null){if(seg.length)segments.push(seg);seg=[]}else seg.push([px(i),py(v)])});if(seg.length)segments.push(seg);return <g key={s.key}>{segments.map((points,i)=><polyline key={i} fill="none" stroke={s.color} strokeWidth="2.5" strokeLinejoin="round" points={points.map(v=>v.join(',')).join(' ')}/>)}{s.values.map((v,i)=>v===null?null:<circle key={i} cx={px(i)} cy={py(v)} r="3" fill={s.color}><title>{s.name}: {v}% · {trends[i].week}</title></circle>)}</g>})}
 </svg><div style={{display:'flex',flexWrap:'wrap',gap:'8px 13px',marginTop:4,minHeight:legendHeight}}>{series.map(s=><span key={s.key} className="perf-muted" style={{display:'inline-flex',alignItems:'center',gap:5}}><span style={{background:s.color,width:12,height:4,display:'inline-block'}}/>{s.name}</span>)}</div></div>;
}

function AttendanceDrilldown({token, mode, term, start, end, onClose}) {
 const [data,setData]=useState(null),[error,setError]=useState('');
 const [search,setSearch]=useState(''),[filter,setFilter]=useState({grade:'',gender:''});
 useEffect(()=>{
  const previousOverflow=document.body.style.overflow;
  document.body.style.overflow='hidden';
  return()=>{document.body.style.overflow=previousOverflow};
 },[]);
 useEffect(()=>{let live=true;setData(null);setError('');setFilter({grade:'',gender:''});
  const q=new URLSearchParams({mode,term:String(term||''),start,end});
  api(`program-performance/attendance-details/?${q}`,{token})
   .then(d=>{if(live)setData(d)}).catch(e=>{if(live)setError(plainError(e))});
  return()=>{live=false};},[token,mode,term,start,end]);
 useEffect(()=>{const f=e=>{if(e.key==='Escape')onClose()};document.addEventListener('keydown',f);return()=>document.removeEventListener('keydown',f);},[onClose]);
 const grades=data?.grades||[];
 const sum=k=>grades.reduce((n,r)=>n+(Number(r[k])||0),0);
 const rows=(data?.records||[]).filter(r=>(!filter.grade||r.grade===filter.grade)&&(!filter.gender||r.gender===filter.gender)
   &&[r.student,r.registration,r.grade,r.class,r.family,r.reason,r.date,r.gender].some(v=>String(v||'').toLowerCase().includes(search.toLowerCase())));
 const rosterRows=(data?.roster||[]).filter(r=>(!filter.grade||r.grade===filter.grade)&&(!filter.gender||r.gender===filter.gender));
 const choose=(grade='',gender='')=>{setFilter({grade,gender});setSearch('');};
 const link=(v,grade='',gender='')=><button type="button" onClick={()=>choose(grade,gender)} style={{border:0,background:'none',color:'#245a20',textDecoration:'underline',cursor:'pointer',fontWeight:700}}>{v}</button>;
 const fmt=v=>`${asNumber(v).toFixed(2)}%`;
 const styles={heading:{background:'#357418',color:'white'},absent:{background:'#fff0e4'},present:{background:'#e8f1eb'},total:{background:'#f5e9c5'}};
 const cells=(r,k)=><React.Fragment key={k}><td>{link(r.absent_girls_unique,r.grade,'Girls')}</td><td>{link(r.absent_boys_unique,r.grade,'Boys')}</td><td>{link(r.absent_unique,r.grade)}</td><td>{fmt(r.total?100*r.absent_unique/r.total:0)}</td><td>{r.girls}</td><td>{r.boys}</td><td>{r.total}</td></React.Fragment>;
 return <div className="asyv-attendance-overlay" onMouseDown={e=>{if(e.target===e.currentTarget)onClose()}}>
  <section role="dialog" aria-modal="true" aria-label="Student attendance report" className="asyv-attendance-popup" style={{maxWidth:'min(1600px,100%)',margin:'auto',padding:20,background:'#fff',borderRadius:14,color:'#191919'}}>
   <div className="asyv-ap-headbar"><h2 style={{color:'#2c6419'}}>1.2. Students Attendance · {mode==='family'?'Parental Wholeness':'Academics (LFHS)'}</h2><button type="button" className="asyv-ap-close" onClick={onClose}>Close ✕</button></div>
   <p>{start} to {end} · Click a grade or girls/boys/total number to filter the list of absent students.</p>
   {error&&<p role="alert" style={{color:'#a23b29'}}>{error}</p>}
   {!data&&!error&&<p>Loading attendance report…</p>}
   {data&&<>
    <div className="asyv-ap-kpis">
     <div className="asyv-ap-kpi"><span>Current students</span><strong>{data.total_students}</strong></div>
     <div className="asyv-ap-kpi"><span>Unique absent</span><strong>{data.unique_absent}</strong></div>
     <div className="asyv-ap-kpi"><span>Absence occurrences</span><strong>{data.absences}</strong></div>
     <div className="asyv-ap-kpi asyv-ap-kpi-gold"><span>Attendance</span><strong>{fmt(data.attendance)}</strong></div>
    </div>
    <h3>Summary by {mode==='family'?'grade / cohort':'level'}</h3>
    <div className="asyv-ap-tablewrap" style={{overflowX:'auto'}}><BatchTable className="perf-table" batch={Infinity} style={{borderCollapse:'collapse',width:'100%',minWidth:970}}>
    <thead><tr style={styles.heading}><th>Department</th><th>{mode==='family'?'Grade / Cohort':'Level'}</th><th>Number of Girls</th><th>Number of Boys</th><th>Total</th><th>%</th><th>Total Girls</th><th>Total Boys</th><th>Total Number</th></tr></thead>
    <tbody>
     {grades.map(r=><React.Fragment key={r.grade}>
      <tr style={styles.absent}><td>{mode==='family'?'Parental Absenteeism':'LFHS Absenteeism'}</td><td>{link(r.grade,r.grade)}</td>{cells(r,'absent')}</tr>
      <tr style={styles.present}><td>{mode==='family'?'Family Attendance':'LFHS Attendance'}</td><td>{r.grade}</td><td>{r.girls-r.absent_girls_unique}</td><td>{r.boys-r.absent_boys_unique}</td><td>{r.total-r.absent_unique}</td><td>{fmt(r.attendance)}</td><td>—</td><td>—</td><td>—</td></tr>
     </React.Fragment>)}
     <tr style={styles.total}><th colSpan={2}>Total Absent (unique students)</th><th>{link(data.records.filter(x=>x.gender==='Girls').map(x=>x.student_id).filter((x,i,a)=>a.indexOf(x)===i).length,'','Girls')}</th><th>{link(data.records.filter(x=>x.gender==='Boys').map(x=>x.student_id).filter((x,i,a)=>a.indexOf(x)===i).length,'','Boys')}</th><th>{link(data.unique_absent)}</th><th>{fmt(data.total_students?data.unique_absent/data.total_students*100:null)}</th><th colSpan={3}>—</th></tr>
     <tr style={styles.total}><th colSpan={2}>Total Attendance (unique students)</th><th>{sum('girls')-new Set(data.records.filter(x=>x.gender==='Girls').map(x=>x.student_id)).size}</th><th>{sum('boys')-new Set(data.records.filter(x=>x.gender==='Boys').map(x=>x.student_id)).size}</th><th>{data.total_students-data.unique_absent}</th><th>{fmt(data.attendance)}</th><th colSpan={3}>—</th></tr>
     <tr style={styles.total}><th colSpan={2}>Absence Rate by Gender</th><th>{fmt(sum('girls')?100*new Set(data.records.filter(x=>x.gender==='Girls').map(x=>x.student_id)).size/sum('girls'):null)}</th><th>{fmt(sum('boys')?100*new Set(data.records.filter(x=>x.gender==='Boys').map(x=>x.student_id)).size/sum('boys'):null)}</th><th>{fmt(data.total_students?100*data.unique_absent/data.total_students:null)}</th><th colSpan={4}>—</th></tr>
    </tbody></BatchTable></div>
    <h3>Absent student details</h3>
    {(filter.grade||filter.gender)&&<p>Filter: {filter.grade||'All grades'} · {filter.gender||'All genders'} <button type="button" onClick={()=>choose()}>Clear filter</button></p>}
    <input type="search" aria-label="Search absences" placeholder="Search name, registration, grade, class, family…" style={{width:'100%',padding:10,marginBottom:10}} value={search} onChange={e=>setSearch(e.target.value)}/>
    <div className="asyv-ap-tablewrap" style={{overflowX:'auto'}}><BatchTable className="perf-table" batch={Infinity} style={{minWidth:1050,width:'100%'}}><thead><tr style={styles.heading}><th>Date</th><th>Student Name</th><th>Registration</th><th>Gender</th><th>{mode==='family'?'Grade / Cohort':'Level'}</th><th>Class</th><th>Family</th>{mode==='family'?<th>Reason</th>:['P1','P2','P3','P4','P5','P6'].map(p=><th key={p}>{p}</th>)}</tr></thead>
     <tbody>{rows.map((r,i)=><tr key={`${r.student_id}-${r.date}-${i}`} style={{background:i%2?'#faf6ee':'#fff'}}><td>{r.date}</td><td>{r.student}</td><td>{r.registration}</td><td>{r.gender}</td><td>{r.grade}</td><td>{r.class}</td><td>{r.family}</td>{mode==='family'?<td>{r.reason}</td>:['P1','P2','P3','P4','P5','P6'].map(p=><td key={p}>{r.periods.includes(p)?'Absent':'—'}</td>)}</tr>)}{!rows.length&&<tr><td colSpan={mode==='family'?8:13}>No matching absences.</td></tr>}</tbody>
    </BatchTable></div>
    <p style={{color:'#666',fontSize:12}}>Summary counts are unique students across the selected period. A student absent on multiple dates appears once in the summary and once per date in the detailed list. Attendance % uses student-days. Academic periods not recorded previously remain blank (—), never invented.</p>
    <h3>All students · {rosterRows.length}</h3>
    <p className="asyv-ap-note">Every ongoing student for the selected period, whether present or absent. Use the grade / gender numbers in the summary above to narrow this list, or search inside the table.</p>
    <div className="asyv-ap-tablewrap" style={{overflowX:'auto'}}><BatchTable className="perf-table" batch={Infinity} style={{minWidth:1000,width:'100%'}}>
     <thead><tr style={styles.heading}><th>Student Name</th><th>Registration</th><th>Gender</th><th>{mode==='family'?'Grade / Cohort':'Level'}</th><th>Class</th><th>Family</th><th>Absent days</th><th>Absent periods</th><th>Status</th></tr></thead>
     <tbody>{rosterRows.map((r,i)=><tr key={r.student_id} style={r.status==='Absent'?styles.absent:(i%2?{background:'#faf6ee'}:{background:'#fff'})}><td>{r.student}</td><td>{r.registration}</td><td>{r.gender}</td><td>{r.grade}</td><td>{r.class}</td><td>{r.family}</td><td>{r.absent_days}</td><td>{r.absent_periods.join(', ')||'—'}</td><td>{r.status}</td></tr>)}{!rosterRows.length&&<tr><td colSpan={9}>No students match the current filter.</td></tr>}</tbody>
    </BatchTable></div>
   </>}
  </section>
 </div>;
}

function KPICard({indicator,onOpen}){
  return <button type="button" className={`perf-card perf-kpi perf-${indicator.status}`} title="Open recorded cases and summaries" aria-label={`Open ${indicator.label}: ${formatValue(indicator.value,indicator.unit)}`} onClick={()=>onOpen?.(indicator)}>
    <div className="perf-label">{indicator.label}</div>
    <div className="perf-value">{formatValue(indicator.value,indicator.unit)}</div>
    <div className={`perf-pill perf-pill-${indicator.status}`}>{statusText[indicator.status]||'Unknown'}</div>
    <div className="perf-muted">Target {indicator.direction==='min'?'≥':'≤'} {indicator.target}{indicator.unit}</div>
  </button>;
}

function EventForm({token,department,onSaved}){
 const choices=EVENT_GROUPS[department]||[];
 const [kind,setKind]=useState(choices[0]?.[0]||''),[day,setDay]=useState(dayToday());
 const [caseOrigin,setCaseOrigin]=useState('unknown');
 const [severity,setSeverity]=useState('pending');
 const [assessingId,setAssessingId]=useState(null);
 const [title,setTitle]=useState(''),[details,setDetails]=useState(''),[status,setStatus]=useState('open'),[meal,setMeal]=useState('lunch'),[due,setDue]=useState('');
 const [studentSearch,setStudentSearch]=useState(''),[students,setStudents]=useState([]),[student,setStudent]=useState('');
 const [busy,setBusy]=useState(false),[message,setMessage]=useState(''),[error,setError]=useState(''),[records,setRecords]=useState([]);
 const [recordSearch,setRecordSearch]=useState('');
 useEffect(()=>{setKind(choices[0]?.[0]||'');setRecords([])},[department]);
 useEffect(()=>{if(!department||!token)return;let mounted=true;
  Promise.allSettled((EVENT_GROUPS[department]||[]).map(async ([recordKind])=>{
    const response=await api(`program-performance/events/?kind=${encodeURIComponent(recordKind)}`,{token});
    return (response.results||[]).map(r=>({...r,kind:r.kind||recordKind}));
  })).then(results=>{
    if(!mounted)return;
    const good=results.filter(r=>r.status==='fulfilled').flatMap(r=>r.value);
    setRecords(good.sort((a,b)=>String(b.day).localeCompare(String(a.day))||Number(b.id)-Number(a.id)));
    if(!good.length&&results.some(r=>r.status==='rejected'))setError('Could not load case records. Please check your access permissions.');
  });
  return()=>{mounted=false};
 },[token,department]);
 useEffect(()=>{if(studentSearch.trim().length<2){setStudents([]);return;}let live=true;const t=setTimeout(()=>api(`program-performance/students/?q=${encodeURIComponent(studentSearch.trim())}`,{token}).then(d=>{if(live)setStudents(d.results||[])}).catch(()=>{}),250);return()=>{live=false;clearTimeout(t)}},[studentSearch,token]);
 async function submit(e){e.preventDefault();setBusy(true);setError('');setMessage('');try{
   await api('program-performance/events/',{token,method:'POST',body:{kind,day,title:department==='clinic'?'':title,details,status,case_origin:caseOrigin,severity:department==='clinic'?severity:'pending',meal:kind==='missed_meal'?meal:'',student:student||null,followup_due:due||null}});
   setTitle('');setDetails('');setStudent('');setStudentSearch('');setDue('');setMessage('Saved.');
   const d=await api(`program-performance/events/?kind=${kind}`,{token});setRecords(prev=>[...(d.results||[]).map(r=>({...r,kind:r.kind||kind})),...prev.filter(r=>r.kind!==kind)].sort((a,b)=>String(b.day).localeCompare(String(a.day))||Number(b.id)-Number(a.id)));onSaved?.();
 }catch(ex){setError(plainError(ex))}finally{setBusy(false)}}
 async function assessRecord(r,value){
   setAssessingId(r.id);setError('');try{
     await api('program-performance/events/',{token,method:'PATCH',body:{id:r.id,severity:value}});
     setRecords(prev=>prev.map(x=>x.id===r.id&&x.kind===r.kind?{...x,severity:value,severity_source:value==='pending'?'':'staff_entered'}:x));
     onSaved?.();
   }catch(ex){setError(plainError(ex))}finally{setAssessingId(null)}
 }
 const needStudent=['clinic_visit','hospital_referral','emergency','missed_meal'].includes(kind);
 const typeName=recordKind=>(EVENT_GROUPS[department]||[]).find(([value])=>value===recordKind)?.[1]||recordKind;
 const visibleRecords=records.filter(r=>{const q=recordSearch.trim().toLowerCase();return !q||[typeName(r.kind),r.title,r.details,r.student_name,r.registration,r.grade,r.class_name,r.family_name,r.status,r.severity].some(v=>String(v||'').toLowerCase().includes(q));});
 return <section className="perf-card perf-form">
   <h3>Record operational activity</h3><p className="perf-muted">Clinic records are confidential; other departments see only authorized totals.</p>
   <form onSubmit={submit}>
     <div className="perf-fields"><label>Record type<select value={kind} onChange={e=>{setKind(e.target.value);setStudent('');setError('')}}>{choices.map(([value,name])=><option value={value} key={value}>{name}</option>)}</select></label>
     <label>Date<input required type="date" max={dayToday()} value={day} onChange={e=>setDay(e.target.value)}/></label>
     {department==='clinic'?<label>Clinical severity<select value={severity} onChange={e=>setSeverity(e.target.value)} required>
       <option value="pending">Pending clinical review</option><option value="mild">Mild</option><option value="moderate">Moderate</option><option value="severe">Severe</option><option value="critical">Critical</option>
     </select><span className="perf-muted">Select severity from a documented clinical assessment. Pending review is available when uncertain.</span></label>
     :<label>Title<input required maxLength={180} value={title} onChange={e=>setTitle(e.target.value)} placeholder={kind==='missed_meal'?'Reason or short label':'Summary of activity'}/></label>}
     {department==='clinic'&&<label>Case classification<select value={caseOrigin} onChange={e=>setCaseOrigin(e.target.value)}><option value="unknown">Unclassified</option><option value="new">New case</option><option value="existing">Existing case</option></select></label>}
     <label>Status<select value={status} onChange={e=>setStatus(e.target.value)}><option value="open">Pending</option><option value="ongoing">In progress</option><option value="completed">Completed</option></select></label>
     {needStudent&&<><label>Find student<input value={studentSearch} onChange={e=>setStudentSearch(e.target.value)} placeholder="Type student name or registration number"/></label>
     <label>Student<select required value={student} onChange={e=>setStudent(e.target.value)}><option value="">Select student</option>{students.map(s=><option key={s.id} value={s.id}>{s.name} · {s.reg_number}</option>)}</select></label></>}
     {kind==='missed_meal'&&<label>Meal<select value={meal} onChange={e=>setMeal(e.target.value)}><option value="breakfast">Breakfast</option><option value="lunch">Lunch</option><option value="dinner">Dinner</option></select></label>}
     {EVENT_HEALTH.has(kind)&&<label>Follow-up due<input type="date" value={due} onChange={e=>setDue(e.target.value)}/></label>}
     <label className="perf-wide">{EVENT_HEALTH.has(kind)?'Restricted notes':'Details / follow-up'}<textarea rows={3} maxLength={3000} value={details} onChange={e=>setDetails(e.target.value)}/></label></div>
     <button disabled={busy} className="perf-primary">{busy?'Saving…':'Save record'}</button>
   </form>
   {error&&<p className="perf-error" role="alert">{error}</p>}{message&&<p className="perf-success">{message}</p>}
   <h3>Recorded cases — {department==='clinic'?'Clinic':'Public Health'}</h3>
   <label>{department==='clinic'?'Search type, student or clinical severity':'Search recorded activities'}
     <input type="search" value={recordSearch} onChange={e=>setRecordSearch(e.target.value)} placeholder={department==='clinic'?'Search record type, student or severity':'Search recorded activity'} />
   </label>
   {department==='clinic'&&<p className="perf-muted">Severity distribution: {['mild','moderate','severe','critical','pending'].map(v=>`${v}: ${records.filter(r=>(r.severity||'pending')===v).length}`).join(' · ')}</p>}
   <div className="perf-scroll"><BatchTable className="perf-table"><thead><tr><th>Date</th><th>Type</th><th>{department==='clinic'?'Student':'Student / activity'}</th>{department==='clinic'&&<><th>Reg. No.</th><th>Grade</th><th>Class</th><th>Family</th><th>Clinical severity</th></>}<th>Status</th><th>Follow-up</th></tr></thead><tbody>
     {visibleRecords.map(r=><tr key={`${r.kind}-${r.id}`}><td>{r.day}</td><td>{typeName(r.kind)}</td><td>{r.student_name||(department==='clinic'?'—':r.title)}{department!=='clinic'&&r.student_name&&<div className="perf-muted">{r.title}</div>}</td>{department==='clinic'&&<><td>{r.registration||'—'}</td><td>{r.grade||'—'}</td><td>{r.class_name||'Not recorded'}</td><td>{r.family_name||'Not recorded'}</td><td><select aria-label={`Assess severity of record ${r.id}`} value={r.severity||'pending'} disabled={assessingId===r.id} onChange={e=>assessRecord(r,e.target.value)}><option value="pending">Pending clinical review</option><option value="mild">Mild</option><option value="moderate">Moderate</option><option value="severe">Severe</option><option value="critical">Critical</option></select><small className="perf-muted">{r.severity_source==='historical_note'?'Documented historical note':r.severity_source==='staff_entered'?'Staff assessed':r.severity_source==='provisional_default'?'Provisional Mild — not clinically assessed':'Not assessed'}</small></td></>}<td>{department==='clinic' && r.status==='open' ? 'Pending' : r.status}</td><td>{r.followup_due||'—'}</td></tr>)}
     {!visibleRecords.length&&<tr><td colSpan={department==='clinic'?10:5}>{recordSearch?'No matching cases found.':'No records submitted yet.'}</td></tr>}
   </tbody></BatchTable></div>
 </section>;
}

// ASYV_LEAP_CATEGORIZED_BREAKDOWN_V1
// Uses the same existing dashboard table CSS; no new dependencies.
function LEAPCategorizedBreakdown({rows=[]}) {
  const sections = [
    ['club','Clubs'],
    ['sport','EP — Sport by grade'],
    ['ep_art','EP — Art by grade'],
    ['ep_science','EP — Science by grade'],
    ['professional_skills','Professional by grade'],
  ];
  const groups = sections.map(([type,title])=>({
    type,title,rows:rows.filter(r=>r.type===type),
  }));
  return <div>
    <h4>LEAP attendance — current students and enrollments</h4>
    <p className="perf-muted">Each student counts once per program (and grade for EP and Professional) in the selected reporting period. Repeated absence dates count once.</p>
    {groups.map(group=><section key={group.type} style={{marginBottom:24}}>
      <h4 style={{color:'#2f5e24',margin:'16px 0 10px'}}>{group.title}</h4>
      {group.type==='club'
        ? <LEAPCategorizedTable rows={group.rows} showGrade={false}/>
        : [...new Set(group.rows.map(r=>r.grade||'Unassigned grade'))].sort().map(grade=><div key={grade} style={{marginBottom:14}}>
            <h5 style={{margin:'10px 0 8px'}}>{grade}</h5>
            <LEAPCategorizedTable rows={group.rows.filter(r=>(r.grade||'Unassigned grade')===grade)} showGrade={false}/>
          </div>)}
      {!group.rows.length&&<p className="perf-muted">No active programs with current enrolled students in this category.</p>}
    </section>)}
  </div>;
}
function LEAPCategorizedTable({rows=[],showGrade=false}) {
  if(!rows.length)return null;
  return <div className="perf-scroll"><BatchTable className="perf-table">
    <thead><tr><th>Program</th>{showGrade&&<th>Grade</th>}<th>Current students</th><th>Present</th><th>Absent (unique)</th><th>Attendance</th></tr></thead>
    <tbody>{rows.map((r,i)=><tr key={`${r.program_id||r.scope}-${r.grade_id??'all'}-${i}`}>
      <td>{r.scope}</td>{showGrade&&<td>{r.grade||'—'}</td>}
      <td>{r.total_students??(Number(r.present||0)+Number(r.absent||0))}</td>
      <td>{r.present}</td><td>{r.absent}</td>
      <td>{`${asNumber(r.attendance).toFixed(1)}%`}</td>
    </tr>)}</tbody>
  </BatchTable></div>;
}

function LEAPForm({token,onSaved}){
  const [programs,setPrograms]=useState([]),[gradeOptions,setGradeOptions]=useState([]);
  const [category,setCategory]=useState(''),[epType,setEpType]=useState(''),[grade,setGrade]=useState('');
  const [program,setProgram]=useState(''),[day,setDay]=useState(dayToday()),[students,setStudents]=useState([]);
  const [edited,setEdited]=useState({});
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
  const categoryOf=p=>p.type==='club'?'club':['professional','professional_skills'].includes(p.type)?'professional':'ep';
  useEffect(()=>{
    let active=true;
    api('program-performance/leap-roster/',{token}).then(d=>{
      if(!active)return;
      setPrograms(d.programs||[]);setGradeOptions(d.grades||[]);
    }).catch(e=>{if(active)setError(plainError(e))});
    return()=>{active=false};
  },[token]);
  const filteredPrograms=programs.filter(p=>categoryOf(p)===category && (
    category!=='ep'||p.type===({science:'ep_science',art:'ep_art',sport:'sport'}[epType])
  ));
  useEffect(()=>{setProgram('');setStudents([]);setEdited({});setMessage('')},[category,epType,grade]);
  useEffect(()=>{
    if(!program||!day){setStudents([]);return;}
    if(category==='ep'&&!grade){setStudents([]);return;}
    let active=true;
    setError('');setStudents([]);setEdited({});
    const params=new URLSearchParams({program,date:day});
    if(category==='ep')params.set('grade',grade);
    api(`program-performance/leap-roster/?${params.toString()}`,{token})
      .then(d=>{if(active)setStudents((d.students||[]).map(s=>({...s,absent:s.status==='absent',reason:s.reason||''})))})
      .catch(e=>{if(active)setError(plainError(e))});
    return()=>{active=false};
  },[token,day,program,grade,category]);
  const update=(id,field,value)=>{
    setStudents(rows=>rows.map(s=>s.id===id?{...s,[field]:value}:s));
    setEdited(prev=>({...prev,[id]:true}));setMessage('');
  };
  const absentCount=students.filter(s=>s.absent).length;
  async function save(){
    const entries=students.filter(s=>edited[s.id]).map(s=>({student:s.id,status:s.absent?'absent':'clear',reason:s.absent?s.reason.trim():''}));
    if(!entries.length){setMessage('No changes to save.');return;}
    setBusy(true);setError('');setMessage('');
    try{
      const r=await api('program-performance/leap-save/',{token,method:'POST',body:{program,date:day,entries}});
      setMessage(`${r.saved} changed attendance record(s) saved.`);setEdited({});onSaved?.();
    }catch(e){setError(plainError(e))}finally{setBusy(false)}
  }
  return <section className="perf-card perf-form"><h3>LEAP attendance by Club, EP or Professional</h3>
    <p className="perf-muted">Select the students who are absent. Unselected students are considered present. Previously saved absences are restored when you reopen a date.</p>
    <div className="perf-fields">
      <label>Category<select value={category} onChange={e=>{setCategory(e.target.value);setEpType('');setGrade('')}}>
        <option value="">Select category</option><option value="club">Club</option><option value="ep">EP</option><option value="professional">Professional</option>
      </select></label>
      {category==='ep'&&<>
        <label>Grade (cohort)<select value={grade} onChange={e=>setGrade(e.target.value)}><option value="">Select grade</option>{gradeOptions.map(g=><option key={g.id} value={g.id}>{g.name}</option>)}</select></label>
        <label>EP type<select value={epType} onChange={e=>setEpType(e.target.value)}><option value="">Select type</option><option value="science">Science</option><option value="art">Art</option><option value="sport">Sport</option></select></label>
      </>}
      <label>{category==='club'?'Club':category==='professional'?'Professional program':'EP program'}
        <select value={program} disabled={!category||(category==='ep'&&(!epType||!grade))} onChange={e=>setProgram(e.target.value)}>
          <option value="">Select {category==='club'?'club':category==='professional'?'professional program':'EP'}</option>
          {filteredPrograms.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
      </label>
      <label>Session date<input type="date" max={dayToday()} value={day} onChange={e=>setDay(e.target.value)}/></label>
    </div>
    {category==='professional'&&!filteredPrograms.length&&<p className="perf-muted">No active Professional programs configured yet. Create one in the program registry after the migration.</p>}
    {category==='ep'&&grade&&epType&&!filteredPrograms.length&&<p className="perf-muted">No active programs in this EP type.</p>}
    {!!students.length&&<>
      <div className="perf-flex"><strong>{students.length} enrolled students · {absentCount} marked absent</strong></div>
      <div className="perf-scroll"><BatchTable className="perf-table"><thead><tr><th>Student</th><th>Registration</th><th>Grade</th><th>Absent</th><th>Reason for absence</th></tr></thead><tbody>
        {students.map(s=><tr key={s.id}><td>{s.name}</td><td>{s.registration||'—'}</td><td>{s.grade||'—'}</td>
          <td><label><input type="checkbox" checked={!!s.absent} onChange={e=>update(s.id,'absent',e.target.checked)}/> Absent</label></td>
          <td>{s.absent?<input aria-label={`Reason for ${s.name}`} type="text" maxLength={1000} value={s.reason} placeholder="Enter reason" onChange={e=>update(s.id,'reason',e.target.value)}/>:<span className="perf-muted">—</span>}</td>
        </tr>)}
      </tbody></BatchTable></div>
      <button type="button" disabled={busy||!Object.keys(edited).length} className="perf-primary" onClick={save}>{busy?'Saving…':'Save attendance'}</button>
    </>}
    {program&&!students.length&&<p className="perf-muted">No ongoing students enrolled in this selection.</p>}
    {message&&<p className="perf-success">{message}</p>}{error&&<p className="perf-error" role="alert">{error}</p>}
  </section>;
}

// Department-first action ownership; visual classes reuse the existing form.
const ACTION_AREAS = [
  {name:'Healthy Living', children:['clinic','public_health']},
  {name:'School', children:['academics','crc']},
  {name:'Student Life', children:['student_support','leap']},
];
const ACTION_NAMES = Object.fromEntries(DEPTS);
const ACTION_PARENT = Object.fromEntries(ACTION_AREAS.flatMap(a=>a.children.map(k=>[k,a.name])));
function Actions({token,department,data,onSaved}){
  const initialDept=department==='overview'?'':department;
  const [selectedArea,setSelectedArea]=useState(ACTION_PARENT[initialDept]||'');
  const [chosenDept,setChosenDept]=useState(initialDept);
  const [staff,setStaff]=useState([]),[staffLoading,setStaffLoading]=useState(false);
  const [ownerSearch,setOwnerSearch]=useState(''),[ownerId,setOwnerId]=useState('');
  const [title,setTitle]=useState(''),[priority,setPriority]=useState('medium');
  const [due,setDue]=useState(''),[status,setStatus]=useState('open');
  const [support,setSupport]=useState(''),[reflection,setReflection]=useState(''),[error,setError]=useState('');
  useEffect(()=>{
    if(department!=='overview'){
      setSelectedArea(ACTION_PARENT[department]||'');setChosenDept(department);
    }
  },[department]);
  useEffect(()=>{
    setOwnerId('');setOwnerSearch('');setStaff([]);
    if(!chosenDept)return;
    let cancelled=false;setStaffLoading(true);
    api(`program-performance/action-staff/?department=${encodeURIComponent(chosenDept)}`,{token})
      .then(x=>{if(!cancelled)setStaff(x.results||[])})
      .catch(ex=>{if(!cancelled)setError(plainError(ex))})
      .finally(()=>{if(!cancelled)setStaffLoading(false)});
    return ()=>{cancelled=true};
  },[token,chosenDept]);
  const matches=staff.filter(p=>`${p.name} ${p.email||''}`.toLocaleLowerCase().includes(ownerSearch.toLocaleLowerCase())).slice(0,40);
  async function save(e){
    e.preventDefault();setError('');
    if(!chosenDept||!ownerId||!due){setError('Select a subdepartment, registered owner, and due date.');return;}
    try{
      await api('program-performance/actions/',{token,method:'POST',body:{
        department:chosenDept,title,owner_user_id:Number(ownerId),priority,
        due_date:due,status,support_needed:support,reflection
      }});
      setTitle('');setSupport('');setReflection('');setDue('');setOwnerId('');setOwnerSearch('');onSaved?.();
    }catch(ex){setError(plainError(ex))}
  }
  const selectedOwner=staff.find(p=>String(p.id)===String(ownerId));
  return <div className="perf-card"><h3>Actions & weekend reflections</h3>
    <div className="perf-scroll"><BatchTable className="perf-table"><thead><tr><th>Department / subdepartment</th><th>Action</th><th>Owner</th><th>Priority</th><th>Due</th><th>Status</th><th>Support required</th></tr></thead><tbody>
      {(data?.actions||[]).map(a=><tr key={a.id}>
        <td>{ACTION_PARENT[a.department]||'—'} / {ACTION_NAMES[a.department]||a.department}</td>
        <td>{a.title}{a.reflection&&<div className="perf-muted">Reflection: {a.reflection}</div>}</td>
        <td>{a.owner||'—'}</td><td>{a.priority}</td><td>{a.due_date||'—'}</td>
        <td>{a.status!=='completed'&&a.due_date&&a.due_date<dayToday()?'Overdue':a.status}</td>
        <td>{a.support_needed||'—'}</td>
      </tr>)}
      {!(data?.actions||[]).length&&<tr><td colSpan={7}>No actions have been entered.</td></tr>}
    </tbody></BatchTable></div>
    <form onSubmit={save}><h4>Add an action</h4><div className="perf-fields">
      <label>Department<select value={selectedArea} required disabled={department!=='overview'} onChange={e=>{setSelectedArea(e.target.value);setChosenDept('');setError('')}}>
        <option value="">Select department</option>{ACTION_AREAS.map(a=><option key={a.name} value={a.name}>{a.name}</option>)}
      </select></label>
      <label>Subdepartment<select required value={chosenDept} disabled={!selectedArea||department!=='overview'} onChange={e=>{setChosenDept(e.target.value);setError('')}}>
        <option value="">Select subdepartment</option>{(ACTION_AREAS.find(a=>a.name===selectedArea)?.children||[]).map(k=><option key={k} value={k}>{ACTION_NAMES[k]}</option>)}
      </select></label>
      <label>Action<input required value={title} onChange={e=>setTitle(e.target.value)}/></label>
      <label>Owner — search registered staff<input value={ownerSearch} disabled={!chosenDept||staffLoading} placeholder={staffLoading?'Loading staff...':'Search name or email'} onChange={e=>{setOwnerSearch(e.target.value);setOwnerId('')}}/>
        <select required value={ownerId} disabled={!chosenDept||staffLoading} onChange={e=>{const v=e.target.value;setOwnerId(v);const p=staff.find(x=>String(x.id)===v);if(p)setOwnerSearch(p.name)}}>
          <option value="">{staffLoading?'Loading...':'Select staff member'}</option>
          {(ownerId&&selectedOwner&&!matches.some(x=>String(x.id)===String(ownerId))?[selectedOwner,...matches]:matches).map(p=><option value={p.id} key={p.id}>{p.name}{p.email?` (${p.email})`:''}</option>)}
        </select>
        {!staffLoading&&chosenDept&&staff.length===0&&<span className="perf-muted">No active registered staff found for this subdepartment. Check staff assignments.</span>}
      </label>
      <label>Priority<select value={priority} onChange={e=>setPriority(e.target.value)}><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></select></label>
      <label>Due date<input type="date" required value={due} onChange={e=>setDue(e.target.value)}/></label>
      <label>Status<select value={status} onChange={e=>setStatus(e.target.value)}><option value="open">Not started</option><option value="ongoing">In progress</option><option value="blocked">Blocked</option><option value="completed">Completed</option></select></label>
      <label className="perf-wide">Support needed<textarea value={support} onChange={e=>setSupport(e.target.value)}/></label>
      <label className="perf-wide">Weekend reflection<textarea value={reflection} onChange={e=>setReflection(e.target.value)}/></label>
    </div><button className="perf-primary">Save action</button></form>{error&&<p className="perf-error" role="alert">{error}</p>}
  </div>;
}

const PERF_TAB_ICONS={summary:LayoutDashboard,'crc-report':ClipboardList,'crc-alumni':GraduationCap,'alumni-analytics':ChartNoAxesCombined,'crc-events':CalendarDays,alumni:ChartNoAxesCombined,breakdown:ChartColumn,targets:Target,actions:ListChecks,residential:House,events:CalendarDays,leap:Users};

export default function ProgramPerformance({token,department='overview',onBack}){
  const [popupIndicator,setPopupIndicator]=useState(null);
   // ASYV_ADMISSIONS_AND_PHOTOS_V1
   const [populationCounts,setPopulationCounts]=useState(null);
   const [populationError,setPopulationError]=useState('');
   // ASYV_EXEC_POPULATION_CARD_COUNTS_V2 — same permission-checked endpoint used by the popup.
   const [executivePopulationCounts,setExecutivePopulationCounts]=useState({dropped:null,deceased:null});
   const [executiveCountsError,setExecutiveCountsError]=useState('');
   const [peoplePopup,setPeoplePopup]=useState(null);
  const [attendanceModal,setAttendanceModal]=useState(null);
  const openIndicator=(indicator)=>{
    if(indicator.key==='family_attendance'){setAttendanceModal('family');return;}
    if(indicator.key==='school_attendance'){setAttendanceModal('class');return;}
    setPopupIndicator(indicator);
  };
  const [data,setData]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[page,setPage]=useState('summary'),[focus,setFocus]=useState('');
  const [calendar,setCalendar]=useState([]),[selectedYear,setSelectedYear]=useState(''),[selectedTerm,setSelectedTerm]=useState(''),[selectedWeek,setSelectedWeek]=useState('');
  const yearRow=calendar.find(y=>String(y.id)===String(selectedYear));
  const termRow=yearRow?.terms.find(t=>String(t.id)===String(selectedTerm));
  useEffect(()=>{let live=true;api('program-performance/terms/',{token}).then(d=>{
    if(!live)return;
    const years=d.years||[];setCalendar(years);
    const all=years.flatMap(y=>(y.terms||[]).map(t=>({...t,yearId:y.id})));
    const current=all.find(t=>t.start_date<=d.today&&d.today<=t.end_date)||all[0];
    if(current){setSelectedYear(String(current.yearId));setSelectedTerm(String(current.id));
      const active=current.weeks.find(w=>w.start<=d.today&&d.today<=w.end)||current.weeks[current.weeks.length-1];
      setSelectedWeek(active?String(active.number):'term');}
  }).catch(e=>{if(live)setError(plainError(e))});return()=>{live=false}},[token]);
  const [targetKey,setTargetKey]=useState(''),[targetValue,setTargetValue]=useState(''),[targetDirection,setTargetDirection]=useState('min');
  const [targetError,setTargetError]=useState(''),[revision,setRevision]=useState(0),[drill,setDrill]=useState('');
  const [breakdown,setBreakdown]=useState(null),[breakdownError,setBreakdownError]=useState('');
  useEffect(()=>{if(page!=='breakdown'||!selectedTerm||!selectedWeek)return;let live=true;setBreakdown(null);setBreakdownError('');api(`program-performance/breakdown/?term=${encodeURIComponent(selectedTerm)}&week=${encodeURIComponent(selectedWeek)}`,{token}).then(d=>{if(live)setBreakdown(d)}).catch(e=>{if(live)setBreakdownError(plainError(e))});return()=>{live=false}},[token,page,selectedTerm,selectedWeek,revision]);
  const effectiveDepartment=drill||department;
   // ASYV_DIRECTOR_POPULATION_CARDS_V2: visibility only; server independently checks roles.
   const canViewPopulation=['overview','school_supervision','healthy_living','student_life_supervision','crc'].includes(effectiveDepartment);

   // Only executive view loads protected population totals. Refresh after login changes.
   useEffect(()=>{
     if(!canViewPopulation)return;
     let alive=true;
     setPopulationCounts(null);
     setPopulationError('');
     const scopes=['students','alumni','dropped','deceased'];
     Promise.all(scopes.map(async(scope)=>{
       const response=await api(`program-performance/people-popup/?scope=${scope}&offset=0`,{token});
       const total=Number(response.total);
       if(!Number.isInteger(total)||total<0)throw new Error('Invalid roster count: '+scope);
       return total;
     })).then(values=>{
       if(!alive)return;
       const [current,alumni,dropped,deceased]=values;
       setPopulationCounts({current,alumni,dropped,deceased,admitted:current+alumni+dropped+deceased});
     }).catch(err=>{if(alive)setPopulationError(err.message||'Could not load admitted population counts')});
     return()=>{alive=false};
   },[token,canViewPopulation]);


   // Fetch the count in the Executive dashboard, even when the KPI summary omits it.
   // The existing people-popup endpoint enforces executive authorization server-side.
   useEffect(()=>{
     if(effectiveDepartment!=='overview')return;
     let alive=true;
     setExecutiveCountsError('');
     const loadCount=async(scope)=>{
       const response=await api(`program-performance/people-popup/?scope=${scope}&offset=0`,{token});
       const total=Number(response.total);
       if(!Number.isFinite(total)||total<0)throw new Error(`Invalid ${scope} student count`);
       return total;
     };
     Promise.allSettled([loadCount('dropped'),loadCount('deceased')]).then(results=>{
       if(!alive)return;
       setExecutivePopulationCounts({
         dropped:results[0].status==='fulfilled'?results[0].value:null,
         deceased:results[1].status==='fulfilled'?results[1].value:null,
       });
       if(results.some(x=>x.status==='rejected'))
         setExecutiveCountsError('Unable to load one or more executive population totals.');
     });
     return()=>{alive=false};
   },[token,effectiveDepartment]);

  const isGroupedDashboard=Boolean(SUPERVISOR_DASHBOARDS[effectiveDepartment]);
  const showCRCAlumni=['overview','school_supervision','crc'].includes(effectiveDepartment);
  // Show only attendance relevant to the selected dashboard.
  const attendanceKindsByDashboard = {
    academics:['academic'], school_supervision:['academic'],
    student_support:['family'],
    leap:['leap'],
    student_life_supervision:['family','leap'],
    overview:['academic','family','leap'],
  };
  const attendanceKinds = attendanceKindsByDashboard[effectiveDepartment] || [];
  const showAttendanceBreakdown = attendanceKinds.length > 0;
  const groupKind = group => {
    const name = String(group?.name || '').toLowerCase();
    if(name.includes('residential') || name.includes('family')) return 'family';
    if(name.includes('academic') || name.includes('class')) return 'academic';
    if(name.includes('leap') || name.includes('ep /')) return 'leap';
    return '';
  };
  const visibleBreakdownGroups = (breakdown?.groups || []).filter(g => attendanceKinds.includes(groupKind(g)));
  const reload=()=>setRevision(x=>x+1);
  const crcApi=useMemo(()=>(endpoint,method='GET',body)=>api('lfhs-reports/'+endpoint,{token,method,body}),[token]);
  useEffect(()=>{if(!selectedTerm||!selectedWeek)return;let active=true;setBusy(true);setError('');api(`program-performance/dashboard/?department=${effectiveDepartment}&term=${encodeURIComponent(selectedTerm)}&week=${encodeURIComponent(selectedWeek)}`,{token}).then(d=>{if(active){setData(d);setFocus(f=>d.indicators.some(x=>x.key===f)?f:(d.indicators[0]?.key||''));setTargetKey(k=>d.indicators.some(x=>x.key===k)?k:(d.indicators[0]?.key||''));}}).catch(e=>{if(active)setError(plainError(e))}).finally(()=>{if(active)setBusy(false)});return()=>{active=false}},[token,effectiveDepartment,selectedTerm,selectedWeek,revision]);
  const indicator=data?.indicators?.find(x=>x.key===focus);
  const editTarget=data?.indicators?.find(x=>x.key===targetKey);
   // Route LEAP KPI clicks to student-level details, independent of card handlers.
   useEffect(()=>{
     if(!popupIndicator)return;
     if(popupIndicator.key==='leap_attendance'){
       setPeoplePopup({scope:'leap_attendance',title:'LEAP attendance — registered, attending and absent students'});
       setPopupIndicator(null);
     }else if(popupIndicator.key==='leap_students'){
       setPeoplePopup({scope:'leap_attending',title:'Students attending LEAP'});
       setPopupIndicator(null);
     }
   },[popupIndicator]);
  useEffect(()=>{if(editTarget){setTargetValue(String(editTarget.target));setTargetDirection(editTarget.direction)}},[editTarget?.key,editTarget?.target,editTarget?.direction]);
  const warnings=useMemo(()=>(data?.indicators||[]).filter(x=>x.status==='below_target'||x.status==='no_data'),[data]);
  async function saveTarget(e){e.preventDefault();setTargetError('');try{await api('program-performance/targets/',{token,method:'POST',body:{key:targetKey,target:Number(targetValue),direction:targetDirection}});reload()}catch(ex){setTargetError(plainError(ex))}}
  return <div className="perf-root">
   <header className="perf-header"><div><div className="perf-eyebrow">ASYV · Programs Performance & Impact</div><h2>{effectiveDepartment==='overview'?'Executive Dashboard':isGroupedDashboard?`${SUPERVISOR_DASHBOARDS[effectiveDepartment]} Supervisor Dashboard`:data?.department_name||'Department Dashboard'}</h2><p>{effectiveDepartment==='overview'?'Village-wide program oversight and cross-department action':'Performance indicators, operational reporting and follow-ups'}</p></div><div className="perf-head-right">{drill&&<button className="perf-alt" onClick={()=>{setDrill('');setPage('summary')}}>← Supervisor overview</button>}{onBack&&<button className="perf-alt" onClick={onBack}>← Dashboard home</button>}<label>Academic year<select aria-label="Academic year" value={selectedYear} onChange={e=>{const y=calendar.find(x=>String(x.id)===e.target.value);const t=y?.terms?.[0];setSelectedYear(e.target.value);setSelectedTerm(t?String(t.id):'');setSelectedWeek(t?.weeks?.length?'1':'term')}}><option value="">Select year</option>{calendar.map(y=><option key={y.id} value={y.id}>{y.name}</option>)}</select></label>
<label>Term<select aria-label="Academic term" value={selectedTerm} onChange={e=>{const t=yearRow?.terms.find(x=>String(x.id)===e.target.value);setSelectedTerm(e.target.value);setSelectedWeek(t?.weeks?.length?'1':'term')}}><option value="">Select term</option>{(yearRow?.terms||[]).map(t=><option value={t.id} key={t.id}>{t.name}</option>)}</select></label>
<label>Reporting week<select aria-label="Reporting week" value={selectedWeek} onChange={e=>setSelectedWeek(e.target.value)} disabled={!termRow}><option value="">Select week</option>{(termRow?.weeks||[]).map(w=><option key={w.number} value={w.number}>{w.label}</option>)}<option value="term">Full term summary</option></select></label></div></header>
   <div className="perf-page-tabs">{[['summary','Overview'],...(['overview','school_supervision','academics'].includes(effectiveDepartment)?[['lfhs-library','LFHS Library']]:[]),...(effectiveDepartment==='crc'?[['crc-report','CRC weekly report'],['crc-alumni','Alumni education & employment']]:[]),...(showAttendanceBreakdown?[['breakdown','Attendance breakdown']]:[]),...(['overview','school_supervision','academics'].includes(effectiveDepartment)?[['historical-analytics','Academic History & National Examinations']]:[]),...(showCRCAlumni?[['alumni-analytics','CRC & Alumni'],['crc-events','Alumni Events & Photos']]:[]),['targets','Targets'],['actions','Actions & reflections'],...(['student_support','student_life_supervision'].includes(effectiveDepartment)?[['residential','Residential Care & Attendance']]:[]),...(EVENT_GROUPS[effectiveDepartment]&&data?.can_record?[['events','Record activities']]:[]),...(effectiveDepartment==='leap'&&data?.can_record_leap?[['leap','LEAP attendance']]:[])].map(([id,label])=>{const Icon=PERF_TAB_ICONS[id]||LayoutDashboard;return <button type="button" key={id} className={page===id?'perf-tab-selected':''} aria-pressed={page===id} onClick={()=>setPage(id)}><Icon size={18} aria-hidden="true"/><span>{label}</span></button>})}</div>
   {page!=='historical-analytics'&&termRow&&data&&<p className="perf-period-label"><strong>{data.academic_year} · Term {data.term_number} · {data.reporting_period==='term'?'Full term':`Week ${data.week_number} of ${data.term_weeks}`}</strong> · {data.week_start} to {data.through_date}</p>}
   {error&&<p className="perf-error" role="alert">{error}</p>}{busy&&!data&&<p>Loading department report…</p>}
   {page==='lfhs-library'&&['overview','school_supervision','academics'].includes(effectiveDepartment)&&<LibraryDashboard token={token}/>}
   {page==='summary'&&data&&<section aria-label="Admitted student summary" className="perf-population-grid">
      {canViewPopulation&&<div className="perf-card perf-kpi" role="button" tabIndex={0} style={{cursor:'pointer'}}
       onClick={()=>setPeoplePopup({scope:'admitted',title:'All admitted students'})}
       onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setPeoplePopup({scope:'admitted',title:'All admitted students'})}}}>
       <div className="perf-label">ADMITTED STUDENTS</div>
       <div className="perf-value">{populationCounts?.admitted ?? 0}</div>
       
      </div>}
      <div className="perf-card perf-kpi" role="button" tabIndex={0} style={{cursor:'pointer'}}
       onClick={()=>setPeoplePopup({scope:'students',title:'Current students'})}
       onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setPeoplePopup({scope:'students',title:'Current students'})}}}>
       <div className="perf-label">CURRENT STUDENTS</div>
       <div className="perf-value">{populationCounts?.current ?? data?.registered_students_total ?? 0}</div>
       
      </div>
      {canViewPopulation&&<div className="perf-card perf-kpi" role="button" tabIndex={0} style={{cursor:'pointer'}}
       onClick={()=>setPeoplePopup({scope:'alumni',title:'Living alumni'})}
       onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setPeoplePopup({scope:'alumni',title:'Living alumni'})}}}>
       <div className="perf-label">ALUMNI</div>
       <div className="perf-value">{populationCounts?.alumni ?? 0}</div>
       
      </div>}
      {canViewPopulation&&<div className="perf-card perf-kpi" role="button" tabIndex={0} style={{cursor:'pointer'}}
       onClick={()=>setPeoplePopup({scope:'dropped',title:'Dropped students'})}
       onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setPeoplePopup({scope:'dropped',title:'Dropped students'})}}}>
       <div className="perf-label">DROPPED STUDENTS</div>
       <div className="perf-value">{populationCounts?.dropped ?? 0}</div>
       
      </div>}
      {canViewPopulation&&<div className="perf-card perf-kpi" role="button" tabIndex={0} style={{cursor:'pointer'}}
       onClick={()=>setPeoplePopup({scope:'deceased',title:'Deceased students and alumni'})}
       onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setPeoplePopup({scope:'deceased',title:'Deceased students and alumni'})}}}>
       <div className="perf-label">DECEASED</div>
       <div className="perf-value">{populationCounts?.deceased ?? 0}</div>
       
      </div>}
      {canViewPopulation&&populationError&&<p className="perf-error perf-population-error" role="alert">{populationError}</p>}
    </section>}
    {page==='summary'&&data&&<>
     {/* ASYV_RESIDENTIAL_OVERVIEW_FIX_V1: shared executive, Student Life supervisor, and Parental Wholeness reporting */}
     {/* Student Life: Residential Care and LEAP shown together, preserving existing KPI actions and permissions. */}
     {['overview','student_life_supervision','student_support'].includes(effectiveDepartment)&&<section className="perf-card" aria-label="Student Life Department" style={{marginBottom:16}}>
       <h3 style={{margin:'0 0 14px'}}>Student Life Department</h3>
       <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit, minmax(min(100%, 360px), 1fr))',gap:16,alignItems:'start'}}>
         <div style={{minWidth:0}}>
           <ResidentialOverviewCards key={revision} token={token} start={data.week_start} end={data.through_date} attendanceIndicator={data.indicators?.find(k=>k.key==='family_attendance')} onOpen={effectiveDepartment==='overview'?undefined:()=>setPage('residential')} onAttendanceClick={()=>setAttendanceModal('family')}/>
         </div>
         {effectiveDepartment!=='student_support'&&<section className="perf-subdepartment-panel" aria-label="LEAP indicators" style={{minWidth:0}}>
           <h3 style={{margin:'0 0 12px'}}>LEAP <small style={{fontWeight:400,opacity:0.72}}>· Student Life</small></h3>
           {data.indicators?.some(k=>k.department==='leap')
             ? <div className="perf-grid-4">{data.indicators.filter(k=>k.department==='leap').map(k=><KPICard key={k.key} indicator={k} onOpen={openIndicator}/>)}</div>
             : <p style={{opacity:0.7}}>No LEAP indicators configured for this period.</p>}
         </section>}
       </div>
     </section>}
     {(effectiveDepartment==='overview'||isGroupedDashboard)?<SubdepartmentKPICards academicTile={<AcademicPerformanceReports token={token} academicYearId={selectedYear} start={selectedWeek==='term'?termRow?.start_date:termRow?.weeks?.find(w=>String(w.number)===selectedWeek)?.start} end={selectedWeek==='term'?termRow?.end_date:termRow?.weeks?.find(w=>String(w.number)===selectedWeek)?.end}/>} department={effectiveDepartment} hideStudentLife={['overview','student_life_supervision'].includes(effectiveDepartment)} indicators={data.indicators} onOpen={openIndicator}/>:<div className="perf-grid-4">{data.indicators.filter(k=>!(effectiveDepartment==='student_support' && k.key==='family_attendance')).map(k=><KPICard key={k.key} indicator={k} onOpen={openIndicator}/>)}{effectiveDepartment==='academics'&&<AcademicPerformanceReports token={token} academicYearId={selectedYear} start={selectedWeek==='term'?termRow?.start_date:termRow?.weeks?.find(w=>String(w.number)===selectedWeek)?.start} end={selectedWeek==='term'?termRow?.end_date:termRow?.weeks?.find(w=>String(w.number)===selectedWeek)?.end}/>}</div>}
     {warnings.length>0&&<section className="perf-alert"><h3>Items requiring attention</h3>{warnings.slice(0,6).map(k=><p key={k.key}><b>{k.label}:</b> {k.status==='no_data'?'No submitted data available for the selected period.':`Recorded value ${k.value}${k.unit} against target ${k.direction==='min'?'≥':'≤'} ${k.target}${k.unit}.`}</p>)}</section>}
     {/* ASYV_UNIFIED_PERFORMANCE_ANALYTICS_V1 */}
<UnifiedPerformanceAnalytics key={revision} token={token} department={effectiveDepartment} trends={data.trends || []} indicators={data.indicators || []} start={data.week_start} end={data.through_date}/>
      {(effectiveDepartment==='overview'||isGroupedDashboard)&&<div className="perf-grid-2"><section className="perf-card"><h3>Department performance score (% of targets met)</h3><DepartmentComparison departments={data.departments} indicators={data.indicators}/></section><section className="perf-card"><h3>Score trend over the selected term</h3><DepartmentTrend departments={data.departments} indicators={data.indicators} trends={data.trends}/></section></div>}
     {(effectiveDepartment==='overview'||isGroupedDashboard)&&<section className="perf-card"><h3>Subdepartments</h3><div className="perf-department-grid">{data.departments.map(d=><button key={d.key} className="perf-dept-tile" onClick={()=>{setDrill(d.key);setPage('summary')}}><strong>{d.name}</strong><span>{data.indicators.filter(k=>k.department===d.key&&k.status==='below_target').length} indicators below target</span><span>Open department report →</span></button>)}</div></section>}
     <section className="perf-card"><h3>Recommendations</h3><p>{warnings.length?`Review the ${warnings.length} indicators shown above, check missing submissions, and assign actions for indicators below target.`:'All available indicators meet their configured targets.'}</p><p className="perf-muted">Missing data is not treated as zero. Recorded event counts do not prove that zero unrecorded incidents occurred. All totals reflect submitted records only.</p></section>
   </>}
       {page==='breakdown'&&showAttendanceBreakdown&&<section className="perf-card">
      <h3>{effectiveDepartment==='academics'||effectiveDepartment==='school_supervision'?'Academic attendance by class':effectiveDepartment==='student_support'?'Residential attendance by family':effectiveDepartment==='leap'?'LEAP attendance by EP':'Attendance by class, family and EP'}</h3>
      <p className="perf-muted">Academics is grouped by class; Parental Wholeness by family; LEAP by EP program. Family summary counts unique students; daily absence details may include repeated dates.</p>
      {breakdownError&&<p className="perf-error">{breakdownError}</p>}
      {!breakdown&&!breakdownError&&<p>Loading attendance breakdown…</p>}
      {visibleBreakdownGroups.map(group=>{
        const kind=groupKind(group);
        if(kind==='leap')return <LEAPCategorizedBreakdown key={group.name} rows={group.rows||[]}/>;
        return <div key={group.name}>
          <h4>{kind==='academic'?'Academic attendance by class':kind==='family'?'Residential attendance by family':'LEAP attendance by EP'}</h4>
          <div className="perf-scroll"><BatchTable className="perf-table">
            <thead><tr><th>{kind==='academic'?'Class':kind==='family'?'Family':'EP program'}</th><th>{kind==='family'?'Grade / Cohort':'Category'}</th><th>Present</th><th>Absent</th><th>Excused</th><th>Attendance</th></tr></thead>
            <tbody>{(group.rows||[]).map((row,i)=>{
              const counted=Number(row.present||0)+Number(row.absent||0);
              const pct=row.attendance!=null?Number(row.attendance):counted?100*Number(row.present||0)/counted:null;
              return <tr key={i}><td>{row.scope}</td><td>{row.type||'—'}</td><td>{row.present??0}</td><td>{row.absent??0}</td><td>{row.excused??0}</td><td>{`${asNumber(pct).toFixed(1)}%`}</td></tr>;
            })}
            {!(group.rows||[]).length&&<tr><td colSpan={6}>No attendance records for this reporting period.</td></tr>}</tbody>
          </BatchTable></div>
        </div>;
      })}
      {breakdown&&!visibleBreakdownGroups.length&&<p className="perf-muted">No attendance groups available for this department in the selected period.</p>}
    </section>}
{page==='targets'&&data&&<section className="perf-card"><h3>Department KPI targets</h3><div className="perf-scroll"><BatchTable className="perf-table"><thead><tr><th>Indicator</th><th>Department</th><th>Target</th><th>Value</th><th>Status</th></tr></thead><tbody>{data.indicators.map(k=><tr key={k.key}><td>{k.label}</td><td>{DEPTS.find(x=>x[0]===k.department)?.[1]}</td><td>{k.direction==='min'?'≥':'≤'} {k.target}{k.unit}</td><td>{formatValue(k.value,k.unit)}</td><td>{statusText[k.status]}</td></tr>)}</tbody></BatchTable></div>
    {data.can_edit_targets&&<form onSubmit={saveTarget}><h4>Change target</h4><div className="perf-fields"><label>Indicator<select value={targetKey} onChange={e=>setTargetKey(e.target.value)}>{data.indicators.map(k=><option value={k.key} key={k.key}>{k.label}</option>)}</select></label><label>Target<input type="number" min="0" step="any" required value={targetValue} onChange={e=>setTargetValue(e.target.value)}/></label><label>Target direction<select value={targetDirection} onChange={e=>setTargetDirection(e.target.value)}><option value="min">At least</option><option value="max">At most</option></select></label></div><button className="perf-primary">Save target</button>{targetError&&<p className="perf-error">{targetError}</p>}</form>}
   </section>}
   {page==='targets'&&data&&['overview','student_life_supervision','student_support'].includes(effectiveDepartment)&&<ResidentialTargetSettings token={token} onSaved={reload}/>}
   {page==='actions'&&data&&(isGroupedDashboard?<section className="perf-card"><h3>Actions & weekend reflections — both subdepartments</h3><p className="perf-muted">To assign or update an action, open its subdepartment dashboard.</p><div className="perf-scroll"><BatchTable className="perf-table"><thead><tr><th>Subdepartment</th><th>Action</th><th>Owner</th><th>Priority</th><th>Due</th><th>Status</th><th>Support required</th><th>Weekend reflection</th></tr></thead><tbody>{(data.actions||[]).map(a=><tr key={a.id}><td>{DEPTS.find(d=>d[0]===a.department)?.[1]||a.department}</td><td>{a.title}</td><td>{a.owner}</td><td>{a.priority}</td><td>{a.due_date||'—'}</td><td>{a.status}</td><td>{a.support_needed||'—'}</td><td>{a.reflection||'—'}</td></tr>)}{!data.actions?.length&&<tr><td colSpan={8}>No actions have been entered.</td></tr>}</tbody></BatchTable></div><div className="perf-department-grid">{data.departments.map(d=><button type="button" key={d.key} className="perf-dept-tile" onClick={()=>{setDrill(d.key);setPage('actions')}}>Manage {d.name} actions →</button>)}</div></section>:<Actions department={effectiveDepartment} token={token} data={data} onSaved={reload}/>)}
   {page==='residential'&&data&&['student_support','student_life_supervision','overview'].includes(effectiveDepartment)&&<ResidentialCareHub token={token} academicYearId={selectedYear} start={data.week_start} end={data.through_date}/>}
   {page==='historical-analytics'&&['overview','school_supervision','academics'].includes(effectiveDepartment)&&<HistoricalAnalytics token={token}/>}
   {page==='alumni-analytics'&&showCRCAlumni&&<CRCAlumniDashboard key="analytics" token={token} mode="analytics"/>}
   {page==='crc-events'&&showCRCAlumni&&<CRCAlumniDashboard key="events" token={token} mode="events"/>}
    {page==='crc-report'&&effectiveDepartment==='crc'&&<CRC key={data?.week_start||'current'} api={crcApi} initialDate={data?.week_start} onSaved={reload}/>}
   {page==='crc-alumni'&&effectiveDepartment==='crc'&&<PeopleRosterPopup token={token} scope='alumni' title='Alumni education & employment' allowAlumniEdit onClose={()=>setPage('summary')}/>}
   {page==='events'&&data?.can_record&&EVENT_GROUPS[effectiveDepartment]&&<EventForm token={token} department={effectiveDepartment} onSaved={reload}/>}
   {page==='leap'&&effectiveDepartment==='leap'&&data?.can_record_leap&&<LEAPForm token={token} onSaved={reload}/>}
       {attendanceModal&&data&&<AttendanceDrilldown token={token} mode={attendanceModal} term={selectedTerm} start={data.week_start} end={data.through_date} onClose={()=>setAttendanceModal(null)}/>}
{peoplePopup&&<PeopleRosterPopup token={token} scope={peoplePopup.scope} title={peoplePopup.title} allowAlumniEdit={effectiveDepartment==='crc' && peoplePopup.scope==='alumni'}
       term={selectedTerm} weekStart={data?.week_start} weekEnd={data?.through_date}
       onClose={()=>setPeoplePopup(null)}/>}
    {popupIndicator&&<KPIPopup token={token} indicator={popupIndicator} weekStart={data?.week_start} weekEnd={data?.through_date} onClose={()=>setPopupIndicator(null)}/>}
   <p className="perf-footer">© {new Date().getFullYear()} ASYV MIS. All rights reserved.</p>
  </div>;
}
