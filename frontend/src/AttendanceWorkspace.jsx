import BatchTable from './BatchTable';
import React, {useEffect,useMemo,useState} from 'react';
import {api} from './api';
import './PositionDashboard.css';
import './FamilyAbsence.css';

const localToday=()=>{const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;};
const statuses=[['present','Present'],['absent','Absent'],['excused','Excused']];

export default function AttendanceWorkspace({token,mode,academicYearId,onBack}){
  const family=mode==='family';
  const [date,setDate]=useState(localToday());
  const [scopes,setScopes]=useState([]),[scope,setScope]=useState('');
  const [roster,setRoster]=useState(null),[values,setValues]=useState({}),[reasons,setReasons]=useState({});
  const [edited,setEdited]=useState({}),[search,setSearch]=useState('');
  const [periodValues,setPeriodValues]=useState({});
  const [loading,setLoading]=useState(false),[saving,setSaving]=useState(false);
  const [error,setError]=useState(''),[message,setMessage]=useState('');
  useEffect(()=>{
    let live=true;
    setScope('');setRoster(null);setValues({});setReasons({});setEdited({});setPeriodValues({});setError('');
    if(!academicYearId){setScopes([]);setError('Select an academic year in the ASYV MIS header.');return;}
    api(`registry/attendance/scopes/?mode=${mode}&academic_year=${encodeURIComponent(academicYearId)}`,{token})
      .then(d=>{if(live)setScopes(d.results||[])})
      .catch(e=>{if(live)setError(e.message)});
    return()=>{live=false};
  },[token,mode,academicYearId]);
  useEffect(()=>{
    if(!scope||!date){setRoster(null);setValues({});setReasons({});setEdited({});setPeriodValues({});return;}
    let live=true;setLoading(true);setError('');setMessage('');setEdited({});
    api(`registry/attendance/roster/?mode=${mode}&scope=${encodeURIComponent(scope)}&date=${encodeURIComponent(date)}&academic_year=${encodeURIComponent(academicYearId||'')}`,{token})
      .then(d=>{if(live){setRoster(d);setValues(Object.fromEntries(d.students.map(s=>[s.id,s.status||''])));setReasons(Object.fromEntries(d.students.map(s=>[s.id,s.reason||''])));setPeriodValues(Object.fromEntries(d.students.map(s=>[s.id,s.periods||[]])));}})
      .catch(e=>{if(live){setRoster(null);setError(e.message)}})
      .finally(()=>{if(live)setLoading(false)});
    return()=>{live=false};
  },[token,mode,scope,date,academicYearId]);
  const filtered=useMemo(()=>roster?.students?.filter(s=>(s.name+' '+(s.reg_number||'')).toLowerCase().includes(search.toLowerCase()))||[],[roster,search]);
  const absentCount=Object.values(values).filter(s=>s==='absent').length;
  const edits=Object.keys(edited);
  const toggle=(id)=>{
    const next=values[id]==='absent'?'clear':'absent';
    setValues(v=>({...v,[id]:next}));setEdited(v=>({...v,[id]:true}));setMessage('');
  };
  const changeReason=(id,value)=>{setReasons(v=>({...v,[id]:value}));setEdited(v=>({...v,[id]:true}));setMessage('');};
  const togglePeriod=(id,p)=>{setPeriodValues(old=>({...old,[id]:(old[id]||[]).includes(p)?old[id].filter(x=>x!==p):[...(old[id]||[]),p]}));setValues(v=>({...v,[id]:'absent'}));setEdited(v=>({...v,[id]:true}));};
  async function save(){
    let entries;
    if(family){
      entries=edits.map(id=>({student:Number(id),status:values[id]||'clear',reason:(reasons[id]||'').trim()}));
      if(!entries.length){setError('Select a student who did not go to school.');return;}
      if(entries.some(x=>x.status==='absent'&&!x.reason)){setError('Enter a reason for every selected absent student.');return;}
    }else{
      entries=edits.map(student=>({student:Number(student),status:values[student]||'clear',periods:values[student]==='absent'?(periodValues[student]||[]):[]}));
      if(!entries.length){setError('Select at least one absent student or clear a previous absence.');return;}
    }
    setSaving(true);setError('');setMessage('');
    try{
      const result=await api('registry/attendance/save/',{token,method:'POST',body:{mode,date,scope,academic_year:academicYearId,entries}});
      setMessage(family?`Absence register saved: ${result.saved||0} recorded, ${result.cleared||0} removed.`:`Saved ${result.saved} class attendance entries.`);
      setEdited({});
      // Refresh server state, including any removed entries.
      const d=await api(`registry/attendance/roster/?mode=${mode}&scope=${encodeURIComponent(scope)}&date=${encodeURIComponent(date)}&academic_year=${encodeURIComponent(academicYearId||'')}`,{token});
      setRoster(d);setValues(Object.fromEntries(d.students.map(s=>[s.id,s.status||''])));setReasons(Object.fromEntries(d.students.map(s=>[s.id,s.reason||''])));setPeriodValues(Object.fromEntries(d.students.map(s=>[s.id,s.periods||[]])));
    }catch(e){setError(e.message)}finally{setSaving(false)}
  }
  return <section className="pd-attendance">
    <div className="pd-attendance-head"><div><h2>{family?'Students absent from school · by family':'Academic class attendance'}</h2><p>{family?'Click only the students who did not go to school, then record the reason. Everyone else is left unmarked.':'Select absent students and tick any known absent periods P1–P6. Unselected students are considered present.'}</p></div><button type="button" onClick={onBack}>← Dashboard</button></div>
    <div className="pd-attendance-toolbar"><label>Date<input aria-label="Attendance date" type="date" max={localToday()} value={date} onChange={e=>setDate(e.target.value)}/></label><label>{family?'Family':'Class'}<select value={scope} onChange={e=>setScope(e.target.value)}><option value="">Select {family?'family':'class'}</option>{scopes.map(s=><option key={s.id} value={s.id}>{s.name}{s.grade?` · ${s.grade}`:''}</option>)}</select></label></div>
    {error&&<p className="pd-msg pd-error" role="alert">{error}</p>}{message&&<p className="pd-msg pd-success" role="status">{message}</p>}
    {loading&&<p>Loading current students…</p>}
    {roster&&!loading&&<>
      <div className="pd-attendance-count"><strong>{roster.scope_name}</strong><span>{family?`${absentCount} absent student(s) selected · ${roster.total_students} current students`:`${Object.values(values).filter(Boolean).length} marked / ${roster.total_students}`}</span></div>
      {family&&<label className="fa-search">Find student<input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search by student name or registration number"/></label>}
      {family?<div className="fa-list">{filtered.map(s=>{
        const active=values[s.id]==='absent';
        return <div className={'fa-student '+(active?'fa-student-active':'')} key={s.id}>
          <button type="button" className="fa-student-choice" aria-pressed={active} onClick={()=>toggle(s.id)}><span className="fa-check">{active?'✓':'+'}</span><span><strong>{s.name}</strong><small>{s.reg_number||'No registration number'}</small></span><span className="fa-state">{active?'Absent':'Select if absent'}</span></button>
          {active&&<label className="fa-reason">Reason student did not go to school<textarea rows="2" value={reasons[s.id]||''} onChange={e=>changeReason(s.id,e.target.value)} required placeholder="e.g. Illness, hospital referral, family emergency…"/></label>}
          {!active&&values[s.id]==='clear'&&<p className="fa-removal">Previous absence will be removed when you save.</p>}
        </div>;
      })}{!filtered.length&&<p>No matching current students.</p>}</div>:<div className="pd-table-scroller"><BatchTable className="pd-attendance-table"><thead><tr><th>Student</th><th>Registration</th><th>Absent</th>{['P1','P2','P3','P4','P5','P6'].map(p=><th key={p}>{p}</th>)}</tr></thead><tbody>{roster.students.map(s=><tr key={s.id}><td>{s.name}</td><td>{s.reg_number||'—'}</td><td><label><input type="checkbox" checked={values[s.id]==='absent'} onChange={e=>{setValues(v=>({...v,[s.id]:e.target.checked?'absent':'clear'}));setEdited(v=>({...v,[s.id]:true}));if(!e.target.checked)setPeriodValues(v=>({...v,[s.id]:[]}));}}/> Absent</label></td>{['P1','P2','P3','P4','P5','P6'].map(p=><td key={p}><label><input type="checkbox" aria-label={`${p} absent for ${s.name}`} checked={(periodValues[s.id]||[]).includes(p)} onChange={()=>togglePeriod(s.id,p)} />{p}</label></td>)}</tr>)}</tbody></BatchTable></div>}
      <div className="pd-attendance-footer"><p>{family?'Only selected absences with a reason are saved. Unselected students are not automatically recorded as present. Click an already selected student to remove that absence.':'Students without an absent record are considered present. Historical periods without recorded values remain blank.'}</p><button type="button" disabled={saving||!edits.length} onClick={save}>{saving?'Saving…':family?'Save selected absences':'Save attendance'}</button></div>
    </>}
  </section>;
}
