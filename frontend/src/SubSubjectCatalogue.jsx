import BatchTable from './BatchTable';
import React, {useEffect,useState} from 'react';
import {api} from './api';
const rows = d => Array.isArray(d) ? d : (d?.results || []);
export default function SubSubjectCatalogue({token}) {
  const [list,setList]=useState([]),[subjects,setSubjects]=useState([]);
  const [parent,setParent]=useState(''),[name,setName]=useState(''),[code,setCode]=useState('');
  const [error,setError]=useState(''),[busy,setBusy]=useState(false);
  async function load(){
    const [a,b]=await Promise.all([api('academics/sub-subjects/?page=1',{token}),api('academics/choices/subjects/?page=1',{token})]);
    setList(rows(a));setSubjects(rows(b));
  }
  useEffect(()=>{load().catch(e=>setError(e.message))},[token]);
  async function save(e){e.preventDefault();setBusy(true);setError('');try{
    await api('academics/sub-subjects/create/',{token,method:'POST',body:{parent_subject:parent,name,code}});
    setName('');setCode('');await load();
  }catch(e){setError(e.message)}finally{setBusy(false)}}
  return <section><h3>Master sub-subject catalogue</h3><p>Create sub-subject names here. To assign a teacher, open Academic Classes, choose the class and subject, then assign the teacher there.</p>
  {error&&<p role="alert">{error}</p>}
  <form onSubmit={save} className="acad-grid">
  <label>Main subject<select required value={parent} onChange={e=>setParent(e.target.value)}><option value="">Choose main subject</option>{subjects.map(s=><option key={s.id} value={s.id}>{s.label}</option>)}</select></label>
  <label>Sub-subject name<input required value={name} onChange={e=>setName(e.target.value)}/></label>
  <label>Code (optional)<input value={code} onChange={e=>setCode(e.target.value)}/></label>
  <button disabled={busy}>Create sub-subject</button></form>
  <BatchTable><thead><tr><th>Main subject</th><th>Sub-subject</th></tr></thead><tbody>{list.map(s=><tr key={s.id}><td>{s.parent_subject_name}</td><td>{s.name}</td></tr>)}</tbody></BatchTable>
  </section>
}
