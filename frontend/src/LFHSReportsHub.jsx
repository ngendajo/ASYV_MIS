import ProjectReportsOverview from './ProjectReportsOverview';
// ASYV_PROJECT_REPORTS_DASHBOARD_V1
// ASYV_TEACHING_HUB_V1
import TeachingWorkspace from './TeachingWorkspace';
import {watchPageScroll} from './watchPageScroll';
import BatchTable from './BatchTable';
import React, {useCallback,useEffect,useMemo,useState} from 'react';
import './LFHSReportsHub.css';
import LibraryCirculation from './LibraryCirculation';

/* Additive screen. Parent supplies the access token from its existing authentication flow. */
const CRC_SECTIONS = [
  ['CRC_SUCCESS','Success'], ['CRC_CHALLENGE','Challenges & Actions Taken'],
  ['CRC_RECOMMENDATION','Recommendations'], ['ALUMNI','Alumni Activities Done'],
  ['PARTNERSHIP','Partnership Updates']
];
const TODAY = () => {const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');};

// Treat calendar dates as local dates to avoid UTC timezone shifts.
function weekBounds(day){
 if(!/^\d{4}-\d{2}-\d{2}$/.test(day||''))return null;
 const date=new Date(day+'T12:00:00');
 if(Number.isNaN(date.getTime()))return null;
 const monday=new Date(date),friday=new Date(date);
 const offset=(date.getDay()+6)%7;
 monday.setDate(date.getDate()-offset);
 friday.setDate(date.getDate()+4-offset);
 const iso=d=>[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
 return {week_start:iso(monday),week_end:iso(friday)};
}
function WeekPreview({date}){
 const bounds=weekBounds(date);
 return bounds?<p className="lfhs-reports-week-preview" aria-live="polite"><strong>Monday:</strong> {bounds.week_start} &nbsp; · &nbsp; <strong>Friday:</strong> {bounds.week_end}</p>:null;
}

const nameOf = (o, fields=[]) => fields.map(f=>o[f]).find(Boolean) || '—';
function makeApi(token,base){
  const path=base.replace(/\/$/,'');
  return async function api(endpoint,method='GET',body){
    if (!token) throw new Error('Please sign in to access LFHS Reports.');
    const res=await fetch(path+'/'+endpoint.replace(/^\//,''),{
      method, credentials:'include', headers:{'Content-Type':'application/json','Accept':'application/json',Authorization:'Token '+token},
      ...(body===undefined?{}:{body:JSON.stringify(body)})
    });
    if(res.status===204) return null;
    let json;
    const text = await res.text();
    try { json = text ? JSON.parse(text) : {}; }
    catch { json = {detail: `HTTP ${res.status}: The API returned HTML or non-JSON content. Check the Django URL configuration.`}; }
    if (!res.ok) {
      const message = typeof json?.detail === 'string' ? json.detail : JSON.stringify(json);
      throw new Error(message || `Request failed (${res.status})`);
    }
    return json;
  };
}
function listData(data){return Array.isArray(data)?data:(data?.results||[]);}
function Field({label,value,onChange,type='text',options,required=false}){
  return <label className="lfhs-reports-field"><span>{label}</span>{options?
    <select value={value??''} required={required} onChange={e=>onChange(e.target.value)}><option value="">Choose…</option>{options.map(x=><option key={x.value} value={x.value}>{x.label}</option>)}</select>:
    type==='textarea'?<textarea value={value??''} onChange={e=>onChange(e.target.value)} rows={3}/>:
    <input type={type} value={value??''} required={required} onChange={e=>onChange(e.target.value)}/>}</label>;
}
function LookupSelect({api,kind,value,onChange,label,required=false,bookId,academicYearId}){
 const [query,setQuery]=useState(''),[items,setItems]=useState([]),[busy,setBusy]=useState(false),[err,setErr]=useState('');
 useEffect(()=>{if(!api)return;let live=true;setBusy(true);const qp=new URLSearchParams({q:query});if(value)qp.set('selected',String(value));if(bookId)qp.set('book',String(bookId));if(kind==='classes'&&academicYearId)qp.set('academic_year',String(academicYearId));
 const timer=setTimeout(()=>api('lookups/'+kind+'/?'+qp).then(r=>{if(live){setItems(r.results||[]);setErr('');if(kind==='years'&&!value&&!query){const current=(r.results||[]).find(y=>y.is_current);if(current)onChange(String(current.id))}}}).catch(e=>{if(live)setErr(e.message)}).finally(()=>{if(live)setBusy(false)}),250);
 return()=>{live=false;clearTimeout(timer)};},[api,kind,query,value,bookId,academicYearId]);
 return <label className="lfhs-reports-field"><span>{label}</span><input type="search" value={query} placeholder={'Search '+label.toLowerCase()+'…'} onChange={e=>setQuery(e.target.value)} aria-label={'Search '+label}/>
 <select required={required} value={value??''} onChange={e=>{const found=items.find(x=>String(x.id)===e.target.value);onChange(e.target.value,found?.name||'')}}><option value="">Select {label.toLowerCase()}</option>{items.map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select>
 {busy&&<small>Searching…</small>}{err&&<small role="alert">{err}</small>}{items.length===30&&<small>Showing first 30; type to search more.</small>}</label>;
}
function Flash({error,success}){return <>{error&&<div className="lfhs-reports-error" role="alert">{error}</div>}{success&&<div className="lfhs-reports-success">{success}</div>}</>}
const formatOpts=(items,labelFields=['name'])=>items.map(x=>({value:String(x.id),label:nameOf(x,labelFields)}));

function CrudPage({api,title,endpoint,fields,columns,defaults={},readOnly=false,academicYearId="",yearScoped=false}){
 const [data,setData]=useState([]),[edit,setEdit]=useState(null),[draft,setDraft]=useState({}),[query,setQuery]=useState(''),[error,setError]=useState(''),[success,setSuccess]=useState(''),[page,setPage]=useState(1),[total,setTotal]=useState(0),[loading,setLoading]=useState(false);
 const sentinel=React.useRef(null), scrollRef=React.useRef(null);
 const libraryNextPageGuard=React.useRef(false), requestSequence=React.useRef(0);
 const [hasMore,setHasMore]=useState(false);
 const [searchInput,setSearchInput]=useState('');
 useEffect(()=>{const timer=setTimeout(()=>setQuery(searchInput),250);return()=>clearTimeout(timer)},[searchInput]);
 const load=useCallback(async(nextPage=1,append=false)=>{
  if(append && libraryNextPageGuard.current)return;
  libraryNextPageGuard.current=true;
  const seq=++requestSequence.current;
  setLoading(true);setError('');
  try{const qs=new URLSearchParams({page:String(nextPage),search:query});if(yearScoped && academicYearId)qs.set('academic_year',String(academicYearId));const x=await api(endpoint+'?'+qs);
   if(seq!==requestSequence.current)return;
   const result=listData(x);
   setData(prev=>append?[...prev,...result.filter(r=>!prev.some(p=>p.id===r.id))]:result);
   setTotal(x.count??result.length);setPage(nextPage);
   setHasMore(x.next!==undefined?Boolean(x.next):(result.length===30 && nextPage*30<(x.count??result.length)));
  }catch(e){if(seq===requestSequence.current){setHasMore(false);setError(e.message)}}
  finally{if(seq===requestSequence.current){setLoading(false);libraryNextPageGuard.current=false}}
 },[api,endpoint,query,academicYearId,yearScoped]);
 useEffect(()=>{requestSequence.current++;libraryNextPageGuard.current=false;setPage(1);setData([]);setTotal(0);setHasMore(false);load(1,false)},[load]);
 useEffect(()=>watchPageScroll(scrollRef.current,!loading&&hasMore,()=>{if(!libraryNextPageGuard.current)load(page+1,true)}),[loading,hasMore,page,load]);
 const begin=obj=>{setEdit(obj?obj.id:'new');setDraft(obj?{...obj,...(fields.some(f=>f.key==='week_date')?{week_date:obj.week_start||''}:{})}:{...defaults,...(yearScoped?{academic_year:academicYearId}:{})});setError('');};
 const save=async e=>{e.preventDefault();setError('');try{const payload={};fields.forEach(f=>{if(f.key==='week_date')return;let val=draft[f.key];if(f.type==='number'&&val!==''&&val!=null)val=Number(val);payload[f.key]=(val===''||val===undefined)&&!f.required?null:val});if(fields.some(f=>f.key==='week_date')){const bounds=weekBounds(draft.week_date);if(!bounds)throw new Error('Select a date within the reporting week.');Object.assign(payload,bounds);}if(yearScoped){if(!academicYearId)throw new Error('Select an academic year in the main header.');payload.academic_year=Number(academicYearId);}await api(endpoint+(edit==='new'?'':edit+'/'),edit==='new'?'POST':'PATCH',payload);setEdit(null);setSuccess('Saved successfully.');load(1,false)}catch(e){setError(e.message)}};
 return <section className="lfhs-reports-panel"><div className="lfhs-reports-heading"><h2>{title}</h2>{!readOnly&&<button onClick={()=>begin(null)}>+ Add record</button>}</div>
 <Flash error={error} success={success}/><input className="lfhs-reports-search" type="search" placeholder="Search all records by name, title or other details…" value={searchInput} onChange={e=>setSearchInput(e.target.value)}/><p className="lfhs-reports-count">Showing {data.length} of {total} · Loads 30 records per request</p>
 <div className="lfhs-reports-table-scroll asyv-server-scroll" ref={scrollRef}><table><thead><tr><th>#</th>{columns.map(c=><th key={c.key}>{c.label}</th>)}{!readOnly&&<th>Actions</th>}</tr></thead><tbody>{data.map((row,i)=><tr key={row.id}><td>{i+1}</td>{columns.map(c=><td key={c.key}>{c.render?c.render(row):String(row[c.key]??'—')}</td>)}{!readOnly&&<td><button className="lfhs-reports-text-button" onClick={()=>begin(row)}>Edit</button></td>}</tr>)}{!data.length&&!loading&&<tr><td colSpan={columns.length+2}>No records found.</td></tr>}</tbody></table><div ref={sentinel} className="lfhs-reports-load-more">{loading?'Loading…':hasMore?<button type="button" onClick={()=>load(page+1,true)}>Load next 30</button>:'End of results'}</div></div>
 {edit!==null&&<div className="lfhs-reports-overlay" onClick={()=>setEdit(null)}><form className="lfhs-reports-modal" onClick={e=>e.stopPropagation()} onSubmit={save}><div className="lfhs-reports-heading"><h3>{edit==='new'?'Add':'Edit'} {title}</h3><button type="button" className="lfhs-reports-secondary" onClick={()=>setEdit(null)}>Close</button></div>
 {fields.map(f=>f.key==='week_date'?<React.Fragment key={f.key}><Field label="Select any date in the reporting week" type="date" required value={draft.week_date||''} onChange={v=>setDraft(x=>({...x,week_date:v}))}/><WeekPreview date={draft.week_date}/></React.Fragment>:f.lookup?<LookupSelect key={f.key} api={api} kind={f.lookup} academicYearId={academicYearId} label={f.label} required={f.required} value={draft[f.key]} onChange={v=>setDraft(x=>({...x,[f.key]:v}))}/>:<Field key={f.key} label={f.label} type={f.type} options={f.options} required={f.required} value={draft[f.key]} onChange={v=>setDraft(x=>({...x,[f.key]:v}))}/>)}<button type="submit">Save</button></form></div>}</section>;
}
function usePagedRows(api,endpoint,refresh=0,academicYearId=''){
 const [rows,setRows]=useState([]),[count,setCount]=useState(0),[page,setPage]=useState(1),[query,setQuery]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const load=useCallback(async(n=1,append=false)=>{setBusy(true);try{const x=await api(endpoint+'?'+new URLSearchParams({page:String(n),search:query,...(academicYearId?{academic_year:String(academicYearId)}:{})}));setRows(prev=>append?[...prev,...listData(x).filter(v=>!prev.some(p=>p.id===v.id))]:listData(x));setCount(x.count??listData(x).length);setPage(n);setError('')}catch(e){setError(e.message)}finally{setBusy(false)}},[api,endpoint,query,academicYearId]);
 useEffect(()=>{load(1,false)},[load,refresh]);
 const more=()=>{if(!busy&&rows.length<count)load(page+1,true)};
 return {rows,count,query,setQuery,busy,error,load,more};
}
function PaginatedSearch({value,onChange,count,shown,busy,more}){
 const ref=React.useRef(null);
 useEffect(()=>{},[]);
 return <><input type="search" className="lfhs-reports-search" placeholder="Search all records…" value={value} onChange={e=>onChange(e.target.value)}/><p className="lfhs-reports-count">Showing {shown} of {count} · 30 per request</p><div ref={ref} className="lfhs-reports-load-more">{busy?'Loading…':shown<count?<button type="button" onClick={more}>Load next 30</button>:''}</div></>;
}
function ScrollMore({busy,shown,total,onMore}){
 const target=React.useRef(null),callback=React.useRef(onMore);callback.current=onMore;
 useEffect(()=>watchPageScroll(target.current?.closest('.lfhs-reports-table-scroll'),!busy&&shown<total,()=>callback.current()),[shown,total,busy]);
 return <div ref={target} className="lfhs-reports-load-more" aria-live="polite">{busy?'Loading…':shown<total?<button type="button" onClick={onMore}>Load next 30</button>:''}</div>
}
export function CRC({api, initialDate, onSaved}){
 const [date,setDate]=useState(initialDate||TODAY()),[report,setReport]=useState(null),[draft,setDraft]=useState({}),[error,setError]=useState(''),[success,setSuccess]=useState(''),[saving,setSaving]=useState(false),[loading,setLoading]=useState(false);
 const lock=React.useRef(false), requestId=React.useRef(0);
 const load=useCallback(async()=>{
   const id=++requestId.current;setLoading(true);setError('');
   try{const result=await api('crc-weekly-reports/by-date/?reference_date='+encodeURIComponent(date));if(id===requestId.current)setReport(result);}
   catch(e){if(id===requestId.current)setError(e.message);}
   finally{if(id===requestId.current)setLoading(false);}
 },[api,date]);
 useEffect(()=>{load();return()=>{requestId.current++}},[load]);
 const write=async(task,message,after)=>{
   if(lock.current||loading)return false;lock.current=true;setSaving(true);setError('');setSuccess('');
   try{await task();after?.();setSuccess(message);await load();onSaved?.();return true;}
   catch(e){setError(e.message);return false;}
   finally{lock.current=false;setSaving(false);}
 };
 const add=async(section)=>{
   const description=(draft[section]||'').trim();if(!description||!date)return;
   const order=Math.max(0,...(report?.items||[]).filter(x=>x.section===section).map(x=>Number(x.order)||0))+1;
   await write(()=>api('crc-weekly-items/','POST',{reference_date:date,section,description,order}),'Item saved.',()=>setDraft(d=>({...d,[section]:''})));
 };
 const update=(item,value)=>write(()=>api('crc-weekly-items/'+item.id+'/','PATCH',{section:item.section,description:value.trim()}),'Changes saved.');
 const remove=(item)=>{if(window.confirm('Remove this item from the report?'))return write(()=>api('crc-weekly-items/'+item.id+'/','DELETE'),'Item removed.');};
 const disabled=saving||loading||!date;
 return <section className="lfhs-reports-panel" style={{'--green':'#498060'}}><div className="lfhs-reports-heading"><div><h2>CRC Weekly Report</h2><p>Original CRC template · Monday–Sunday · One report per week</p><p>Enter to save · Shift + Enter for a new line</p></div><button type="button" className="lfhs-reports-secondary" disabled={disabled} onClick={load}>Refresh</button></div>
 <Flash error={error} success={success}/><div className="lfhs-reports-form-row"><label className="lfhs-reports-field">Reference date<input type="date" value={date} disabled={saving||loading} onChange={e=>{if(!e.target.value)return;setReport(null);setDraft({});setSuccess('');setDate(e.target.value)}}/></label><div className="lfhs-reports-week"><strong>{report?.week_start||'—'}</strong> to <strong>{report?.week_end||'—'}</strong><small>Prepared by: {report?.created_by_name||'CRC staff'}</small></div></div>
 {CRC_SECTIONS.map(([key,label])=><div className="lfhs-reports-crc-section" key={key}><h3>{label}</h3>{(report?.items||[]).filter(x=>x.section===key).map((item,i)=><CRCRow key={item.id} item={item} index={i+1} onSave={v=>update(item,v)} onRemove={()=>remove(item)} disabled={disabled}/>)}
 <div className="lfhs-reports-add-line" style={{flexWrap:'wrap'}}><textarea aria-label={'New '+label} placeholder={'Add '+label.toLowerCase()+'…'} value={draft[key]||''} disabled={disabled} onChange={e=>setDraft(d=>({...d,[key]:e.target.value}))} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();if(!e.repeat&&!disabled)add(key)}}} rows={2}/><button type="button" style={{background:'#498060',color:'#fff',whiteSpace:'nowrap',minWidth:110}} disabled={disabled||!(draft[key]||'').trim()} onClick={()=>add(key)}>{saving?'Saving…':'+ Add item'}</button></div></div>)}
 </section>;
}
function CRCRow({item,index,onSave,onRemove,disabled}){
 const [value,setValue]=useState(item.description),[editing,setEditing]=useState(false);
 useEffect(()=>setValue(item.description),[item.description]);
 const save=async()=>{if(disabled||!value.trim())return;if(await onSave(value))setEditing(false);};
 return <div className="lfhs-reports-crc-row"><span className="lfhs-reports-num">{index}.</span>{editing?<textarea value={value} disabled={disabled} onChange={e=>setValue(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();if(!e.repeat)save()}}} rows={3}/>:<p>{item.description}</p>}
 {editing?<button type="button" disabled={disabled||!value.trim()} onClick={save}>Save</button>:<button type="button" disabled={disabled} className="lfhs-reports-secondary" onClick={()=>setEditing(true)}>Edit</button>}
 {editing&&<button type="button" disabled={disabled} className="lfhs-reports-secondary" onClick={()=>{setValue(item.description);setEditing(false)}}>Cancel</button>}
 <button type="button" disabled={disabled} className="lfhs-reports-danger" onClick={onRemove}>Remove</button></div>;
}
function TeacherReports({api,readOnly=false,academicYearId=''}){
 const [week,setWeek]=useState(''),[notes,setNotes]=useState(''),[error,setError]=useState(''),[selected,setSelected]=useState(null),[kind,setKind]=useState('homeroom'),[entry,setEntry]=useState('');
 const pager=usePagedRows(api,'teacher-reports/',0,academicYearId);const reports=pager.rows;const reload=()=>pager.load(1,false);
 // Existing academic-year dropdown should pass IDs when embedded; read-only fallback does not invent IDs.
 const create=async(e)=>{e.preventDefault();try{if(!academicYearId)throw new Error('Select an academic year in the main header.');const bounds=weekBounds(week);if(!bounds)throw new Error('Select a date within the reporting week.');const r=await api('teacher-reports/','POST',{academic_year:Number(academicYearId),...bounds,other_notes:notes});setSelected(r);reload()}catch(e){setError(e.message)}};
 const addItem=async()=>{try{await api('teacher-items/','POST',{report:selected.id,kind,title:'',description:entry,count:0,priority:3,is_resolved:false});setEntry('');setSelected(await api('teacher-reports/'+selected.id+'/'));reload()}catch(e){setError(e.message)}};
 const submit=async()=>{try{setSelected(await api('teacher-reports/'+selected.id+'/submit/','POST',{}));reload()}catch(e){setError(e.message)}};
 return <section className="lfhs-reports-panel"><h2>Teacher Weekly Reports</h2>{!academicYearId&&<p role="alert">Select an academic year in the main header to create or filter reports.</p>}<Flash error={error}/><p>Monday–Friday · Homeroom, assessments, notebook checks, incidents, projects and reflections.</p>
 {!readOnly&&<form className="lfhs-reports-form-row" onSubmit={create}><input type="hidden" name="academic_year" value={academicYearId}/><div><Field label="Select any date in the reporting week" type="date" value={week} onChange={setWeek} required/><WeekPreview date={week}/></div><button type="submit" disabled={!academicYearId}>Create report</button></form>}
 <input type="search" className="lfhs-reports-search" placeholder="Search teachers or weeks…" value={pager.query} onChange={e=>pager.setQuery(e.target.value)}/><p className="lfhs-reports-count">Showing {reports.length} of {pager.count}</p><div className="lfhs-reports-table-scroll asyv-server-scroll"><table><thead><tr><th>#</th><th>Teacher</th><th>Week</th><th>Status</th><th>Actions</th></tr></thead><tbody>{reports.map((r,i)=><tr key={r.id}><td>{i+1}</td><td>{r.teacher_name}</td><td>{r.week_start}</td><td>{r.status}</td><td><button className="lfhs-reports-text-button" onClick={()=>setSelected(r)}>Open</button></td></tr>)}</tbody></table><ScrollMore busy={pager.busy} shown={reports.length} total={pager.count} onMore={pager.more}/></div>
 {reports.length<pager.count&&<button onClick={pager.more} disabled={pager.busy}>Load next 30</button>}{selected&&<div className="lfhs-reports-detail"><h3>Week of {selected.week_start}</h3><p>{selected.other_notes}</p>{(selected.items||[]).map(item=><p key={item.id}><strong>{item.kind}: </strong>{item.description}</p>)}
 {!readOnly&&selected.status==='draft'&&<><Field label="Report item category" options={['homeroom','assessment','notebook','incident','reflection','project'].map(x=>({value:x,label:x}))} value={kind} onChange={setKind}/><Field label="Description" type="textarea" value={entry} onChange={setEntry}/><button onClick={addItem} disabled={!entry.trim()}>Add item</button> <button className="lfhs-reports-secondary" onClick={submit}>Submit report</button></>}</div>}
 </section>;
}

function ReportingHome({caps,onNavigate}){
 const tiles=[
  ['teacher','Teacher Reporting','Weekly reports, assessments, homeroom meetings and classroom reflections','✎',caps.teacher],
  ['hod-dashboard','Department Oversight','Teachers, their subjects, classes and report submissions','▤',caps.hod],
  ['hod','HoD Reporting','Department collaboration, achievements, challenges and reflections','◈',caps.hod],
  ['crc','CRC Reporting','The original CRC weekly template and five reporting sections','⌁',caps.crc],
  ['library','Library Management','Book catalog, lending, returns and circulation','▣',caps.library],
  ['homerooms','Homeroom Management','Lead and assistant homeroom teacher appointments','♙',caps.hod||caps.staffing_write],
  ['school','School Administration','Weekly school reporting and administration activities','▥',caps.school],
  ['departments','LFHS Sub-departments','Department leaders, members and appointments','♧',caps.hod||caps.staffing_write],
 ];
 return <>
  <section className="lfhs-reports-panel lfhs-featured"><div className="lfhs-reports-heading"><div><h2>Explore your workspace</h2><p>Choose a service to continue your work.</p></div></div><div className="lfhs-module-grid">{tiles.filter(t=>t[4]).map(([key,title,desc,icon])=><button className="lfhs-module-card" key={key} onClick={()=>onNavigate(key)}><span className="lfhs-module-icon" aria-hidden="true">{icon}</span><strong>{title}</strong><small>{desc}</small><span className="lfhs-open">Open workspace ›</span></button>)}</div></section>
 </>;
}
function HoDWorkload({api,academicYearId=''}){
 const [data,setData]=useState(null),[departments,setDepartments]=useState([]),[dept,setDept]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false),[search,setSearch]=useState('');
 useEffect(()=>{api('departments/').then(x=>setDepartments(listData(x))).catch(e=>setError(e.message));},[api]);
 const load=useCallback(()=>{setBusy(true);setError('');const qp=new URLSearchParams();if(dept)qp.set('department',dept);if(academicYearId)qp.set('academic_year',String(academicYearId));api('hod-workload/?'+qp.toString()).then(setData).catch(e=>setError(e.message)).finally(()=>setBusy(false));},[api,dept,academicYearId]);
 useEffect(()=>{load();},[load]);
 return <section className="lfhs-reports-panel"><div className="lfhs-reports-heading"><div><h2>Head of Department · Teaching Oversight</h2><p>View what your department teachers teach, in which classes, and their weekly reporting status.</p></div><button className="lfhs-reports-secondary" onClick={load}>Refresh</button></div><Flash error={error}/>
 <div className="lfhs-reports-form-row"><Field label="Sub-department" value={dept} onChange={setDept} options={departments.map(d=>({value:String(d.id),label:d.name}))}/><Field label="Find teacher, class or subject" value={search} onChange={setSearch}/></div>
 {busy&&<p>Loading departmental work…</p>}{data?.departments?.map(d=>{
 const teachers=d.teachers.filter(t=>[t.teacher_name,...t.assignments.flatMap(a=>[a.class_name,a.subject_name,a.sub_subject_name||''])].join(' ').toLowerCase().includes(search.toLowerCase()));
 return <div className="lfhs-dept" key={d.department_id}><div className="lfhs-dept-head"><div><h3>{d.department_name}</h3><small>{d.leaders.map(l=>l.name+' · '+l.role.toUpperCase()).join(' / ')||'No active HoD appointed'}</small></div><div className="lfhs-dept-stats"><span>{d.teacher_count} teachers</span><span>{d.assignment_count} assignments</span><span>{d.report_count} weekly reports</span></div></div>
 {teachers.map(t=><div className="lfhs-teacher" key={t.teacher_id}><div className="lfhs-teacher-bar"><strong>{t.teacher_name}</strong><div><span className="lfhs-status">{t.submitted_reports} submitted</span><span className="lfhs-status muted">{t.draft_reports} drafts</span></div></div><div className="lfhs-reports-table-scroll"><BatchTable><thead><tr><th>#</th><th>Class</th><th>Subject</th><th>Sub-subject</th><th>Teaching role</th></tr></thead><tbody>{t.assignments.length?t.assignments.map((a,i)=><tr key={a.assignment_id}><td>{i+1}</td><td>{a.class_name}</td><td>{a.subject_name}</td><td>{a.sub_subject_name||'—'}</td><td>{a.role}</td></tr>):<tr><td colSpan="5">No teaching assignments found for the selected period.</td></tr>}</tbody></BatchTable></div></div>)}{!teachers.length&&<p>No matching teachers.</p>}</div>})}
 <p className="lfhs-disclaimer">Department scope follows appointed members. Reporting counts include weekly reports in the selected academic year; they do not imply that all subjects a cross-department teacher teaches belong exclusively to this department.</p></section>
}

function Dashboard({api}){
 const [counts,setCounts]=useState(null),[error,setError]=useState('');
 useEffect(()=>{api('overview/').then(setCounts).catch(e=>setError(e.message))},[api]);
 return <section className="lfhs-reports-panel"><h2>Reporting overview</h2><Flash error={error}/><div className="lfhs-reports-cards">{counts&&Object.entries(counts).filter(([,v])=>v!==null).map(([key,value])=><div className="lfhs-reports-stat" key={key}><strong>{value}</strong><span>{key.replaceAll('_',' ')}</span></div>)}</div></section>;
}
const reportingFields={
  hod:[{key:'department',label:'Sub-department',lookup:'departments',type:'number',required:true},{key:'week_date',label:'Select any date in the reporting week',type:'date',required:true},{key:'collaboration_teamwork',label:'Collaboration / teamwork',type:'textarea'},{key:'hod_notes_reflections',label:'HoD notes / reflections',type:'textarea'}],
  school:[{key:'week_date',label:'Select any date in the reporting week',type:'date',required:true},{key:'term',label:'Term',type:'number'},{key:'planned_activities',label:'Planned activities',type:'textarea'},{key:'additional_events',label:'Additional events',type:'textarea'},{key:'successes',label:'Successes',type:'textarea'},{key:'challenges',label:'Challenges',type:'textarea'},{key:'reflections',label:'Reflections',type:'textarea'}]
};
export default function LFHSReportsHub({accessToken='',apiBase='/api/lfhs-reports/',initialTab,academicYearId=''}){
 const api=useMemo(()=>makeApi(accessToken,apiBase),[accessToken,apiBase]);
 const [caps,setCaps]=useState(null),[tab,setTab]=useState(initialTab||'home'),[error,setError]=useState('');
 useEffect(()=>{api('capabilities/').then(setCaps).catch(e=>setError(e.message))},[api]);
 const tabs=[['home','Home',true],['hod-dashboard','Department oversight',caps?.hod],['overview','Overview',caps?.school||caps?.hod],['library','Library',caps?.library],['crc','CRC reports',caps?.crc],['teacher','Teacher reports',caps?.teacher],['hod','HoD reports',caps?.hod],['school','School reports',caps?.school],['project-reports','Project reports',caps?.school],['departments','Sub-departments',caps?.hod||caps?.staffing_write],['homerooms','Homeroom',caps?.hod||caps?.staffing_write]];
 useEffect(()=>{if(caps&&!tabs.find(([key,,allowed])=>key===tab&&allowed)){setTab((tabs.find(x=>x[2])||[])[0]||'overview')}},[caps,tab]);
 if(error)return <div className="lfhs-reports-shell"><Flash error={error}/></div>;
 if(!caps)return <div className="lfhs-reports-shell">Loading school operations…</div>;
 const managed=!!caps.staffing_write;
 return <div className="lfhs-reports-shell"><header className="lfhs-reports-banner"><div><div className="lfhs-reports-eyebrow">ASYV · LFHS</div><h1>LFHS Reporting Center</h1><p>Library · Teaching · Homeroom · Departments · CRC · School reporting</p></div></header>
 <nav className="lfhs-reports-tabs">{tabs.filter(x=>x[2]).map(([key,label])=><button key={key} className={tab===key?'active':''} onClick={()=>setTab(key)}>{label}</button>)}</nav>
 {tab==='home'&&<ReportingHome caps={caps} onNavigate={setTab}/>} {tab==='hod-dashboard'&&<HoDWorkload api={api} academicYearId={academicYearId}/>} {tab==='overview'&&<Dashboard api={api}/>} {tab==='crc'&&<CRC api={api}/>} {tab==='teacher'&&<TeachingWorkspace api={api} academicYearId={academicYearId}/>} 
 {tab==='library'&&<LibraryArea api={api}/>}
 {tab==='departments'&&<DepartmentArea api={api} managed={managed}/>}
 {tab==='homerooms'&&<HomeroomArea api={api} managed={managed} academicYearId={academicYearId}/>}
 {tab==='hod'&&<TeachingWorkspace api={api} academicYearId={academicYearId} mode="hod"/>}
 {tab==='project-reports'&&<ProjectReportsOverview api={api} academicYearId={academicYearId}/>} {tab==='school'&&<CrudPage api={api} title="School Weekly Reports" endpoint="school-reports/" academicYearId={academicYearId} yearScoped defaults={{academic_year:academicYearId}} fields={reportingFields.school} columns={[{key:'week_start',label:'Week'},{key:'term',label:'Term'},{key:'successes',label:'Successes'},{key:'challenges',label:'Challenges'}]}/>}
 </div>;
}
export function LibraryArea({api}){
 const [sub,setSub]=useState('loans');
 const sections={
  books:['Book catalog','Add, edit and review the library book titles.'],
  copies:['Physical copies','Manage library numbers and copy conditions.'],
  loans:['Borrowing and returns','Issue books and manage active loans.'],
  authors:['Authors','Maintain the author list used by the catalog.'],
  categories:['Categories','Organize books into clear categories.']
 };
 return <section className="lib-management"><div className="lib-management-heading"><div><span>Library management</span><h2>{sections[sub][0]}</h2><p>{sections[sub][1]}</p></div></div><div className="lfhs-reports-subtabs" aria-label="Library management sections">{['books','copies','loans','authors','categories'].map(x=><button key={x} className={sub===x?'active':''} aria-current={sub===x?'page':undefined} onClick={()=>setSub(x)}>{x}</button>)}</div>
 {sub==='authors'&&<CrudPage api={api} title="Authors" endpoint="authors/" fields={[{key:'author_name',label:'Author name',required:true}]} columns={[{key:'author_name',label:'Name'}]}/>}
 {sub==='categories'&&<CrudPage api={api} title="Categories" endpoint="categories/" fields={[{key:'category_name',label:'Category name',required:true}]} columns={[{key:'category_name',label:'Name'}]}/>}
 {sub==='books'&&<CrudPage api={api} title="Books" endpoint="books/" fields={[{key:'book_name',label:'Title',required:true},{key:'isbnumber',label:'ISBN'},{key:'number_of_books',label:'Catalog quantity',type:'number',required:true},{key:'author',label:'Author',lookup:'authors',type:'number',required:true},{key:'category',label:'Category',lookup:'categories',type:'number',required:true},{key:'price',label:'Price (RWF)',type:'number'}]} columns={[{key:'book_name',label:'Title'},{key:'author_name',label:'Author'},{key:'category_name',label:'Category'},{key:'isbnumber',label:'ISBN'},{key:'available',label:'Available copies'}]}/>}
 {sub==='copies'&&<CrudPage api={api} title="Physical book copies" endpoint="copies/" fields={[{key:'book',label:'Book title',lookup:'books',type:'number',required:true},{key:'library_number',label:'Library number',required:true},{key:'condition',label:'Condition'}]} columns={[{key:'library_number',label:'Library no.'},{key:'book_name',label:'Book title'},{key:'condition',label:'Condition'}]}/>}
 {sub==='loans'&&<LibraryLoans api={api}/>}
 </section>;
}
function LibraryLoans({api}){ return <LibraryCirculation api={api}/>; }

function BulkDepartmentMembers({api,onDone}) {
 const [dept,setDept]=useState(''),[teachers,setTeachers]=useState([]),[start,setStart]=useState(TODAY()),[end,setEnd]=useState(''),[error,setError]=useState(''),[done,setDone]=useState(''),[busy,setBusy]=useState(false),[lookupKey,setLookupKey]=useState(0);
 const addTeacher=(value,name)=>setTeachers(prev=>value&&!prev.some(x=>x.id===String(value))?[...prev,{id:String(value),name:name||'Teacher'}]:prev);
 const submit=async e=>{e.preventDefault();setError('');setDone('');setBusy(true);try{
  const r=await api('department-members/bulk/','POST',{department:Number(dept),teacher_ids:teachers.map(x=>Number(x.id)),start_date:start,end_date:end||null});
  setDone(`${r.created} teacher(s) successfully assigned.`);setTeachers([]);setLookupKey(k=>k+1);onDone?.();
 }catch(e){setError(e.message)}finally{setBusy(false)}};
 return <form className="lfhs-reports-panel" onSubmit={submit}>
  <div className="lfhs-reports-heading"><div><h2>Assign multiple teachers</h2><p>Choose LFHS teaching staff only. Existing appointments are preserved.</p></div></div>
  <Flash error={error} success={done}/>
  <LookupSelect api={api} kind="departments" label="Sub-department" required value={dept} onChange={setDept}/>
  <LookupSelect key={lookupKey} api={api} kind="teachers" label="Find a teacher to add" value="" onChange={addTeacher}/>
  <div className="lfhs-reports-selected-members">{teachers.length?teachers.map(t=><div key={t.id}><span>{t.name}</span> <button type="button" className="lfhs-reports-secondary" onClick={()=>setTeachers(v=>v.filter(x=>x.id!==t.id))}>Remove</button></div>):<p>No teachers selected yet.</p>}</div>
  <div className="lfhs-reports-form-row"><Field label="Start date" type="date" required value={start} onChange={setStart}/><Field label="End date (optional)" type="date" value={end} onChange={setEnd}/></div>
  <button type="submit" disabled={busy||!dept||!teachers.length}>{busy?'Saving…':`Assign ${teachers.length} teacher(s)`}</button>
 </form>;
}
function DepartmentArea({api,managed}){
 const [sub,setSub]=useState('departments');const [membersVersion,setMembersVersion]=useState(0);return <><div className="lfhs-reports-subtabs">{[['departments','Departments'],['department-members','Teacher membership'],['department-leaders','HoD / Deputy HoD']].map(([key,label])=><button className={sub===key?'active':''} key={key} onClick={()=>setSub(key)}>{label}</button>)}</div>
 {sub==='departments'&&<CrudPage api={api} title="LFHS sub-departments" endpoint="departments/" readOnly={!managed} fields={[{key:'name',label:'Name',required:true},{key:'description',label:'Description',type:'textarea'}]} columns={[{key:'name',label:'Name'},{key:'description',label:'Description'}]}/>}
 {sub==='department-members'&&managed&&<BulkDepartmentMembers api={api} onDone={()=>setMembersVersion(v=>v+1)}/>}
 {sub==='department-members'&&<CrudPage key={membersVersion} api={api} title="Department members" endpoint="department-members/" readOnly={!managed} fields={[{key:'department',label:'Sub-department',lookup:'departments',type:'number',required:true},{key:'teacher',label:'Teacher',lookup:'teachers',type:'number',required:true},{key:'start_date',label:'Start date',type:'date',required:true},{key:'end_date',label:'End date',type:'date'}]} columns={[{key:'teacher_name',label:'Teacher'},{key:'department_name',label:'Sub-department'},{key:'start_date',label:'From'},{key:'end_date',label:'To'}]}/>}
 {sub==='department-leaders'&&<CrudPage api={api} title="Department leaders" endpoint="department-leaders/" readOnly={!managed} fields={[{key:'department',label:'Sub-department',lookup:'departments',type:'number',required:true},{key:'teacher',label:'Teacher',lookup:'teachers',type:'number',required:true},{key:'role',label:'Role',options:[{value:'hod',label:'Head of Department'},{value:'deputy',label:'Deputy HoD'}],required:true},{key:'start_date',label:'Start date',type:'date',required:true},{key:'end_date',label:'End date',type:'date'}]} columns={[{key:'teacher_name',label:'Teacher'},{key:'role',label:'Role'},{key:'department_name',label:'Sub-department'},{key:'start_date',label:'From'},{key:'end_date',label:'To'}]}/>}
 </>;
}
function HomeroomArea({api,managed,academicYearId}){
 return <CrudPage api={api} title="Homeroom lead and assistant teachers" endpoint="homerooms/" academicYearId={academicYearId} yearScoped readOnly={!managed} fields={[{key:'academic_class',label:'Academic class',lookup:'classes',type:'number',required:true},{key:'teacher',label:'Teacher',lookup:'teachers',type:'number',required:true},{key:'role',label:'Role',options:[{value:'lead',label:'Lead homeroom teacher'},{value:'assistant',label:'Assistant homeroom teacher'}],required:true},{key:'start_date',label:'Start date',type:'date',required:true},{key:'end_date',label:'End date',type:'date'}]} columns={[{key:'academic_year_name',label:'Academic year'},{key:'class_name',label:'Academic class'},{key:'teacher_name',label:'Teacher'},{key:'role',label:'Role'},{key:'start_date',label:'From'},{key:'end_date',label:'To'}]}/>;
}
