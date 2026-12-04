import BatchTable from './BatchTable';
import React, {useEffect,useState} from 'react';
import {api} from './api';
import AttendanceWorkspace from './AttendanceWorkspace';
import './ResidentialCareHub.css';

const REPORT_AREAS=[
  ['wellbeing','Student Wellbeing & Support','≥90% of due follow-ups completed'],
  ['engagement','Family & Guardian Engagement','≥1 engagement per family per week'],
  ['dna','Behavioural Support & DNA','≥90% of due follow-ups completed'],
  ['home','Residential Care & Home Routines','100% of assigned family homes checked each week'],
  ['tbri','TBRI Implementation','≥2 coaching activities per month'],
];
const today=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')};
const EMPTY={date:today(),area:'wellbeing',activity_type:'Wellbeing check-in',family:'',student:'',students:[],participants:'1',description:'',status:'completed',follow_up_date:''};

export default function ResidentialCareHub({token,academicYearId,start,end}){
  const [view,setView]=useState('summary');
  const [options,setOptions]=useState(null),[students,setStudents]=useState([]);
  const [studentSearch,setStudentSearch]=useState(''); // ASYV_RC_MULTI_PARTICIPANTS_V2
  const [summary,setSummary]=useState(null),[records,setRecords]=useState([]);
  const [form,setForm]=useState({...EMPTY}),[error,setError]=useState(''),[message,setMessage]=useState(''),[saving,setSaving]=useState(false);
  const [refresh,setRefresh]=useState(0);
  const canRecord=!!options?.can_record;
  useEffect(()=>{let live=true;setError('');api('residential-care/options/',{token}).then(d=>{if(live)setOptions(d)}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[token]);
  useEffect(()=>{if(!form.family){setStudents([]);return;}let live=true;api(`residential-care/options/?family=${encodeURIComponent(form.family)}`,{token}).then(d=>{if(live)setStudents(d.students||[])}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[token,form.family]);
  useEffect(()=>{if(!start||!end)return;let live=true;setError('');api(`residential-care/summary/?start=${start}&end=${end}`,{token}).then(d=>{if(live)setSummary(d)}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[token,start,end,refresh]);
  useEffect(()=>{if(!canRecord||view!=='records'||!start||!end)return;let live=true;api(`residential-care/activities/?start=${start}&end=${end}`,{token}).then(d=>{if(live)setRecords(d.results||[])}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[token,view,canRecord,start,end,refresh]);
  const change=(field,value)=>setForm(f=>({...f,[field]:value}));
  const setArea=(area)=>setForm(f=>({...f,area,activity_type:options?.types?.[area]?.[0]||'',student:'',students:[]}));
  async function submit(e){
    e.preventDefault();setError('');setMessage('');
    if(!Number.isInteger(Number(form.participants))||Number(form.participants)<Math.max(1,form.students.length)){setError('Total participants must be at least the number of named students and must include any attending staff.');return;}
    setSaving(true);
    try{
      await api('residential-care/activities/',{token,method:'POST',body:{...form,participants:Number(form.participants),family:form.family||null,student:null,students:form.students,follow_up_date:form.follow_up_date||null}});
      setMessage('Activity saved successfully.');setForm(f=>({...EMPTY,date:f.date,area:f.area,activity_type:options.types[f.area][0]}));setRefresh(r=>r+1);setView('records');
    }catch(e){setError(e.message)}finally{setSaving(false)}
  }
  return <section className="rc-hub">
    <div className="rc-heading"><div><h3>Parental Wholeness · One Reporting Hub</h3><p>Family Attendance and five residential-care reporting areas. Students missing meals are recorded by Public Health.</p></div></div>
    <div className="rc-tabs">
      {[['summary','Weekly report'],['attendance','Family attendance'],...(canRecord?[['record','Record activity'],['records','Activity register']]:[])].map(([key,label])=><button type="button" key={key} onClick={()=>{setView(key);setError('');setMessage('')}} className={view===key?'rc-active':''}>{label}</button>)}
    </div>
    {error&&<p className="rc-error" role="alert">{error}</p>}{message&&<p className="rc-success" role="status">{message}</p>}
    {view==='summary'&&<>
      <p className="rc-muted">Reporting period: {start||'—'} to {end||'—'} · Data is drawn from the live database.</p>
      <div className="rc-metrics">
        {[["Family absences recorded",summary?.family_absences],["Families with absences",summary?.families_with_absences],["Residential activities",summary?.activities],["Completed activities",summary?.completed],["Pending activities",summary?.pending],["Students supported",summary?.students_supported],["Families engaged",summary?.families_engaged],["Follow-ups due",summary?.follow_ups_due]].map(([name,num])=><div className="rc-metric" key={name}><span>{name}</span><strong>{num??'—'}</strong></div>)}
      </div>
      <p className="rc-muted">Family attendance uses the existing attendance register. Absence records alone do not establish an attendance percentage; that KPI remains calculated by the original attendance reporting system.</p>
      <h4>Activity report and suggested targets</h4>
      <div className="rc-table-wrap"><BatchTable className="rc-table"><thead><tr><th>Reporting area</th><th>Activities</th><th>Suggested target</th></tr></thead><tbody>{REPORT_AREAS.map(([key,label,target])=><tr key={key}><td>{label}</td><td>{summary?.by_area?.find(a=>a.key===key)?.count??'—'}</td><td>{target}</td></tr>)}</tbody></BatchTable></div>
      <p className="rc-muted">Targets require departmental approval. Case volumes are monitoring indicators, not success targets. The supervisor may review aggregate totals without opening confidential student support notes.</p>
    </>}
    {view==='attendance'&&<>
      <h4>Record Family Attendance</h4>
      <p className="rc-muted">Uses the existing daily family attendance form and records. There is no duplicate attendance database or second submission process.</p>
      {canRecord?<AttendanceWorkspace token={token} mode="family" academicYearId={academicYearId} onBack={()=>setView('summary')}/>:<p className="rc-muted">Family attendance entry is restricted to assigned attendance staff. The director and executive can monitor the aggregate attendance report above.</p>}
    </>}
    {view==='record'&&canRecord&&<form className="rc-form" onSubmit={submit}>
      <h4>Record an activity or follow-up</h4>
      <div className="rc-fields">
        <label>Activity date<input type="date" required max={today()} value={form.date} onChange={e=>change('date',e.target.value)}/></label>
        <label>Reporting area<select value={form.area} onChange={e=>setArea(e.target.value)}>{REPORT_AREAS.map(([key,label])=><option value={key} key={key}>{label}</option>)}</select></label>
        <label>Activity type<select value={form.activity_type} onChange={e=>change('activity_type',e.target.value)}>{(options?.types?.[form.area]||[]).map(item=><option key={item}>{item}</option>)}</select></label>
        <label>Family (optional)<select value={form.family} onChange={e=>setForm(f=>({...f,family:e.target.value,student:'',students:[]}))}><option value="">All families / department-wide</option>{(options?.families||[]).map(x=><option value={x.value} key={x.value}>{x.label}</option>)}</select></label>
        <div className="rc-span">
          <label htmlFor="rc-student-search">Students involved (optional — select zero, one or several)</label>
          <input id="rc-student-search" type="search" placeholder="Search students by name" value={studentSearch} onChange={e=>setStudentSearch(e.target.value)}/>
          <div className="rc-student-checks" style={{maxHeight:185,overflowY:'auto',border:'1px solid #d9d9d9',padding:10,borderRadius:8}}>
            {(form.family ? students : (options?.all_students||[])).filter(s=>s.label.toLowerCase().includes(studentSearch.toLowerCase())).map(s=><label key={s.value} style={{display:'flex',alignItems:'center',gap:8,marginBottom:6}}><input type="checkbox" checked={form.students.map(String).includes(String(s.value))} onChange={e=>setForm(f=>({...f,students:e.target.checked?[...f.students,s.value]:f.students.filter(v=>String(v)!==String(s.value))}))}/><span>{s.label}{!form.family&&s.family_label?' — '+s.family_label:''}</span></label>)}
          </div>
          <small className="rc-muted">{form.students.length} named student(s) selected. Family is optional. Total participants may also include staff and guardians.</small>
        </div>
                {/* ASYV_SELECTED_STUDENTS_V2: persistent selection independent of current search */}
        <div className="rc-selected-students" aria-live="polite">
          <div className="rc-selected-heading">
            <strong>Selected students ({form.students.length})</strong>
            {form.students.length>0 && <button type="button" className="rc-selected-clear" onClick={()=>setForm(f=>({...f,students:[]}))}>Clear all</button>}
          </div>
          {form.students.length===0 ? (
            <p className="rc-selected-empty">No students selected (optional).</p>
          ) : (
            <div className="rc-selected-chips">
              {form.students.map(studentId=>{
                const student = (options?.all_students||[]).find(s=>String(s.value)===String(studentId))
                  || students.find(s=>String(s.value)===String(studentId));
                return <span className="rc-selected-chip" key={String(studentId)}>
                  <span>{student?.label || 'Student selected'}{student?.family_label ? ' — '+student.family_label : ''}</span>
                  <button type="button" aria-label={'Remove '+(student?.label||'student')} title="Remove student" onClick={()=>setForm(f=>({...f,students:f.students.filter(x=>String(x)!==String(studentId))}))}>×</button>
                </span>;
              })}
            </div>
          )}
          <p className="rc-selected-help">Total participants below includes named students, staff, guardians and other participants.</p>
        </div>
<label>Total participants (including students, staff and guardians)<input type="number" required min={Math.max(1,form.students.length)} max="5000" value={form.participants} onChange={e=>change('participants',e.target.value)}/></label>
        <label>Status<select value={form.status} onChange={e=>change('status',e.target.value)}><option value="completed">Completed</option><option value="in_progress">In progress</option><option value="follow_up">Follow-up needed</option></select></label>
        <label>Follow-up date<input type="date" value={form.follow_up_date} onChange={e=>change('follow_up_date',e.target.value)}/></label>
        <label className="rc-span">Brief action / outcome<textarea required maxLength={2000} rows={3} value={form.description} onChange={e=>change('description',e.target.value)} placeholder="Brief factual summary; no confidential trauma or safeguarding details"/></label>
      </div>
      <p className="rc-muted">No internal student or family IDs are displayed. Sensitive clinical, trauma and safeguarding narratives must go through their restricted workflows.</p>
      <button type="submit" className="rc-submit" disabled={saving||!options}>{saving?'Saving…':'Save activity'}</button>
    </form>}
    {view==='records'&&canRecord&&<>
      <h4>Submitted residential activities</h4>
      <p className="rc-muted">Showing at most the latest 300 entries in the selected reporting period.</p>
      <div className="rc-table-wrap"><BatchTable className="rc-table"><thead><tr><th>Date</th><th>Area</th><th>Type</th><th>Family</th><th>Named students</th><th>Participants incl. staff</th><th>Outcome</th><th>Status</th></tr></thead><tbody>{records.map(r=><tr key={r.id}><td>{r.date}</td><td>{REPORT_AREAS.find(a=>a[0]===r.area)?.[1]}</td><td>{r.activity_type}</td><td>{r.family||'—'}</td><td>{r.students?.length?r.students.map(s=>s.label).join(', '):(r.student||'—')}</td><td>{r.participants}</td><td>{r.description}</td><td>{r.status.replaceAll('_',' ')}</td></tr>)}{!records.length&&<tr><td colSpan={8}>No recorded activities for this period.</td></tr>}</tbody></BatchTable></div>
    </>}
  </section>;
}
