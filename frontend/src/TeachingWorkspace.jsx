// ASYV_UNIQUE_CLASS_CARDS_V1
// ASYV_TEACHING_MERGED_TABS_V1
import React,{useEffect,useState,useRef} from 'react';
import {LayoutDashboard,ClipboardList,BookOpen} from 'lucide-react';
import BatchTable from './BatchTable';
import WeeklyProjects, {ProjectUpdateSummary} from './WeeklyProjects';
import './TeachingWorkspaceNavigation.css'; // ASYV_TEACHING_NAV_V2
const today=()=>{const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`};
const sections=[['homeroom','Homeroom meetings'],['reflection','Weekly highlights'],['assessment','Assessment status'],['notebook','Notebook checking'],['incident','Student incidents'],['project','Projects & practical work']];
// ASYV_TEACHING_REPORT_ACTIONS_V3
function Entry({initial='',save,disabled=false,auto=false,label='Report details',buttonLabel='Save item',allowEmpty=false}) {
 const [v,setV]=useState(initial),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const saved=useRef(initial),lock=useRef(false),saveRef=useRef(save),timer=useRef(null);
 saveRef.current=save;
 const dirty=v!==saved.current;
 async function commit(){
  clearTimeout(timer.current);
  if(lock.current||disabled||(auto&&!dirty)||(!allowEmpty&&!v.trim()))return;
  lock.current=true;setBusy(true);setError('');
  try{await saveRef.current(v);saved.current=auto?v:initial;if(!auto&&!initial)setV('');}
  catch(e){setError(e.message||String(e));}
  finally{lock.current=false;setBusy(false);}
 }
 useEffect(()=>{
  if(!auto||disabled||busy||!dirty||error)return;
  timer.current=setTimeout(commit,900);
  return()=>clearTimeout(timer.current);
 },[auto,disabled,busy,v,dirty,error]);
 return <div className="asyv-report-entry">
  <textarea aria-label={label} placeholder={auto?'Type notes; changes save automatically…':'Enter details. Press Enter to save; Shift + Enter for a new line.'} rows={3} value={v} disabled={disabled||busy} onChange={e=>{setV(e.target.value);setError('')}} onBlur={()=>{if(auto)commit()}} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();if(!e.repeat)commit()}}}/>
  <div className="asyv-report-actions">{(!auto||error)&&<button type="button" className="asyv-report-primary" disabled={busy||disabled||(!allowEmpty&&!v.trim())} onClick={commit}>{busy?'Saving…':error?'Retry save':buttonLabel}</button>}
   <small role="status">{busy?'Saving…':error?'Not saved — retry':auto?(dirty?'Unsaved changes':'Changes saved'):'Enter to save · Shift + Enter for a new line'}</small></div>
  {error&&<p className="lfhs-reports-error" role="alert">{error}</p>}
 </div>;
}
function Item({apiSave,item,kind,assignments,homerooms=[]}) {
 const [open,setOpen]=useState(false),[title,setTitle]=useState(item?.title||''),[count,setCount]=useState(item?.count||0),[cs,setCs]=useState(item?.class_subject||''),[deleting,setDeleting]=useState(false),[error,setError]=useState('');
 const deletingRef=useRef(false);
 // ASYV_REPORT_SUBSUBJECT_V1
 const [sub,setSub]=useState(item?.class_sub_subject||'');
 // ASYV_MULTICLASS_ASSESSMENTS_V1
 const [assessmentClasses,setAssessmentClasses]=useState((item?.assessment_class_subjects||[]).map(String));
 const [hc,setHc]=useState(item?.homeroom_class||'');
 const reset=()=>{setHc(item?.homeroom_class||'');setTitle(item?.title||'');setCount(item?.count||0);setCs(item?.class_subject||'');setSub(item?.class_sub_subject||'');setAssessmentClasses((item?.assessment_class_subjects||[]).map(String));};
 async function remove(){if(deletingRef.current||!window.confirm('Delete this report item?'))return;deletingRef.current=true;setDeleting(true);setError('');try{await apiSave({action:'delete_item',id:item.id})}catch(e){setError(e.message)}finally{deletingRef.current=false;setDeleting(false)}}
 return <div className="asyv-report-item">
  {item&&<p className="asyv-report-description">{item.title&&<strong>{item.title} — </strong>}{item.homeroom_class_name&&<strong>{item.homeroom_class_name} · </strong>}{!item.homeroom_class_name&&reportContext(item)&&<strong>{reportContext(item)} · </strong>}{cleanReportText(item.description)} {item.count>0&&`(${item.count})`}</p>}
  <div className="asyv-report-actions">
   {!open&&<button type="button" className={item?'asyv-report-secondary':'asyv-report-primary'} disabled={deleting} onClick={()=>{reset();setOpen(true)}}>{item?'Edit':'+ Add item'}</button>}
   {item&&!open&&<button type="button" className="asyv-report-danger" disabled={deleting} onClick={remove}>{deleting?'Deleting…':'Delete'}</button>}
   {open&&<button type="button" className="asyv-report-secondary" onClick={()=>{reset();setOpen(false)}}>Cancel</button>}
  </div>
  {error&&<p role="alert" className="lfhs-reports-error">{error}</p>}
  {open&&<div className="asyv-report-form"><div className="asyv-report-fields">
   {/* ASYV_ASSESSMENT_TYPE_SELECT_V1 */}
   {kind==='assessment'?<label>Assessment type<select required value={title} onChange={e=>setTitle(e.target.value)}>
     <option value="">Select assessment type</option>
     {Object.entries({quiz:'Quiz',test:'Test',end_of_unit_test:'End of Unit Test',assessment:'Assessment',homework:'Homework',assignment:'Assignment',midterm:'Midterm',project:'Project',exam:'Exam',practical:'Practical assessment',presentation:'Presentation',other:'Other'}).map(([value,label])=><option key={value} value={value}>{label}</option>)}
     {title&&!['quiz','test','end_of_unit_test','assessment','homework','assignment','midterm','project','exam','practical','presentation','other'].includes(title)&&<option value={title}>{title} (existing type)</option>}
   </select></label>:<label>Title / type<input value={title} onChange={e=>setTitle(e.target.value)}/></label>}
   {kind==='homeroom'?<label>Homeroom class<select required value={hc} onChange={e=>setHc(e.target.value)}><option value="">Choose appointed class</option>{Array.from(new Map(homerooms.map(h=>[h.id,h])).values()).map(h=><option key={h.id} value={h.id}>{h.name} · {h.role}</option>)}</select></label>:<label>Class / subject<select value={cs} onChange={e=>{setAssessmentClasses(prev=>prev.filter(x=>x!==String(cs)));setCs(e.target.value);setSub('')}}><option value="">General</option>{Array.from(new Map(assignments.map(a=>[a.class_subject,a])).values()).map(a=><option key={a.class_subject} value={a.class_subject}>{a.class_name} · {a.subject}</option>)}</select></label>}
   {kind!=='homeroom'&&cs&&<label>Sub-subject<select value={sub} onChange={e=>setSub(e.target.value)}><option value="">General / parent subject</option>{Array.from(new Map(assignments.filter(a=>String(a.class_subject)===String(cs)&&a.class_sub_subject).map(a=>[a.class_sub_subject,a])).values()).map(a=><option key={a.class_sub_subject} value={a.class_sub_subject}>{a.sub_subject}</option>)}{sub&&!assignments.some(a=>String(a.class_subject)===String(cs)&&String(a.class_sub_subject)===String(sub))&&<option value={sub} disabled>{item?.display_sub_subject||'Existing sub-subject (not assigned)'}</option>}</select></label>}
   {kind==='assessment'&&<fieldset style={{minWidth:0}}><legend>Additional class / subject combinations</legend><small>Choose all other classes covered by this assessment. Quantity is recorded only once.</small><div style={{maxHeight:220,overflowY:'auto'}}>{Array.from(new Map(assignments.map(a=>[String(a.class_subject),a])).values()).filter(a=>String(a.class_subject)!==String(cs)).map(a=><label key={a.class_subject} style={{display:'flex',flexDirection:'row',alignItems:'center',gap:8}}><input style={{width:'auto'}} type="checkbox" checked={assessmentClasses.includes(String(a.class_subject))} onChange={e=>setAssessmentClasses(prev=>e.target.checked?[...new Set([...prev,String(a.class_subject)])]:prev.filter(x=>x!==String(a.class_subject)))}/>{a.class_name} · {a.subject}</label>)}{assessmentClasses.filter(id=>!assignments.some(a=>String(a.class_subject)===id)).map(id=><label key={id} style={{display:'flex',flexDirection:'row',gap:8}}><input style={{width:'auto'}} type="checkbox" checked onChange={()=>setAssessmentClasses(prev=>prev.filter(x=>x!==id))}/>{item?.assessment_class_labels?.find(x=>String(x.id)===id)?.label||'Historical class (not currently assigned)'}</label>)}</div></fieldset>}
   <label>Quantity<input type="number" min="0" step="1" value={count} onChange={e=>setCount(e.target.value)}/></label></div>
   <Entry initial={item?.description||''} save={async description=>{if(!Number.isInteger(Number(count))||Number(count)<0)throw new Error('Enter a nonnegative whole number for quantity.');if(kind==='homeroom'&&!hc)throw new Error('Select your appointed homeroom class.');if(kind==='assessment'&&!title.trim())throw new Error('Select an assessment type.');await apiSave({action:'item',id:item?.id,kind,title,count:Number(count),class_subject:kind==='homeroom'?0:cs||0,class_sub_subject:kind==='homeroom'?0:sub||0,assessment_class_subjects:kind==='assessment'?assessmentClasses:[],homeroom_class:kind==='homeroom'?hc:0,description});reset();setOpen(false)}}/>
  </div>}
 </div>;
}
// ASYV_REPORT_DISPLAY_V1
function cleanReportText(value){
  return String(value??'').replace(/\s*\[(?:Legacy\s+[^\]\r\n]*?\s+record\s+ID|Legacy\s+teacher\s+report\s+ID|Old\s+level\s*\/\s*combination|Old\s+subject-combination\s+ID|Old\s+added_by\s+ID)\s*:\s*[^\]\r\n]+\]/gi,'').trim();
}
function reportContext(item){
  if(item.kind==='assessment'&&item.assessment_class_labels?.length){
    return item.assessment_class_labels.map(x=>x.label+(String(x.id)===String(item.class_subject)&&item.display_sub_subject?' · '+item.display_sub_subject:'')).join('; ');
  }
  const names=[item.display_class||item.homeroom_class_name,item.display_subject,item.display_sub_subject].filter(Boolean);
  if(names.length)return names.join(' · ');
  if(/\[Old\s+(?:level\s*\/\s*combination|subject-combination\s+ID)\s*:/i.test(item.description||''))return 'Class not yet linked';
  return '';
}
function ReportReadView({report}){
  if(!report)return <p>No report recorded.</p>;
  return <div style={{display:'grid',gap:12,minWidth:0}}>
    {cleanReportText(report.other_notes)&&<section><h4>Other notes</h4><p style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{cleanReportText(report.other_notes)}</p></section>}
    <ProjectUpdateSummary updates={report.project_updates||[]}/>
    {sections.filter(([kind])=>kind!=='project'||(report.items||[]).some(i=>i.kind==='project')).map(([kind,label])=>{const items=(report.items||[]).filter(i=>i.kind===kind);return <section key={kind} style={{border:'1px solid #dce7df',borderRadius:10,padding:12,minWidth:0}}><h4 style={{margin:'0 0 8px'}}>{label} ({items.length})</h4>{items.length?<ol style={{paddingLeft:22}}>{items.map(i=><li key={i.id} style={{marginBottom:10,overflowWrap:'anywhere'}}>{reportContext(i)&&<strong style={{display:'block'}}>{reportContext(i)}</strong>}{i.title&&<strong>{cleanReportText(i.title)} — </strong>}<span style={{whiteSpace:'pre-wrap'}}>{cleanReportText(i.description)}</span>{Number(i.count)>0&&<span> · Quantity: {i.count}</span>}</li>)}</ol>:<p>0 recorded items.</p>}</section>})}
  </div>;
}
export default function TeachingWorkspace({api,academicYearId,mode='teacher'}){const [date,setDate]=useState(today),[department,setDepartment]=useState(''),[tab,setTab]=useState('overview'),[data,setData]=useState(null),[loadedQuery,setLoadedQuery]=useState(''),[error,setError]=useState(''),[message,setMessage]=useState(''),[revision,setRevision]=useState(0),[projectAssignment,setProjectAssignment]=useState(''),[title,setTitle]=useState('');useEffect(()=>{setTab(previous=>['overview','reports',...(mode==='teacher'?['loans','overdue']:[])].includes(previous)?previous:['projects','hod'].includes(previous)?'reports':'overview')},[mode]);const params={year:academicYearId,date,department,mode};const query=new URLSearchParams(params).toString();useEffect(()=>{if(!academicYearId)return;let live=true;setError('');api('teaching-workspace/?'+query).then(d=>{if(live){setData(d);setLoadedQuery(query);if(mode==='hod'&&!department&&d.departments.length)setDepartment(String(d.departments[0].id))}}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[api,query,revision]);async function save(body){setMessage('Saving…');try{await api('teaching-workspace/','POST',{...params,...body});setMessage('Saved');setRevision(x=>x+1)}catch(e){setMessage('Not saved');throw e}}const rows=data?.assignments||[],reports=data?.reports||[],own=reports[0],projects=data?.projects||[];const tabs=[['overview','Overview',LayoutDashboard],['reports','Weekly Report',ClipboardList],...(mode==='teacher'?[['loans','Borrowed books',BookOpen],['overdue','Overdue books',BookOpen]]:[])];return <section className="lfhs-reports-panel asyv-teaching-workspace"><h2>{mode==='hod'?'Head of Department Dashboard':'Teacher Dashboard'}</h2><div className="lfhs-reports-form-row"><label>Reporting date<input type="date" value={date} max={today()} onChange={e=>setDate(e.target.value)}/></label>{mode==='hod'&&<label>Department<select value={department} onChange={e=>setDepartment(e.target.value)}><option value="">Select department</option>{(data?.departments||[]).map(d=><option key={d.id} value={d.id}>{d.name}</option>)}</select></label>}</div><nav className="asyv-teaching-nav" aria-label="Teaching dashboard navigation">{tabs.map(([id,label,Icon])=><button key={id} type="button" aria-pressed={tab===id} className={tab===id?'active':''} onClick={()=>setTab(id)}><Icon size={16}/> {label}</button>)}</nav><p role="status">{message}</p>{error&&<p role="alert">{error}</p>}{!academicYearId&&<p>Select academic year first.</p>}{data&&loadedQuery===query&&<><p>Term {data.term??'—'} · {data.week_start} to {data.week_end}</p>{tab==='overview'&&<><div className="lfhs-reports-cards">{[['Teachers',data.people.length],['Classes',new Set(rows.map(a=>a.class_id)).size],['Subjects',new Set(rows.map(a=>a.subject)).size],['Sub-subjects',new Set(rows.map(a=>a.sub_subject).filter(Boolean)).size],['Reported',reports.filter(r=>r.reported).length],['Projects',projects.length]].map(([k,v])=><div className="lfhs-reports-stat" key={k}><strong>{v}</strong><span>{k}</span></div>)}</div><TeachingClassCards key={query} rows={rows} mode={mode}/></>}{tab==='overview'&&mode==='hod'&&<div className="lfhs-reports-table-scroll"><h3>Department members</h3><BatchTable><thead><tr><th>Teacher</th><th>Subjects</th><th>Sub-subjects</th><th>Weekly report</th></tr></thead><tbody>{data.people.map(p=><tr key={p.id}><td>{p.names}</td><td>{[...new Set(rows.filter(a=>a.teacher===p.id).map(a=>a.subject))].join(', ')||'—'}</td><td>{[...new Set(rows.filter(a=>a.teacher===p.id).map(a=>a.sub_subject).filter(Boolean))].join(', ')||'—'}</td><td>{reports.find(r=>r.teacher===p.id)?.reported?'Reported':'Not started'}</td></tr>)}</tbody></BatchTable></div>}{tab==='reports'&&mode==='hod'&&<h3>Teacher weekly reports</h3>}{tab==='reports'&&(mode==='teacher'?<div key={query}><h3>Other notes</h3><Entry key={query+':notes'} auto allowEmpty label="Other notes" initial={own?.other_notes||''} disabled={!data.can_write_teacher} save={description=>save({action:'notes',description})}/><WeeklyProjects key={query+':weekly-projects'} projects={projects} rows={rows} date={date} save={save} editable={data.can_write_teacher&&own?.status!=='submitted'} week={data.week_start}/>{/* Legacy project entries: read-only */}{(own?.items||[]).some(i=>i.kind==='project')&&<details className="asyv-report-section"><summary>Historical project notes</summary><ol>{(own?.items||[]).filter(i=>i.kind==='project').map(i=><li key={i.id}><strong>{i.title||''}</strong><p style={{whiteSpace:'pre-wrap'}}>{i.description}</p></li>)}</ol></details>}{sections.filter(([kind])=>kind!=='project').map(([kind,label])=><section className="asyv-report-section" key={kind}><h3>{label} ({(own?.items||[]).filter(i=>i.kind===kind).length})</h3>{(own?.items||[]).filter(i=>i.kind===kind).map(item=><Item key={item.id} item={item} kind={kind} apiSave={save} assignments={rows} homerooms={data.homerooms||[]}/>)}{data.can_write_teacher&&kind!=='project'&&(kind!=='homeroom'||data.homerooms?.length>0)&&<Item kind={kind} apiSave={save} assignments={rows} homerooms={data.homerooms||[]}/>} {kind==='homeroom'&&!data.homerooms?.length&&<p>Only appointed homeroom teachers can add meetings for this week.</p>}</section>)}</div>:data.people.map(p=>{const r=reports.find(r=>r.teacher===p.id);return <details key={p.id}><summary>{p.names} · {r?.reported?'Reported':'Not started'}</summary><ReportReadView report={r}/></details>}))}{tab==='reports'&&mode==='hod'&&<h3>HoD weekly report</h3>}{tab==='reports'&&mode==='hod'&&[['collaboration_teamwork','Collaboration and teamwork'],['hod_notes_reflections','HoD notes, successes, challenges, recommendations and next steps']].map(([field,label])=><section className="asyv-report-section" key={query+field}><h3>{label}</h3><Entry auto allowEmpty label={label} initial={data.hod_report?.[field]||''} disabled={!data.can_write_hod} save={description=>save({action:'hod_notes',field,description})}/></section>)}{tab==='reports'&&mode==='hod'&&<h3>Department projects and progress</h3>}{tab==='reports'&&mode==='hod'&&<WeeklyProjects key={query+':project-tab'} projects={projects} rows={rows} date={date} save={save} editable={mode==='teacher'&&data.can_write_teacher&&own?.status!=='submitted'} week={data.week_start}/>}{['loans','overdue'].includes(tab)&&<div className="lfhs-reports-table-scroll"><BatchTable><thead><tr><th>Book</th><th>Issued</th><th>Due</th><th>Days overdue</th></tr></thead><tbody>{(data.loans||[]).filter(l=>tab!=='overdue'||Number(l.overdue)>0).map(l=><tr key={l.id}><td>{l.book}</td><td>{l.issued}</td><td>{l.due}</td><td>{l.overdue}</td></tr>)}</tbody></BatchTable></div>}</>}<p style={{textAlign:'center'}}>© {new Date().getFullYear()} ASYV MIS. All rights reserved.</p></section>}
function Project({p,save,editable}){const [status,setStatus]=useState('in_progress');return <section className="asyv-report-section"><h3>{p.title}</h3><p>{p.description}</p>{p.reports.map(r=><p key={r.id}>{r.status} · {r.description}</p>)}{editable&&<><select value={status} onChange={e=>setStatus(e.target.value)}>{['assigned','in_progress','completed'].map(x=><option key={x}>{x}</option>)}</select><Entry buttonLabel="+ Add progress item" save={description=>save({action:'progress',id:p.id,status,description})}/></>}</section>}


function buildTeachingClasses(rows){
 const classes=new Map();
 const norm=v=>String(v??'').trim().toLowerCase();
 for(const a of rows){
  const ck=String(a.class_id??norm(a.class_name));
  if(!classes.has(ck))classes.set(ck,{key:ck,name:a.class_name||'Class not recorded',subjects:new Map(),teachers:new Map()});
  const c=classes.get(ck), sk=norm(a.subject)||String(a.class_subject??'unknown');
  if(!c.subjects.has(sk))c.subjects.set(sk,{key:sk,name:a.subject||'Subject not recorded',teachers:new Map(),subs:new Map()});
  const s=c.subjects.get(sk), teacher={name:a.teacher_name||'Teacher not recorded',role:String(a.role||''),key:String(a.teacher??norm(a.teacher_name))};
  const tk=teacher.key+'|'+norm(teacher.role);
  c.teachers.set(teacher.key,teacher.name);
  if(a.sub_subject){const subkey=norm(a.sub_subject);if(!s.subs.has(subkey))s.subs.set(subkey,{key:subkey,name:a.sub_subject,teachers:new Map()});s.subs.get(subkey).teachers.set(tk,teacher);}
  else s.teachers.set(tk,teacher);
 }
 return [...classes.values()].sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true}));
}
function TeachingClassCards({rows,mode}){
 const [search,setSearch]=useState(''),[teacher,setTeacher]=useState(''),[selected,setSelected]=useState(''),[limit,setLimit]=useState(30),[subjectLimit,setSubjectLimit]=useState(30);
 const classes=buildTeachingClasses(rows), teachers=new Map();
 for(const c of classes)for(const [id,name] of c.teachers)teachers.set(id,name);
 const q=search.trim().toLowerCase();
 const visible=classes.filter(c=>(!teacher||c.teachers.has(teacher))&&(!q||[c.name,...c.teachers.values(),...[...c.subjects.values()].flatMap(s=>[s.name,...[...s.subs.values()].map(x=>x.name)])].join(' ').toLowerCase().includes(q)));
 const current=visible.find(c=>c.key===selected);
 const card={border:'1px solid #cfdfd5',borderRadius:12,padding:14,background:'#fff',color:'#174d39',textAlign:'left',minWidth:0,overflowWrap:'anywhere'};
 const grid={display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(min(100%,230px),1fr))',gap:12};
 const role=r=>({lead:'Lead teacher',co:'Co-teacher',co_teacher:'Co-teacher',assistant:'Assistant teacher'}[r.toLowerCase()]||r||'Role not recorded');
 const lines=(map,leadOnly=false)=>{const list=[...map.values()].filter(t=>!leadOnly||t.role.trim().toLowerCase()==='lead');return list.length?list.map(t=><div key={t.key+'|'+t.role} style={{marginTop:5}}>{t.name} <small>· {role(t.role)}</small></div>):<small>No {leadOnly?'lead teacher':'teacher'} recorded in this workspace</small>};
 const more=(e,set,n)=>{const el=e.currentTarget;if(el.scrollHeight-el.scrollTop-el.clientHeight<80)set(v=>Math.min(n,v+30))};
 return <section className="asyv-report-section" style={{minWidth:0}}><h3>{mode==='hod'?'Department classes':'My classes'}</h3>
 <div style={{display:'flex',gap:12,flexWrap:'wrap',marginBottom:12}}><label style={{flex:'1 1 220px'}}>Search classes, subjects or teachers<input value={search} onChange={e=>{setSearch(e.target.value);setLimit(30);setSubjectLimit(30)}} placeholder="Search…" style={{width:'100%'}}/></label>{mode==='hod'&&<label style={{flex:'1 1 200px'}}>Teacher<select value={teacher} onChange={e=>{setTeacher(e.target.value);setLimit(30);setSubjectLimit(30)}} style={{width:'100%'}}><option value="">All teachers</option>{[...teachers].sort((a,b)=>a[1].localeCompare(b[1])).map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>}</div>
 <p>{visible.length} unique classes</p><div style={{maxHeight:600,overflowY:'auto',padding:3}} onScroll={e=>more(e,setLimit,visible.length)}><div style={grid}>{visible.slice(0,limit).map((c,i)=><button type="button" key={c.key} aria-pressed={selected===c.key} onClick={()=>{setSelected(c.key);setSubjectLimit(30)}} style={{...card,cursor:'pointer',background:selected===c.key?'#e5f2e9':'#fff',borderColor:selected===c.key?'#347b59':'#cfdfd5'}}><strong style={{display:'block',fontSize:18}}>{i+1}. {c.name}</strong><span>{c.subjects.size} {c.subjects.size===1?'subject':'subjects'}</span>{mode==='hod'&&<small style={{display:'block',marginTop:6}}>{[...c.teachers.values()].sort().join(' · ')}</small>}<small style={{display:'block',marginTop:8}}>View subjects →</small></button>)}</div></div>{!visible.length&&<p>No matching classes.</p>}{limit<visible.length&&<button type="button" onClick={()=>setLimit(v=>v+30)}>Load more classes</button>}
 {current&&<section style={{marginTop:20}}><h3>{current.name} — Subjects ({current.subjects.size})</h3><div style={{maxHeight:650,overflowY:'auto',padding:3}} onScroll={e=>more(e,setSubjectLimit,current.subjects.size)}><div style={grid}>{[...current.subjects.values()].sort((a,b)=>a.name.localeCompare(b.name)).slice(0,subjectLimit).map((s,i)=><article key={s.key} style={card}><strong style={{display:'block',fontSize:16,marginBottom:8}}>{i+1}. {s.name}</strong>{s.subs.size?[...s.subs.values()].sort((a,b)=>a.name.localeCompare(b.name)).map(sub=><div key={sub.key} style={{background:'#f1f6f2',padding:10,borderRadius:8,marginTop:8}}><strong>{sub.name}</strong>{lines(sub.teachers,true)}</div>):lines(s.teachers)}</article>)}</div></div>{subjectLimit<current.subjects.size&&<button type="button" onClick={()=>setSubjectLimit(v=>v+30)}>Load more subjects</button>}</section>}
 </section>;
}
