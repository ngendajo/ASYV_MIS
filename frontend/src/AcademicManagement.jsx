import BatchTable from './BatchTable';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { api } from './api';
import SubSubjectCatalogue from './SubSubjectCatalogue';
import ClassWorkspace from './ClassWorkspace';
import './AcademicManagement.css';

const base = 'academics/';
const TYPE = {
  'level-combinations': [['level','Level','levels'],['combination','Combination','combinations'],['is_active','Active','bool']],
  subjects: [['name','Subject name','text'],['code','Code','text'],['department','Department','departments'],['is_active','Active','bool']],
  curricula: [['subject','Subject','subjects'],['level','Level','levels'],['version','Version','text'],['title','Title','text'],['is_active','Active','bool']],
  'combination-subjects': [['level_combination','Level-combination','level-combinations'],['subject','Subject','subjects'],['curriculum','Curriculum','curricula'],['planned_periods','Planned periods','number'],['is_active','Active','bool']],
  units: [['curriculum','Curriculum','curricula'],['number','Unit number','number'],['title','Unit title','text']],
  topics: [['unit','Unit','units'],['number','Topic number','number'],['title','Topic title','text'],['planned_periods','Planned periods','number']],
};
const TABS = [
  ['classes','Academic Classes'],['students','Student Placements'],['curriculum','Subjects & Curriculum'],['subsubjects','Sub-Subjects'],
  ['activities','Teaching Activities'],['coverage','Content Coverage'],['history','Teacher History'],
];
const norm = v => Array.isArray(v) ? v : v?.results || [];
const stringifyError = e => e?.message || String(e);
const label = (key, row) => {
  if (!row) return '';
  if (key === 'academic-years') return row.name;
  if (key === 'levels' || key === 'combinations' || key === 'departments' || key === 'subjects') return row.name;
  if (key === 'level-combinations') return row.label || 'Level and combination';
  if (key === 'curricula') return row.title + ' (' + row.version + ')';
  if (key === 'classes') return row.name || 'Academic class';
  if (key === 'class-subjects') return row.label || 'Class subject';
  if (key === 'units' || key === 'topics') return `${row.number}. ${row.title}`;
  if (key === 'people') return row.names || row.name || row.email;
  return row.name || row.title || 'Record';
};
function Select({name, value, options=[], onChange, required=false, placeholder='Search and select'}) {
  const [filter, setFilter] = useState('');
  const filtered = useMemo(() => options.filter(x => String(x.label).toLowerCase().includes(filter.toLowerCase())), [options, filter]);
  return <div className="acad-select"><label>{name}</label><input aria-label={'Search '+name} value={filter} onChange={e=>setFilter(e.target.value)} placeholder={placeholder}/><select required={required} value={value??''} onChange={e=>onChange(e.target.value)}><option value="">Select {name}</option>{filtered.map(o=><option key={o.value} value={o.value}>{o.label}</option>)}</select></div>;
}
function RemoteSelect({token, resource, labelText, value, onChange, required=false}) {
  const [query,setQuery]=useState('');
  const [items,setItems]=useState([]);
  const [next,setNext]=useState(null);
  useEffect(()=>{
    let live=true;
    const timer=setTimeout(()=>{
      api(`${base}choices/${resource}/?q=${encodeURIComponent(query)}&selected=${encodeURIComponent(value||'')}`,{token})
        .then(r=>{if(live){setItems(norm(r));setNext(r.next);}}).catch(()=>{if(live)setItems([]);});
    },200);
    return ()=>{live=false;clearTimeout(timer);};
  },[token,resource,query,value]);
  const loadMore=()=>{if(next)api(`${base}choices/${resource}/?q=${encodeURIComponent(query)}&page=${next}&selected=${encodeURIComponent(value||'')}`,{token}).then(r=>{setItems(old=>[...old,...norm(r).filter(x=>!old.some(y=>y.id===x.id))]);setNext(r.next);});};
  return <div className="acad-select"><label>{labelText}</label>
    <input placeholder={'Search '+labelText} value={query} onChange={e=>setQuery(e.target.value)}/>
    <select required={required} value={value||''} onChange={e=>onChange(e.target.value)}><option value="">Select {labelText}</option>{items.map(x=><option key={x.id} value={x.id}>{x.label}</option>)}</select>
    {next&&<button type="button" onClick={loadMore}>More matches</button>}
  </div>;
}
const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`; };
const dateYear = y => Boolean(y.start_date && y.end_date && y.start_date <= today() && today() <= y.end_date);
export default function AcademicManagement({token}) {
  const [tab,setTab] = useState('classes');
  const [year,setYear] = useState('');
  const [notice,setNotice] = useState('');
  const [placement,setPlacement] = useState({student:'',academic_class:'',enrolled_on:today()});
  const [closeForm,setCloseForm] = useState({enrollment:'',status:'completed',exited_on:today(),reason:''});
  const [transfer,setTransfer] = useState({enrollment:'',new_class:'',effective_on:today(),reason:''});
  const [historyStudent,setHistoryStudent] = useState('');
  const [studentHistory,setStudentHistory] = useState([]);
  const [enrollments,setEnrollments] = useState([]);
  const [placementSearch,setPlacementSearch] = useState('');
  const [activeChoices,setActiveChoices] = useState([]);
  const [yearNotFound,setYearNotFound] = useState(false);
  const [enrollmentCount,setEnrollmentCount] = useState(0);
  const [enrollmentPage,setEnrollmentPage] = useState(1);
  const [error,setError] = useState('');
  const [refs,setRefs] = useState({});
  const [resource,setResource] = useState('subjects');
  const [items,setItems] = useState([]);
  const [page,setPage] = useState(1);
  const [total,setTotal] = useState(0);
  const [busy,setBusy] = useState(false);
  const [form,setForm] = useState({});
  const [classForm,setClassForm] = useState({academic_year:'',level_combination:'',grade:'',sections:'A,B'});
  const [assignment,setAssignment] = useState({class_subject:'',teacher:'',role:'lead',start_date:today(),reason:''});
  const [activity,setActivity] = useState({class_subject:'',term:'',teaching_date:today(),title:'',periods_delivered:1,topics:''});
  const [progress,setProgress] = useState({class_subject:'',topic:'',status:'in_progress',start_date:today(),completed_date:'',remarks:''});
  const [detail,setDetail] = useState(null);
  const [coverage,setCoverage] = useState(null);
  const [filters,setFilters] = useState({academic_year:'',level:'',grade:'',class:'',subject:'',teacher:''});
  useEffect(()=>{if(year)setFilters(v=>({...v,academic_year:year}));},[year]);
  const [currentAssignments,setCurrentAssignments] = useState([]);
  const [history,setHistory] = useState([]);
  const [historyPage,setHistoryPage] = useState(1);
  const [historyCount,setHistoryCount] = useState(0);
  const idLookup = ref => (refs[ref]||[]).map(x=>({value:String(x.id),label:label(ref,x)}));
  const getList = async (key, options={}) => norm(await api(key==='academic-years'||key==='grades'||key==='levels'||key==='combinations'||key==='departments' ? `registry/manage/${key}/?choices=1` : `${base}records/${key}/?page_size=30&page=1`,{token, ...options}));
  async function loadRefs(){
    try {
      const keys = ['academic-years','levels','combinations','departments','grades','level-combinations','subjects','curricula','units','topics','classes','class-subjects'];
      const values = await Promise.all(keys.map(async k=>[k,await getList(k)]));
      // A dropdown may need more than 30: this is an initial choice list; refine backend search for large schools.
      setRefs(Object.fromEntries(values));
    } catch(e){setError(stringifyError(e));}
  }
  useEffect(()=>{if(token)loadRefs();},[token]);
  useEffect(()=>{const years=refs['academic-years']||[];if(!years.length)return;const matching=years.filter(dateYear);setYear(previous=>years.some(y=>String(y.id)===String(previous))?previous:(matching.length===1?String(matching[0].id):''));setYearNotFound(matching.length!==1);},[refs]);
  async function loadResource(which=resource,p=1){
    try {setBusy(true); const result=await api(`${base}records/${which}/?page=${p}&page_size=30`,{token});
      setItems(prev=>p===1?norm(result):[...prev,...norm(result).filter(v=>!prev.some(z=>z.id===v.id))]);setPage(p);setTotal(result.count??norm(result).length);
    }catch(e){setError(stringifyError(e));}finally{setBusy(false);}
  }
  useEffect(()=>{if(token && tab==='curriculum')loadResource(resource,1);},[token,tab,resource]);
  async function run(action,payload,after){try{setBusy(true);setError('');setNotice('');const result=await api(`${base}${action}`,{token,method:'POST',body:payload});setNotice('Saved successfully.');if(after)await after();return result;}catch(e){setError(stringifyError(e));return null;}finally{setBusy(false);}}
  async function createRecord(e){e.preventDefault();const payload={};for(const [field,,type] of TYPE[resource]){const v=form[field];payload[field]=type==='bool'?!!v:((v===''||v===undefined)?null:type==='number'?Number(v):(['text'].includes(type)?v:Number(v)));}
    await run(`records/${resource}/`,payload,async()=>{setForm({});await loadResource(resource,1);await loadRefs();});}
  async function loadEnrollments(p=1, q=placementSearch){
    if(!year){setEnrollments([]);setEnrollmentCount(0);return;}
    try {
      const data = await api(`registry/placement-directory/named-placements/?academic_year=${encodeURIComponent(year)}&page=${p}&q=${encodeURIComponent(q)}`,{token});
      setEnrollments(old=>p===1?norm(data):[...old,...norm(data).filter(item=>!old.some(v=>v.id===item.id))]);
      setEnrollmentCount(data.count||0);
      setEnrollmentPage(p);
    } catch(e){setError(stringifyError(e));}
  }
  async function loadActiveChoices(q=''){
    if(!year){setActiveChoices([]);return;}
    try { const d=await api(`registry/placement-directory/named-placements/?academic_year=${encodeURIComponent(year)}&page=1&active_only=1&q=${encodeURIComponent(q)}`,{token}); setActiveChoices(norm(d)); }
    catch(e){setError(stringifyError(e));}
  }
  async function loadStudentHistory(id=historyStudent){
    if(!id){setStudentHistory([]);return;}
    try {const result=await api(`${base}student-history/${id}/`,{token});setStudentHistory(result.results||[]);}
    catch(e){setError(stringifyError(e));}
  }
  useEffect(()=>{if(tab==='students'&&token&&year){loadEnrollments(1,'');loadActiveChoices('');setPlacementSearch('');setCloseForm(v=>({...v,enrollment:''}));setTransfer(v=>({...v,enrollment:''}));}},[tab,token,year]);
  useEffect(()=>{if(tab!=='students'||!year)return;const t=setTimeout(()=>{loadEnrollments(1,placementSearch);loadActiveChoices(placementSearch)},250);return()=>clearTimeout(t);},[placementSearch]);
  async function loadCoverage(){try{setBusy(true);const params=new URLSearchParams(Object.entries(filters).filter(([,v])=>v!==''));setCoverage(await api(`${base}coverage/?${params}`,{token}));}catch(e){setError(stringifyError(e));}finally{setBusy(false);}}
  async function loadHistory(p=1){try{const params=new URLSearchParams({page:String(p)});if(year)params.set('academic_year',year);const r=await api(`${base}named-teacher-history/?${params}`,{token});setHistory(x=>p===1?norm(r):[...x,...norm(r)]);setHistoryPage(p);setHistoryCount(r.count||0);}catch(e){setError(stringifyError(e));}}
  useEffect(()=>{if(tab==='coverage')loadCoverage();if(tab==='history')loadHistory();if(tab==='teachers')api(`${base}records/assignments/`,{token}).then(v=>setCurrentAssignments(norm(v))).catch(e=>setError(stringifyError(e)));},[tab,token,year]);
  useEffect(()=>{if(!progress.class_subject){setDetail(null);return;}api(`${base}units-topics/${progress.class_subject}/`,{token}).then(setDetail).catch(e=>setError(stringifyError(e)));},[progress.class_subject, token]);
  const opt=(key,n,v,onChange)=> <RemoteSelect token={token} resource={key} labelText={n} value={v} onChange={onChange}/>;
  return <section className="acad-module">
    <header><h2>Academic Management</h2><p>Classes · Curricula · Teachers · Units → Topics → Progress</p></header>
    <nav className="acad-tabs">{TABS.map(([key,n])=><button className={tab===key?'selected':''} key={key} onClick={()=>{setTab(key);setError('');setNotice('')}}>{n}</button>)}</nav>
    {tab!=='classes'&&<div className="cw-toolbar" style={{marginBottom:14}}><label style={{minWidth:220}}>Academic year <select value={year} onChange={e=>{setYear(e.target.value);setFilters(v=>({...v,academic_year:e.target.value}));}}><option value="">Select academic year</option>{(refs['academic-years']||[]).map(y=><option key={y.id} value={y.id}>{y.name}{dateYear(y)?' (current by date)':''}</option>)}</select></label><span className="cw-footnote">{yearNotFound&&!year?'No unique academic year contains today; please select one.':'Only records from the selected academic year are shown in class placements.'}</span></div>}
    {error&&<p className="acad-error" role="alert">{error}</p>}{notice&&<p className="acad-notice">{notice}</p>}
    {tab==='classes'&&<ClassWorkspace token={token} year={year} setYear={setYear} years={refs['academic-years']||[]} refs={refs} refreshRefs={loadRefs}/>}
    {tab==='students'&&<>
      <h3>Student Academic Class Placement</h3>
      <p>Showing {((refs['academic-years']||[]).find(y=>String(y.id)===String(year))||{}).name||'no academic year selected'}. Choose a year above to see other periods.</p>
      <p>One dated class placement is the academic history source. Previous registry records are retained for safe migration.</p>
      <form onSubmit={e=>{e.preventDefault();run('place-student/',placement,async()=>{await loadEnrollments(1);await loadStudentHistory(placement.student);});}}>
        <div className="acad-grid">
          <RemoteSelect required token={token} resource="students" labelText="Student" value={placement.student} onChange={v=>setPlacement({...placement,student:v})}/>
          <RemoteSelect required token={token} resource="classes" labelText="Academic Class" value={placement.academic_class} onChange={v=>setPlacement({...placement,academic_class:v})}/>
          <label>Enrollment date<input required type="date" value={placement.enrolled_on} onChange={e=>setPlacement({...placement,enrolled_on:e.target.value})}/></label>
        </div>
        <button disabled={busy}>Enroll Student</button>
      </form>
      <h3>Transfer Student to Another Class</h3>
      <label>Find current placement by student name or registration <input placeholder="Search student or class" value={placementSearch} onChange={e=>setPlacementSearch(e.target.value)}/></label>
      <form onSubmit={e=>{e.preventDefault();run('transfer-student/',transfer,async()=>{await loadEnrollments(1);await loadStudentHistory();});}}>
        <div className="acad-grid">
          <label>Current enrollment<select required value={transfer.enrollment} onChange={e=>setTransfer({...transfer,enrollment:e.target.value})}><option value="">Select current placement</option>{activeChoices.map(x=><option key={x.id} value={x.id}>{x.student_name} ({x.registration_number}) · {x.class_name}</option>)}</select></label>
          <RemoteSelect required token={token} resource="classes" labelText="Destination Class" value={transfer.new_class} onChange={v=>setTransfer({...transfer,new_class:v})}/>
          <label>Effective date<input required type="date" value={transfer.effective_on} onChange={e=>setTransfer({...transfer,effective_on:e.target.value})}/></label>
          <label>Reason<input value={transfer.reason} onChange={e=>setTransfer({...transfer,reason:e.target.value})}/></label>
        </div>
        <button disabled={busy}>Transfer and Preserve History</button>
      </form>
      <h3>Complete or Withdraw Placement</h3>
      <form onSubmit={e=>{e.preventDefault();run('close-enrollment/',{...closeForm,reason:closeForm.reason},()=>loadEnrollments(1));}}>
        <div className="acad-grid">
          <label>Current enrollment<select required value={closeForm.enrollment} onChange={e=>setCloseForm({...closeForm,enrollment:e.target.value})}><option value="">Select current placement</option>{activeChoices.map(x=><option key={x.id} value={x.id}>{x.student_name} ({x.registration_number}) · {x.class_name}</option>)}</select></label>
          <label>Closing status<select value={closeForm.status} onChange={e=>setCloseForm({...closeForm,status:e.target.value})}><option value="completed">Completed</option><option value="withdrawn">Withdrawn</option></select></label>
          <label>Last attendance date<input required type="date" value={closeForm.exited_on} onChange={e=>setCloseForm({...closeForm,exited_on:e.target.value})}/></label>
          <label>Reason<input value={closeForm.reason} onChange={e=>setCloseForm({...closeForm,reason:e.target.value})}/></label>
        </div><button disabled={busy}>Close Placement</button>
      </form>
      <h3>Student History</h3>
      <RemoteSelect token={token} resource="students" labelText="Select student for academic history" value={historyStudent} onChange={v=>{setHistoryStudent(v);loadStudentHistory(v);}}/>
      <BatchTable><thead><tr><th>Academic Year</th><th>Grade</th><th>Level</th><th>Combination</th><th>Class</th><th>Start</th><th>End</th><th>Status</th></tr></thead><tbody>
        {studentHistory.map(row=><tr key={row.id}><td>{row.academic_year}</td><td>{row.grade||'—'}</td><td>{row.level}</td><td>{row.combination}</td><td>{row.class}</td><td>{row.enrolled_on}</td><td>{row.exited_on||'—'}</td><td>{row.status}</td></tr>)}
      </tbody></BatchTable>
      <h3>Recent Class Enrollments</h3>
      <BatchTable><thead><tr><th>#</th><th>Student</th><th>Registration</th><th>Class</th><th>From</th><th>To</th><th>Status</th></tr></thead><tbody>
        {enrollments.map((row,i)=><tr key={row.id}><td>{i+1}</td><td>{row.student_name||'Name unavailable'}</td><td>{row.registration_number||'—'}</td><td>{row.class_name||'Class unavailable'}</td><td>{row.enrolled_on}</td><td>{row.exited_on||'—'}</td><td>{row.status}</td></tr>)}
      </tbody></BatchTable>{enrollments.length<enrollmentCount&&<button onClick={()=>loadEnrollments(enrollmentPage+1)} disabled={busy}>Load next 30</button>}
    </>}
    {tab==='subsubjects' && <SubSubjectCatalogue token={token} />}
    {tab==='curriculum'&&<><h3>Subjects and Curriculum</h3><div className="acad-tabs">{Object.keys(TYPE).map(k=><button key={k} onClick={()=>{setResource(k);setForm({})}} className={resource===k?'selected':''}>{k.replace(/-/g,' ')}</button>)}</div>
      <form onSubmit={createRecord}><div className="acad-grid">{TYPE[resource].map(([key,name,type])=><div key={key}>{type==='bool'?<label><input type="checkbox" checked={!!form[key]} onChange={e=>setForm({...form,[key]:e.target.checked})}/>{name}</label>:type==='text'||type==='number'?<label>{name}<input required type={type} min={type==='number'?0:undefined} value={form[key]??''} onChange={e=>setForm({...form,[key]:e.target.value})}/></label>:<Select required name={name} value={form[key]||''} options={idLookup(type)} onChange={v=>setForm({...form,[key]:v})}/>}</div>)}</div><button disabled={busy}>Add record</button></form>
      <BatchTable><thead><tr><th>Record</th><th>Details</th></tr></thead><tbody>{items.map(row=><tr key={row.id}><td>{label(resource,row)}</td><td>{TYPE[resource].map(([field,n,type])=><span className="acad-chip" key={field}>{n}: {type==='bool'?(row[field]?'Yes':'No'):idLookup(type).find(x=>x.value===String(row[field]))?.label||String(row[field]??'—')}</span>)}</td></tr>)}</tbody></BatchTable>{items.length<total&&<button onClick={()=>loadResource(resource,page+1)} disabled={busy}>Load next 30</button>}</>}
    {tab==='teachers'&&<><h3>Teacher assignments are managed inside each class</h3><p>Open Academic Classes → choose a class → Subjects → Assign teacher. For split subjects, assign each sub-subject individually. Historical assignments remain available in Teacher Assignment History.</p></>}
    {tab==='activities'&&<><h3>Daily Teaching Activity</h3><form onSubmit={e=>{e.preventDefault();run('record-activity/',{...activity,topics:activity.topics.split(',').filter(Boolean).map(Number)},()=>setActivity({...activity,title:'',topics:''}));}}><div className="acad-grid">
      {opt('class-subjects','Class Subject',activity.class_subject,v=>setActivity({...activity,class_subject:v}))}
      <RemoteSelect required token={token} resource="terms" labelText="Term" value={activity.term} onChange={v=>setActivity({...activity,term:v})}/>
      <label>Date<input type="date" value={activity.teaching_date} onChange={e=>setActivity({...activity,teaching_date:e.target.value})} required/></label>
      <label>Activity title<input value={activity.title} onChange={e=>setActivity({...activity,title:e.target.value})} required/></label>
      <label>Periods delivered<input type="number" min="1" value={activity.periods_delivered} onChange={e=>setActivity({...activity,periods_delivered:Number(e.target.value)})} required/></label>
      <label>Topics covered (optional, comma-separated IDs pending multi-select upgrade)<input value={activity.topics} onChange={e=>setActivity({...activity,topics:e.target.value})} /></label>
    </div><button disabled={busy}>Record lesson</button></form><h3>Update Topic Progress</h3><div className="acad-grid">
      {opt('class-subjects','Class Subject',progress.class_subject,v=>setProgress({...progress,class_subject:v,topic:''}))}
      <Select name="Topic" value={progress.topic} onChange={v=>setProgress({...progress,topic:v})} options={(detail?.units||[]).flatMap(u=>u.topics.map(t=>({value:String(t.id),label:`${u.number}.${t.number} ${t.title}`})))}/>
      <label>Status<select value={progress.status} onChange={e=>setProgress({...progress,status:e.target.value})}><option value="not_started">Not Started</option><option value="in_progress">In Progress</option><option value="completed">Completed</option></select></label>
      <label>Start date<input type="date" value={progress.start_date} onChange={e=>setProgress({...progress,start_date:e.target.value})}/></label>
      <label>Completed date<input type="date" value={progress.completed_date} onChange={e=>setProgress({...progress,completed_date:e.target.value})}/></label>
      <label>Remarks<input value={progress.remarks} onChange={e=>setProgress({...progress,remarks:e.target.value})}/></label>
    </div><button disabled={busy||!progress.topic} onClick={()=>run('update-progress/',progress,async()=>setDetail(await api(`${base}units-topics/${progress.class_subject}/`,{token})))}>Save topic progress</button>
      {detail?.units.map(u=><div className="acad-unit" key={u.id}><h4>Unit {u.number}: {u.title}</h4>{u.topics.map(t=><p key={t.id}>{t.number}. {t.title} — <strong>{t.status.replace('_',' ')}</strong></p>)}</div>)}</>}
    {tab==='coverage'&&<><h3>Content Coverage</h3><div className="acad-grid">{[['academic-years','academic_year','Academic year'],['levels','level','Level'],['classes','class','Class'],['subjects','subject','Subject']].map(([key,id,n])=><Select key={id} name={n} value={filters[id]} options={idLookup(key)} onChange={v=>setFilters({...filters,[id]:v})}/>)}</div><button disabled={busy} onClick={loadCoverage}>Apply filters</button>
    {coverage&&<><div className="acad-stats"><strong>{coverage.overall.percent??'N/A'}% complete</strong><span>Completed: {coverage.overall.completed}</span><span>In progress: {coverage.overall.in_progress}</span><span>Not started: {coverage.overall.not_started}</span><span>Periods: {coverage.overall.delivered_periods}/{coverage.overall.planned_periods}</span></div><BatchTable><thead><tr><th>Class</th><th>Subject</th><th>Completed / Total</th><th>Coverage</th><th>Periods delivered / planned</th></tr></thead><tbody>{coverage.subjects.map(s=><tr key={s.class_subject_id}><td>{s.class_name}</td><td>{s.subject}</td><td>{s.completed}/{s.total}</td><td>{s.percent??'N/A'}%</td><td>{s.delivered_periods}/{s.planned_periods}</td></tr>)}</tbody></BatchTable></>}
    </>}
    {tab==='history'&&<><h3>Teacher Assignment History</h3><p>Class, subject and teacher names are shown for both main subjects and sub-subjects.</p><div style={{overflowX:'auto'}}><BatchTable><thead><tr><th>Class</th><th>Main subject</th><th>Sub-subject</th><th>Teacher</th><th>Role</th><th>From</th><th>To</th><th>Reason</th></tr></thead><tbody>{history.map(a=><tr key={a.key}><td>{a.class_name||'Class unavailable'}</td><td>{a.subject_name||'Subject unavailable'}</td><td>{a.sub_subject_name||'—'}</td><td>{a.teacher_name||'Teacher unavailable'}</td><td>{a.role==='lead'?'Lead teacher':a.role==='co'?'Co-teacher':a.role}</td><td>{a.start_date}</td><td>{a.end_date||'Current'}</td><td>{a.end_reason||'—'}</td></tr>)}</tbody></BatchTable></div>{!history.length&&<p>No teacher assignment history found for this academic year.</p>}{history.length<historyCount&&<button onClick={()=>loadHistory(historyPage+1)}>Load next 30</button>}</>}
  </section>;
}
