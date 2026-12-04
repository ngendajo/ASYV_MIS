import BatchTable from './BatchTable';
import React, { useEffect, useState } from 'react';
import { api } from './api';
import './AcademicManagement.css';

const endpoint = 'academics/';
const today = () => new Date().toLocaleDateString('en-CA');
const rows = result => Array.isArray(result) ? result : result?.results || [];
const err = error => error?.message || String(error);

function Finder({ token, resource, label, value, onChange, required = true }) {
  const [text, setText] = useState('');
  const [items, setItems] = useState([]);
  const [next, setNext] = useState(null);
  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => api(`${endpoint}choices/${resource}/?q=${encodeURIComponent(text)}&selected=${encodeURIComponent(value || '')}`, { token })
      .then(data => { if (active) { setItems(rows(data)); setNext(data.next); } })
      .catch(() => { if (active) setItems([]); }), 250);
    return () => { active = false; clearTimeout(timer); };
  }, [token, resource, text, value]);
  const selected = items.some(x => String(x.id) === String(value));
  return <label>{label}<input value={text} onChange={e => setText(e.target.value)} placeholder={`Search ${label.toLowerCase()}`}/>
    <select required={required} value={value || ''} onChange={e => onChange(e.target.value)}>
      <option value="">Select {label}</option>
      {!selected && value && <option value={value}>Current selection</option>}
      {items.map(x => <option key={x.id} value={x.id}>{x.label}</option>)}
    </select>{next && <button type="button" onClick={async () => {
      const v = await api(`${endpoint}choices/${resource}/?q=${encodeURIComponent(text)}&page=${next}`, { token });
      setItems(previous => [...previous, ...rows(v).filter(x => !previous.some(y => y.id === x.id))]); setNext(v.next);
    }}>More choices</button>}</label>;
}

export default function SubSubjectManagement({ token }) {
  const [subject, setSubject] = useState('');
  const [name, setName] = useState('');
  const [code, setCode] = useState('');
  const [master, setMaster] = useState([]);
  const [masterCount, setMasterCount] = useState(0);
  const [masterPage, setMasterPage] = useState(1);
  const [classSubject, setClassSubject] = useState('');
  const [subSubject, setSubSubject] = useState('');
  const [activeItems, setActiveItems] = useState([]);
  const [active, setActive] = useState('');
  const [units, setUnits] = useState([]);
  const [selectedTopics, setSelectedTopics] = useState([]);
  const [teacher, setTeacher] = useState('');
  const [role, setRole] = useState('lead');
  const [startDate, setStartDate] = useState(today());
  const [reason, setReason] = useState('');
  const [status, setStatus] = useState('in_progress');
  const [topic, setTopic] = useState('');
  const [completeDate, setCompleteDate] = useState(today());
  const [remarks, setRemarks] = useState('');
  const [term, setTerm] = useState('');
  const [lesson, setLesson] = useState('');
  const [periods, setPeriods] = useState(1);
  const [coverage, setCoverage] = useState(null);
  const [message, setMessage] = useState('');
  const [problem, setProblem] = useState('');
  const [busy, setBusy] = useState(false);

  const request = async (url, body = null) => {
    setProblem(''); setMessage(''); setBusy(true);
    try {
      const r = await api(endpoint + url, { token, ...(body ? { method: 'POST', body } : {}) });
      if (body) setMessage('Saved successfully.');
      return r;
    } catch (e) { setProblem(err(e)); return null; }
    finally { setBusy(false); }
  };
  async function loadMaster(page = 1) {
    const r = await request(`sub-subjects/?page=${page}`);
    if (r) { setMaster(before => page === 1 ? rows(r) : [...before, ...rows(r).filter(x => !before.some(y => y.id === x.id))]); setMasterCount(r.count); setMasterPage(page); }
  }
  async function loadClasses(id = classSubject) {
    if (!id) { setActiveItems([]); return; }
    const r = await request(`sub-subjects/class-list/?class_subject=${encodeURIComponent(id)}`);
    if (r) setActiveItems(rows(r));
  }
  async function loadCurriculum(id = classSubject) {
    if (!id) { setUnits([]); return; }
    const r = await request(`units-topics/${id}/`);
    if (r) setUnits(r.units || []);
  }
  async function loadCoverage(id = active, cs = classSubject) {
    if (id) { const r = await request(`sub-subjects/coverage/?class_sub_subject=${id}`); if (r) setCoverage(r); }
    else if (cs) { const r = await request(`sub-subjects/parent-coverage/?class_subject=${cs}`); if (r) setCoverage(r); }
  }
  useEffect(() => { if (token) loadMaster(); }, [token]);
  useEffect(() => { if (classSubject) { loadClasses(classSubject); loadCurriculum(classSubject); } }, [classSubject, token]);
  useEffect(() => { if (active || classSubject) loadCoverage(active, classSubject); }, [active, classSubject]);
  const allTopics = units.flatMap(u => u.topics.map(t => ({ ...t, unit: u.title, label: `${u.number}.${t.number} ${t.title}` })));

  return <section className="admin-workspace">
    <h2>Sub-Subjects & Shared Curriculum</h2>
    <p>Define subdivisions once, assign curriculum topics for each class, appoint lead/co-teachers and record progress without duplicating the parent curriculum.</p>
    {problem && <p className="err" role="alert">{problem}</p>}{message && <p role="status">{message}</p>}
    <h3>1. Define a sub-subject</h3>
    <form onSubmit={async e => { e.preventDefault(); const r = await request('sub-subjects/create/', { parent_subject: subject, name, code }); if (r) { setName(''); setCode(''); loadMaster(); } }}>
      <div className="acad-grid"><Finder token={token} resource="subjects" label="Parent subject" value={subject} onChange={setSubject}/>
      <label>Sub-subject name<input required value={name} onChange={e => setName(e.target.value)} placeholder="Physical Geography"/></label>
      <label>Code (optional)<input value={code} onChange={e => setCode(e.target.value)} /></label></div>
      <button disabled={busy}>Create sub-subject</button>
    </form>
    <BatchTable><thead><tr><th>Parent subject</th><th>Sub-subject</th><th>Active</th></tr></thead><tbody>
      {master.map(s => <tr key={s.id}><td>{s.parent_subject_name}</td><td>{s.name}</td><td>{s.is_active ? 'Yes' : 'No'}</td></tr>)}
    </tbody></BatchTable>{master.length < masterCount && <button disabled={busy} onClick={() => loadMaster(masterPage + 1)}>Load next 30</button>}
    <h3>2. Enable for an academic class subject</h3>
    <Finder token={token} resource="class-subjects" label="Class subject" value={classSubject} onChange={v => { setClassSubject(v); setActive(''); setCoverage(null); }}/>
    <form onSubmit={async e => { e.preventDefault(); const r = await request('sub-subjects/activate/', { class_subject: classSubject, sub_subject: subSubject }); if (r) loadClasses(); }}>
      <Finder token={token} resource="sub-subjects" label="Sub-subject" value={subSubject} onChange={setSubSubject}/>
      <button disabled={busy || !classSubject}>Activate</button>
    </form>
    <label>Active sub-subject<select value={active} onChange={e => { setActive(e.target.value); setSelectedTopics([]); setTopic(''); }}>
      <option value="">Parent subject (all topics)</option>{activeItems.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
    <h3>3. Allocate topics</h3>
    <p>Tick topics from the parent curriculum. Each topic can have only one sub-subject owner in this class.</p>
    <div style={{maxHeight:260,overflowY:'auto',border:'1px solid #ccc',padding:12}}>
      {allTopics.map(t => <label key={t.id} style={{display:'block',marginBottom:6}}><input type="checkbox" checked={selectedTopics.includes(t.id)} onChange={e => setSelectedTopics(old => e.target.checked ? [...old,t.id] : old.filter(i => i !== t.id))}/> {t.label} — {t.unit}</label>)}
      {!allTopics.length && <p>Choose a class subject with an existing curriculum.</p>}
    </div>
    <button disabled={busy || !active || !selectedTopics.length} onClick={async () => {const r=await request('sub-subjects/allocate/',{class_sub_subject:active,topic_ids:selectedTopics});if(r){setSelectedTopics([]);loadClasses();loadCoverage();}}}>Allocate selected topics</button>
    <h3>4. Teacher assignments</h3>
    <form onSubmit={async e => {e.preventDefault();await request('sub-subjects/assign/',{class_sub_subject:active,teacher,role,start_date:startDate,reason});}}>
      <div className="acad-grid"><Finder token={token} resource="teachers" label="Teacher" value={teacher} onChange={setTeacher}/>
      <label>Role<select value={role} onChange={e => setRole(e.target.value)}><option value="lead">Lead</option><option value="co">Co-teacher</option></select></label>
      <label>Start date<input type="date" required value={startDate} onChange={e => setStartDate(e.target.value)}/></label>
      <label>Replacement reason<input value={reason} onChange={e => setReason(e.target.value)}/></label></div>
      <button disabled={busy || !active}>Assign / replace teacher</button>
    </form>
    <h3>5. Topic progress</h3>
    <form onSubmit={async e => {e.preventDefault();const r=await request('sub-subjects/progress/',{class_sub_subject:active,topic,status,start_date:status==='not_started'?null:startDate,completed_date:status==='completed'?completeDate:null,remarks});if(r)loadCoverage();}}>
      <div className="acad-grid"><label>Topic<select required value={topic} onChange={e => setTopic(e.target.value)}><option value="">Choose topic</option>{coverage?.topics?.map(t => <option key={t.id} value={t.id}>{t.unit} / {t.title}</option>)}</select></label>
      <label>Status<select value={status} onChange={e => setStatus(e.target.value)}><option value="not_started">Not Started</option><option value="in_progress">In Progress</option><option value="completed">Completed</option></select></label>
      {status==='completed' && <label>Completed on<input type="date" required value={completeDate} onChange={e => setCompleteDate(e.target.value)}/></label>}
      <label>Remarks<input value={remarks} onChange={e => setRemarks(e.target.value)}/></label></div>
      <button disabled={busy || !active}>Record topic progress</button>
    </form>
    <h3>6. Teaching activity</h3>
    <form onSubmit={async e => {e.preventDefault();await request('sub-subjects/activity/',{class_sub_subject:active,term,teaching_date:startDate,title:lesson,periods_delivered:Number(periods),topic_ids:topic?[Number(topic)]:[]});}}>
      <div className="acad-grid"><Finder token={token} resource="terms" label="Term" value={term} onChange={setTerm}/>
      <label>Lesson title<input required value={lesson} onChange={e => setLesson(e.target.value)}/></label>
      <label>Periods delivered<input type="number" required min="1" value={periods} onChange={e => setPeriods(e.target.value)}/></label>
      <label>Teaching date<input type="date" value={startDate} onChange={e => setStartDate(e.target.value)}/></label></div>
      <button disabled={busy || !active}>Save teaching activity</button>
    </form>
    <h3>7. Content coverage</h3>
    <button type="button" onClick={() => loadCoverage()} disabled={busy || !classSubject}>Refresh coverage</button>
    {coverage && <div><h4>{coverage.name || coverage.parent_subject || 'Coverage'}: {coverage.percent === null ? 'No topics' : `${coverage.percent}%`}</h4>
      <p>Completed: {coverage.completed} · In progress: {coverage.in_progress} · Not started: {coverage.not_started} · Total: {coverage.total} · Delivered periods: {coverage.delivered_periods}</p>
      {coverage.unallocated_count != null && <p><strong>Unallocated curriculum topics: {coverage.unallocated_count}</strong></p>}
      {(coverage.sub_subjects || []).map(s => <p key={s.id}>{s.name}: {s.completed}/{s.total} topics ({s.percent ?? '—'}%)</p>)}
      {(coverage.topics || []).map(t => <p key={t.id}>{t.unit} → {t.title}: {t.status.replace('_',' ')}</p>)}
    </div>}
  </section>;
}
