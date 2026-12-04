import BatchTable from './BatchTable';
import React, {useEffect,useMemo,useState} from 'react';
import {api} from './api';
import './ClassWorkspace.css';

const results = d => Array.isArray(d) ? d : (d?.results || []);
const key = v => String(v ?? '');

function Modal({title,onClose,children}) {
  return (
    <div className="cw-overlay" onMouseDown={e=>e.target===e.currentTarget&&onClose()}>
      <div className="cw-modal" role="dialog" aria-modal="true" aria-label={title}>
        <div className="cw-modal-head">
          <h2>{title}</h2>
          <button type="button" onClick={onClose} aria-label="Close">×</button>
        </div>
        {children}
      </div>
    </div>
  );
}

function getLabel(k,r,refs){
  if(k==='classes'){
    const lc=refs['level-combinations']?.find(x=>x.id===r.level_combination);
    const level=refs.levels?.find(x=>x.id===lc?.level)?.name||'';
    const comb=refs.combinations?.find(x=>x.id===lc?.combination)?.name||'';
    return `${level} ${comb}${r.section?' '+r.section:''}`.trim()||'Unnamed class';
  }
  return r.name||r.title||'Unnamed record';
}

const teacherRole = role => role === 'lead' ? 'Lead' : 'Co-teacher';
const teacherSorter = (a,b) => (a.role === 'lead' ? -1 : 1) - (b.role === 'lead' ? -1 : 1);

export default function ClassWorkspace({token, year, setYear, years=[], refs={}, refreshRefs}){
  const [classes,setClasses]=useState([]),[count,setCount]=useState(0),[page,setPage]=useState(1);
  const [search,setSearch]=useState(''),[selected,setSelected]=useState(null),[view,setView]=useState('students');
  const [listHidden,setListHidden]=useState(false);
  const [modal,setModal]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
  const [subRoster,setSubRoster]=useState([]);
  const [targetSubject,setTargetSubject]=useState(null);
  const [targetSub,setTargetSub]=useState(null);
  const [subCatalog,setSubCatalog]=useState([]);
  const [staffChoices,setStaffChoices]=useState([]);
  const [staffSearch,setStaffSearch]=useState('');
  const [subPick,setSubPick]=useState('');
  const [teacherForm,setTeacherForm]=useState({teacher:'',role:'lead',start_date:new Date().toISOString().slice(0,10),reason:''});
  const [subjects,setSubjects]=useState([]),[enrollments,setEnrollments]=useState([]),[studentCount,setStudentCount]=useState(0),[subjectCount,setSubjectCount]=useState(0),[detailPage,setDetailPage]=useState(1);
  const [classData,setClassData]=useState({section:'',grade:'',is_active:true});
  const [generate,setGenerate]=useState({level_combination:'',grade:'',sections:''});
  const [place,setPlace]=useState({student:'',enrolled_on:new Date().toISOString().slice(0,10)});
  const [studentOptions,setStudentOptions]=useState([]),[studentSearch,setStudentSearch]=useState('');
  const [subjectData,setSubjectData]=useState({subject:'',curriculum:'',planned_periods:0});
  const [curricula,setCurricula]=useState([]);
  const currentYear=years.find(y=>key(y.id)===key(year));

  async function fetchClasses(p=1){
    if(!year) return;
    try{
      setBusy(true); setError('');
      const d=await api(`academics/records/classes/?academic_year=${year}&page=${p}&page_size=30`,{token});
      setClasses(prev=>p===1?results(d):[...prev,...results(d).filter(x=>!prev.some(z=>z.id===x.id))]);
      setPage(p); setCount(d.count??results(d).length);
    }catch(e){setError(e.message)}finally{setBusy(false)}
  }

  useEffect(()=>{
    setSelected(null); setClasses([]); setSearch(''); setListHidden(false);
    if(year) fetchClasses(1);
  },[token,year]);

  async function detail(c,p=1,kind='all'){
    if(!c) return;
    setBusy(true);
    try{
      const tasks=[];
      if(kind==='all'||kind==='students'){
        tasks.push(
          api(`registry/account-security/class-roster/?class_id=${c.id}&page=${p}`,{token}).then(d=>{
            setEnrollments(old=>p===1?results(d):[...old,...results(d)]);
            setStudentCount(d.count??results(d).length);
          })
        );
      }
      if(kind==='all'||kind==='subjects'){
        tasks.push(
          api(`academics/records/class-subjects/?academic_class=${c.id}&page=${p}&page_size=30`,{token}).then(d=>{
            setSubjects(old=>p===1?results(d):[...old,...results(d)]);
            setSubjectCount(d.count??results(d).length);
          })
        );
      }
      if((kind==='all'||kind==='subjects') && p===1){
        tasks.push(api(`academics/sub-subjects/class-roster/?academic_class=${c.id}`,{token}).then(d=>setSubRoster(results(d))));
      }
      await Promise.all(tasks);
      setDetailPage(p);
    }catch(e){setError(e.message)}finally{setBusy(false)}
  }

  function selectClass(c){
    setSelected(c);
    setView('students');
    setEnrollments([]);
    setSubjects([]);
    setSubRoster([]);
    setListHidden(true);
    detail(c,1);
  }

  const matches=useMemo(
    ()=>classes.filter(c=>(getLabel('classes',c,refs)+' '+(refs.grades?.find(g=>g.id===c.grade)?.name||'')).toLowerCase().includes(search.toLowerCase())),
    [classes,search,refs]
  );
  const subjectName=id=>refs.subjects?.find(s=>key(s.id)===key(id))?.name||'Subject name unavailable';
  const className=c=>getLabel('classes',c,refs);
  const getRoster = classSubjectId => subRoster.find(r=>key(r.class_subject)===key(classSubjectId));

  async function submit(fn){
    setBusy(true); setError(''); setMessage('');
    try{
      await fn();
      setModal(null);
      setMessage('Saved successfully');
      await fetchClasses(1);
      await refreshRefs?.();
      if(selected) await detail(selected,1);
    }catch(e){setError(e.message)}finally{setBusy(false)}
  }

  useEffect(()=>{
    if(modal==='subject') api('academics/records/curricula/?page_size=30',{token}).then(d=>setCurricula(results(d))).catch(e=>setError(e.message));
  },[modal,token]);

  useEffect(()=>{
    if(modal!=='place') return;
    let active=true;
    const t=setTimeout(()=>api(`registry/account-security/students/choices/?q=${encodeURIComponent(studentSearch)}`,{token}).then(d=>{ if(active) setStudentOptions(results(d)); }).catch(()=>{}),180);
    return ()=>{active=false;clearTimeout(t)};
  },[modal,studentSearch,place.student,token]);

  useEffect(()=>{
    if(modal!=='class-teacher') return;
    let alive=true;
    const timer=setTimeout(()=>api(`academics/choices/teachers/?q=${encodeURIComponent(staffSearch)}`,{token}).then(r=>{ if(alive) setStaffChoices(results(r)); }).catch(e=>{ if(alive) setError(e.message); }),250);
    return ()=>{alive=false;clearTimeout(timer)};
  },[modal,staffSearch,token]);

  async function openClassAssignment(subject,sub=null,role='lead'){
    setError('');
    setTargetSubject(subject);
    setTargetSub(sub);
    setTeacherForm({teacher:'',role,start_date:new Date().toISOString().slice(0,10),reason:''});
    setStaffSearch('');
    setStaffChoices([]);
    setModal('class-teacher');
  }

  async function openSubAttach(subject){
    setError('');
    setTargetSubject(subject);
    setSubPick('');
    try{
      const r=await api(`academics/sub-subjects/?parent_subject=${subject.subject}&page=1`,{token});
      setSubCatalog(results(r));
      setModal('attach-sub');
    }catch(e){setError(e.message)}
  }

  async function saveClassTeacher(){
    const body={teacher:teacherForm.teacher,role:teacherForm.role,start_date:teacherForm.start_date,reason:teacherForm.reason};
    if(targetSub){
      body.class_sub_subject=targetSub.id;
      await api('academics/sub-subjects/assign/',{token,method:'POST',body});
    }else{
      body.class_subject=targetSubject.id;
      await api('academics/assign-teacher/',{token,method:'POST',body});
    }
  }

  const yearStatus=year?`Academic year: ${currentYear?.name||'Select academic year'}`:'Select an academic year';

  return <div className="cw-root">
    <div className="cw-toolbar">
      <div className="cw-heading"><h3>Class directory</h3><p>Browse classes, subjects and students for the selected year.</p></div>
      <div className="cw-year">
        <label htmlFor="cw-year">Academic year</label>
        <select id="cw-year" value={year} onChange={e=>setYear(e.target.value)}>
          {years.length?years.map(y=><option key={y.id} value={y.id}>{y.name}{y.start_date&&y.end_date&&y.start_date<=`${new Date().getFullYear()}-${String(new Date().getMonth()+1).padStart(2,'0')}-${String(new Date().getDate()).padStart(2,'0')}`&&`${new Date().getFullYear()}-${String(new Date().getMonth()+1).padStart(2,'0')}-${String(new Date().getDate()).padStart(2,'0')}`<=y.end_date?' (current by date)':''}</option>):<option value="">No years available</option>}
        </select>
      </div>
      <button className="cw-primary" disabled={!year} onClick={()=>{setGenerate({level_combination:'',grade:'',sections:''});setModal('generate')}}>+ Create classes</button>
    </div>

    {error&&<div className="cw-alert" role="alert">{error}</div>}
    {message&&<div className="cw-success">{message}</div>}

    <div className="cw-stats">
      <div><b>{count}</b><span>Classes in year</span></div>
      <div><b>{classes.filter(x=>x.is_active).length}</b><span>Active among loaded</span></div>
      <div><b>{yearStatus}</b><span>Year filter is applied to classes and details</span></div>
    </div>

    <div className={`cw-main ${listHidden ? 'cw-main--list-hidden' : ''}`}>
      <section className="cw-list">
        <div className="cw-list-top">
          <input aria-label="Search classes" placeholder="Search class, level or combination…" value={search} onChange={e=>setSearch(e.target.value)}/>
          <button type="button" onClick={()=>fetchClasses(1)}>Refresh</button>
        </div>
        <div className="cw-list-scroll">
          {matches.map(c=><button key={c.id} className={'cw-class '+(selected?.id===c.id?'cw-picked':'')} onClick={()=>selectClass(c)}><span><strong>{className(c)}</strong><small>{refs.grades?.find(g=>g.id===c.grade)?.name||'No grade assigned'}</small></span><span className={'cw-status '+(!c.is_active?'cw-off':'')}>{c.is_active?'Active':'Inactive'}</span></button>)}
          {!matches.length&&<p className="cw-empty">No matching classes for this academic year.</p>}
        </div>
        {classes.length<count&&<button className="cw-more" disabled={busy} onClick={()=>fetchClasses(page+1)}>Load more classes ({classes.length}/{count})</button>}
      </section>

      <section className="cw-detail">
        {!selected ? <div className="cw-empty cw-placeholder"><h3>Select a class</h3><p>Open a class to see enrolled students, subjects, curriculum assignments and class actions.</p></div> : <>
          <div className="cw-detail-head">
            <div>
              <p className="cw-eyebrow">{currentYear?.name||'Selected academic year'} · Class details</p>
              <h3>{className(selected)}</h3>
              <span className="cw-muted">Grade: {refs.grades?.find(g=>g.id===selected.grade)?.name||'Not assigned'}</span>
            </div>
            <div className="cw-actions">
              <button type="button" onClick={()=>setListHidden(v=>!v)}>{listHidden?'Show classes':'Hide classes'}</button>
              <button type="button" onClick={()=>{setClassData({section:selected.section||'',grade:key(selected.grade),is_active:selected.is_active});setModal('edit')}}>Edit</button>
              <button type="button" onClick={()=>setModal('deactivate')}>{selected.is_active?'Deactivate':'Reactivate'}</button>
            </div>
          </div>

          <div className="cw-subtabs">
            <button className={view==='students'?'chosen':''} onClick={()=>setView('students')}>Students ({studentCount})</button>
            <button className={view==='subjects'?'chosen':''} onClick={()=>setView('subjects')}>Subjects ({subjectCount})</button>
          </div>

          {view==='students' ? <>
            <div className="cw-section-heading"><h4>Class enrollment</h4><button className="cw-primary" onClick={()=>{setPlace({student:'',enrolled_on:new Date().toISOString().slice(0,10)});setModal('place')}}>+ Enroll student</button></div>
            <div className="cw-table-wrap"><BatchTable><thead><tr><th>#</th><th>Student</th><th>Enrolled</th><th>Status</th><th>Exit</th></tr></thead><tbody>{enrollments.map((e,i)=><tr key={e.id}><td>{(detailPage-1)*30+i+1}</td><td>{e.student_name?`${e.student_name} (${e.reg_number})`:'Name unavailable'}</td><td>{e.enrolled_on}</td><td>{e.status}</td><td>{e.exited_on||'—'}</td></tr>)}{!enrollments.length&&<tr><td colSpan="5">No class enrollments are recorded.</td></tr>}</tbody></BatchTable></div>
            {enrollments.length<studentCount&&<button className="cw-more" onClick={()=>detail(selected,detailPage+1,'students')}>Load more students</button>}
            <p className="cw-footnote">Transfers and withdrawals remain in Student Placements to preserve enrollment history.</p>
          </> : <>
            <div className="cw-section-heading"><h4>Subjects taught in this class</h4><button className="cw-primary" onClick={()=>{setSubjectData({subject:'',curriculum:'',planned_periods:0});setModal('subject')}}>+ Add subject</button></div>
            <div className="cw-table-wrap">
              <BatchTable>
                <thead>
                  <tr><th>#</th><th>Subject / sub-subjects</th><th>Assigned teachers</th><th>Curriculum</th><th>Planned periods</th><th>Actions</th></tr>
                </thead>
                <tbody>
                  {subjects.map((s,i)=>{
                    const roster=getRoster(s.id);
                    const hasSubs=!!roster?.sub_subjects?.length;
                    const parentTeachers=(roster?.teachers||[]).slice().sort(teacherSorter);
                    const subSubjects=(roster?.sub_subjects||[]).slice();
                    return <tr key={s.id}>
                      <td>{(detailPage-1)*30+i+1}</td>
                      <td>
                        <div className="cw-subject-stack">
                          <strong>{subjectName(s.subject)}</strong>
                          {hasSubs ? <div className="cw-sub-list">{subSubjects.map(sub=><div className="cw-sub-item" key={sub.id}><span className="cw-sub-name">• {sub.name}</span></div>)}</div> : <span className="cw-sub-note">No sub-subjects</span>}
                        </div>
                      </td>
                      <td>
                        {hasSubs ? <div className="cw-teacher-stack">
                          {subSubjects.map(sub=>{
                            const subTeachers=(sub.teachers||[]).slice().sort(teacherSorter);
                            return <div className="cw-teacher-block" key={sub.id}>
                              <div className="cw-teacher-title">{sub.name}</div>
                              <div className="cw-teacher-note">{subTeachers.length ? subTeachers.map(t=>`${teacherRole(t.role)}: ${t.name}`).join(' · ') : 'Teacher not assigned'}</div>
                              <div className="cw-inline-actions">
                                <button type="button" onClick={()=>openClassAssignment(s,sub,'lead')}>Lead</button>
                                <button type="button" onClick={()=>openClassAssignment(s,sub,'co')}>Co-teacher</button>
                              </div>
                            </div>;
                          })}
                        </div> : <div className="cw-teacher-stack">
                          <div className="cw-teacher-note">{parentTeachers.length ? parentTeachers.map(t=>`${teacherRole(t.role)}: ${t.name}`).join(' · ') : 'No teacher assigned'}</div>
                          <div className="cw-inline-actions">
                            <button type="button" onClick={()=>openClassAssignment(s,null,'lead')}>Lead</button>
                            <button type="button" onClick={()=>openClassAssignment(s,null,'co')}>Co-teacher</button>
                          </div>
                        </div>}
                      </td>
                      <td>{refs.curricula?.find(x=>key(x.id)===key(s.curriculum))?.title||'Curriculum not found'}</td>
                      <td>{s.planned_periods}</td>
                      <td>
                        <div className="cw-action-stack">
                          <button type="button" onClick={()=>{setSubjectData({...s});setModal('subject')}}>Edit</button>
                          <button type="button" onClick={()=>openSubAttach(s)}>+ Sub-subject</button>
                        </div>
                      </td>
                    </tr>;
                  })}
                  {!subjects.length&&<tr><td colSpan="6">No subjects assigned to this class.</td></tr>}
                </tbody>
              </BatchTable>
            </div>
            {subjects.length<subjectCount&&<button className="cw-more" onClick={()=>detail(selected,detailPage+1,'subjects')}>Load more subjects</button>}
          </>}
        </>}
      </section>
    </div>

    {modal==='attach-sub'&&<Modal title={`Add sub-subject · ${subjectName(targetSubject?.subject)}`} onClose={()=>setModal(null)}><form onSubmit={e=>{e.preventDefault();submit(()=>api('academics/sub-subjects/activate/',{token,method:'POST',body:{class_subject:targetSubject.id,sub_subject:subPick}}))}}><p>Choose an existing sub-subject for this specific class. Then assign its teacher from the class subjects table.</p><label>Sub-subject<select required value={subPick} onChange={e=>setSubPick(e.target.value)}><option value="">Select sub-subject</option>{subCatalog.filter(x=>x.is_active).map(x=><option key={x.id} value={x.id}>{x.name}</option>)}</select></label><div className="cw-modal-actions"><button type="button" onClick={()=>setModal(null)}>Cancel</button><button className="cw-primary" disabled={busy}>Add to this class</button></div></form></Modal>}

    {modal==='class-teacher'&&<Modal title={`Assign teacher · ${className(selected)}`} onClose={()=>setModal(null)}><form onSubmit={e=>{e.preventDefault();submit(saveClassTeacher)}}><p><strong>{subjectName(targetSubject?.subject)}{targetSub?` → ${targetSub.name}`:''}</strong></p><p>Teacher assignment applies to this class only. Other classes are unchanged.</p><label>Search staff<input value={staffSearch} onChange={e=>setStaffSearch(e.target.value)} placeholder="Enter teacher name"/></label><label>Teacher<select required value={teacherForm.teacher} onChange={e=>setTeacherForm({...teacherForm,teacher:e.target.value})}><option value="">Select teacher</option>{staffChoices.map(t=><option key={t.id} value={t.id}>{t.label}</option>)}</select></label><label>Assignment role<select value={teacherForm.role} onChange={e=>setTeacherForm({...teacherForm,role:e.target.value})}><option value="lead">Lead teacher</option><option value="co">Co-teacher</option></select></label><label>Start date<input type="date" required value={teacherForm.start_date} onChange={e=>setTeacherForm({...teacherForm,start_date:e.target.value})}/></label><label>Replacement reason (required when replacing a lead teacher)<input value={teacherForm.reason} onChange={e=>setTeacherForm({...teacherForm,reason:e.target.value})} placeholder="Reason for replacing the existing lead teacher"/></label><div className="cw-modal-actions"><button type="button" onClick={()=>setModal(null)}>Cancel</button><button className="cw-primary" disabled={busy}>Save teacher assignment</button></div></form></Modal>}

    {modal==='generate'&&<Modal title={`Create classes · ${currentYear?.name||'Select academic year'}`} onClose={()=>setModal(null)}><form onSubmit={e=>{e.preventDefault();submit(()=>api('academics/generate-classes/',{token,method:'POST',body:{academic_year:year,level_combination:generate.level_combination,grade:generate.grade||null,sections:generate.sections.split(',').map(x=>x.trim())}}))}}><label>Level and combination<select required value={generate.level_combination} onChange={e=>setGenerate({...generate,level_combination:e.target.value})}><option value="">Select</option>{(refs['level-combinations']||[]).map(l=><option key={l.id} value={l.id}>{getLabel('classes',{level_combination:l.id},refs)}</option>)}</select></label><label>Grade (optional)<select value={generate.grade} onChange={e=>setGenerate({...generate,grade:e.target.value})}><option value="">None</option>{(refs.grades||[]).map(g=><option value={g.id} key={g.id}>{g.name}</option>)}</select></label><label>Sections (separate with commas)<input value={generate.sections} onChange={e=>setGenerate({...generate,sections:e.target.value})} placeholder="A,B or leave blank for one class"/></label><div className="cw-modal-actions"><button type="button" onClick={()=>setModal(null)}>Cancel</button><button className="cw-primary" disabled={busy}>Create and inherit subjects</button></div></form></Modal>}

    {modal==='edit'&&<Modal title={`Edit ${className(selected)}`} onClose={()=>setModal(null)}><form onSubmit={e=>{e.preventDefault();submit(async()=>{const result=await api(`academics/records/classes/${selected.id}/`,{token,method:'PATCH',body:{section:classData.section,grade:classData.grade||null,is_active:classData.is_active}});setSelected(result)})}}><label>Section<input value={classData.section} onChange={e=>setClassData({...classData,section:e.target.value})}/></label><label>Grade<select value={classData.grade} onChange={e=>setClassData({...classData,grade:e.target.value})}><option value="">None</option>{(refs.grades||[]).map(g=><option key={g.id} value={g.id}>{g.name}</option>)}</select></label><label className="cw-check"><input type="checkbox" checked={!!classData.is_active} onChange={e=>setClassData({...classData,is_active:e.target.checked})}/> Active</label><p className="cw-footnote">Changing a section or cohort may affect references; use the class transfer workflow for students.</p><div className="cw-modal-actions"><button type="button" onClick={()=>setModal(null)}>Cancel</button><button className="cw-primary" disabled={busy}>Save changes</button></div></form></Modal>}

    {modal==='deactivate'&&<Modal title={selected?.is_active?'Deactivate class':'Reactivate class'} onClose={()=>setModal(null)}><p>Historical enrollments and curriculum records will be preserved. Hard deletion is disabled by the backend.</p><div className="cw-modal-actions"><button onClick={()=>setModal(null)}>Cancel</button><button className="cw-primary" disabled={busy} onClick={()=>submit(async()=>{const d=await api(`academics/records/classes/${selected.id}/`,{token,method:'PATCH',body:{is_active:!selected.is_active}});setSelected(d)})}>Confirm</button></div></Modal>}

    {modal==='place'&&<Modal title={`Enroll student · ${className(selected)}`} onClose={()=>setModal(null)}><form onSubmit={e=>{e.preventDefault();submit(()=>api('academics/place-student/',{token,method:'POST',body:{student:place.student,academic_class:selected.id,enrolled_on:place.enrolled_on}}))}}><label>Find student<input placeholder="Search student name or registration" value={studentSearch} onChange={e=>setStudentSearch(e.target.value)}/><select required value={place.student} onChange={e=>setPlace({...place,student:e.target.value})}><option value="">Select student</option>{studentOptions.map(s=><option value={s.id} key={s.id}>{s.label}</option>)}</select></label><label>Enrolled on<input type="date" required value={place.enrolled_on} onChange={e=>setPlace({...place,enrolled_on:e.target.value})}/></label><div className="cw-modal-actions"><button type="button" onClick={()=>setModal(null)}>Cancel</button><button className="cw-primary" disabled={busy}>Enroll student</button></div></form></Modal>}

    {modal==='subject'&&<Modal title={subjectData.id?'Edit class subject':'Add class subject'} onClose={()=>setModal(null)}><form onSubmit={e=>{e.preventDefault();const payload={academic_class:selected.id,subject:subjectData.subject,curriculum:subjectData.curriculum,planned_periods:Number(subjectData.planned_periods)};submit(()=>api(`academics/records/class-subjects/${subjectData.id?subjectData.id+'/':''}`,{token,method:subjectData.id?'PATCH':'POST',body:payload}))}}><label>Subject<select required value={subjectData.subject} onChange={e=>setSubjectData({...subjectData,subject:e.target.value})}><option value="">Select subject</option>{(refs.subjects||[]).map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label><label>Curriculum<select required value={subjectData.curriculum} onChange={e=>setSubjectData({...subjectData,curriculum:e.target.value})}><option value="">Select curriculum</option>{[...new Map([...(refs.curricula||[]),...curricula].map(c=>[c.id,c])).values()].filter(c=>!subjectData.subject||key(c.subject)===key(subjectData.subject)).map(c=><option key={c.id} value={c.id}>{c.title} ({c.version})</option>)}</select></label><label>Planned periods<input type="number" min="0" value={subjectData.planned_periods} onChange={e=>setSubjectData({...subjectData,planned_periods:e.target.value})}/></label><div className="cw-modal-actions"><button onClick={()=>setModal(null)} type="button">Cancel</button><button className="cw-primary" disabled={busy}>Save subject</button></div></form></Modal>}
  </div>;
}
