import React, { useEffect, useState } from 'react';
import { api } from './api';
import './AlumniPostSchool.css';

const KINDS = [
  ['universities', 'University'], ['education-levels', 'Education level'],
  ['programs', 'Study program'], ['qualifications', 'Qualification'],
  ['employers', 'Employer'],
];
const str = v => v === null || v === undefined ? '' : String(v);
const msg = e => e?.message || JSON.stringify(e);

function SearchReference({ kind, label, value, onChange, token, countryId, required = false }) {
  const [search, setSearch] = useState('');
  const [items, setItems] = useState([]);
  const [selected, setSelected] = useState(null);
  const [open, setOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [country, setCountry] = useState('');
  const [city, setCity] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    if (!token) return;
    let alive = true;
    const timer = setTimeout(async () => {
      try {
        const qs = new URLSearchParams({ search, ...(countryId ? { country_id: countryId } : {}) });
        const response = await api(`alumni-profiles/references/${kind}/?${qs}`, { token });
        if (alive) {
          setItems(response.results || []);
          if (value) {
            const found = (response.results || []).find(x => str(x.id) === str(value));
            if (found) setSelected(found);
          }
        }
      } catch (e) { if (alive) setError(msg(e)); }
    }, 220);
    return () => { alive = false; clearTimeout(timer); };
  }, [token, kind, search, countryId, value]);

  const hasCountry = kind === 'universities' || kind === 'employers';
  useEffect(() => {
    if (!value || !token || (selected && str(selected.id) === str(value))) return;
    let alive = true;
    api(`alumni-profiles/references/${kind}/?id=${encodeURIComponent(value)}`, { token })
      .then(r => { if (alive && r.results?.[0]) setSelected(r.results[0]); })
      .catch(() => {});
    return () => { alive = false; };
  }, [kind, value, token]);
  async function addNew() {
    if (!search.trim()) return;
    setError('');
    try {
      const payload = { name: search.trim() };
      if (hasCountry) {
        if (!country) { setError('Select a country before adding an institution or employer.'); return; }
        payload.country_id = Number(country);
        payload.city = city.trim();
      }
      const item = await api(`alumni-profiles/references/${kind}/`, { token, method: 'POST', body: payload });
      setSelected(item); onChange(str(item.id)); setOpen(false); setCreating(false);
    } catch (e) { setError(msg(e)); }
  }
  return <div className="alumni-ref">
    <label>{label}{required ? ' *' : ''}</label>
    <input value={open ? search : (selected?.name || search)}
      onFocus={() => { setOpen(true); if (selected) setSearch(''); }}
      onChange={e => { setSearch(e.target.value); setOpen(true); onChange(''); setSelected(null); }}
      placeholder={`Search ${label.toLowerCase()}...`} aria-label={label} />
    {selected && <button type="button" className="alumni-mini" onClick={() => { setSelected(null); onChange(''); setSearch(''); setOpen(true); }}>Clear</button>}
    {open && <div className="alumni-dropdown">
      {items.map(item => <button key={item.id} type="button"
        onClick={() => { onChange(str(item.id)); setSelected(item); setSearch(item.name); setOpen(false); }}>
        {item.name}{item.country_name ? ` — ${item.city ? item.city + ', ' : ''}${item.country_name}` : ''}
      </button>)}
      {kind !== 'countries' && <button type="button" className="alumni-mini" onClick={() => setCreating(true)}>+ Add new {label.toLowerCase()}</button>}
      <button type="button" className="alumni-mini" onClick={() => setOpen(false)}>Close list</button>
    </div>}
    {creating && <div className="alumni-create">
      <div className="alumni-muted">Create: {search || '(enter a name above)'}</div>
      {hasCountry && <>
        <SearchReference kind="countries" label="Country" token={token} value={country} onChange={setCountry} required />
        <input placeholder="City or town" value={city} onChange={e => setCity(e.target.value)}/>
      </>}
      <button type="button" onClick={addNew}>Save reference</button>
      <button type="button" onClick={() => setCreating(false)}>Cancel</button>
    </div>}
    {error && <p role="alert" className="alumni-error">{error}</p>}
  </div>;
}

const educationBlank = { kind: 'education', university_id: '', education_level_id: '', program_id: '', qualification_id: '', start_date: '', end_date: '', scholarship: '', status: 'enrolled' };
const employmentBlank = { kind: 'employment', employer_id: '', employment_type: 'employed', job_title: '', sector: '', work_country_id: '', work_city: '', work_address: '', start_date: '', end_date: '', is_current: false };

export default function AlumniPostSchool({ token, userId }) {
  const [data, setData] = useState({ education: [], employment: [] });
  const [current, setCurrent] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  async function reload() {
    if (!userId) return;
    try {
      const response = await api(`alumni-profiles/history/${userId}/`, { token });
      setData(response);
    } catch (e) { setError(msg(e)); }
  }
  useEffect(() => { reload(); setCurrent(null); }, [token, userId]);
  const update = (key, value) => setCurrent(p => ({ ...p, [key]: value }));
  const input = (label, field, type = 'text') => <label className="alumni-field">{label}
    <input type={type} value={current?.[field] ?? ''} onChange={e => update(field, e.target.value)} />
  </label>;
  async function save(e) {
    e.preventDefault(); if (!current || busy) return;
    setBusy(true); setError(''); setNotice('');
    try {
      await api(`alumni-profiles/history/${userId}/`, { token, method: 'POST', body: current });
      setCurrent(null); setNotice('Alumni history saved.'); await reload();
    } catch (err) { setError(msg(err)); } finally { setBusy(false); }
  }
  return <section className="alumni-panel">
    <h2>Alumni — Further Education & Employment</h2>
    <p className="alumni-muted">Universities, employers, education levels, qualifications and programs are selected from shared searchable lists.</p>
    <div className="alumni-actions">
      <button type="button" onClick={() => setCurrent({ ...educationBlank })}>+ Further education</button>
      <button type="button" onClick={() => setCurrent({ ...employmentBlank })}>+ Employment</button>
    </div>
    {error && <p className="alumni-error" role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {current && <form onSubmit={save} className="alumni-editor">
      <h3>{current.id ? 'Edit' : 'Add'} {current.kind === 'education' ? 'further education' : 'employment'}</h3>
      {current.kind === 'education' ? <>
        <SearchReference token={token} kind="universities" label="University / Institution" value={current.university_id} onChange={v => update('university_id', v)} required />
        <SearchReference token={token} kind="education-levels" label="Education level" value={current.education_level_id} onChange={v => update('education_level_id', v)} required />
        <SearchReference token={token} kind="programs" label="Study program" value={current.program_id} onChange={v => update('program_id', v)} required />
        <SearchReference token={token} kind="qualifications" label="Qualification" value={current.qualification_id} onChange={v => update('qualification_id', v)} />
        {input('Scholarship', 'scholarship')}
        <label className="alumni-field">Status<select value={current.status} onChange={e => update('status', e.target.value)}>{['enrolled', 'completed', 'withdrawn', 'deferred'].map(s => <option value={s} key={s}>{s}</option>)}</select></label>
      </> : <>
        <SearchReference token={token} kind="employers" label="Employer" value={current.employer_id} onChange={v => update('employer_id', v)} />
        <label className="alumni-field">Employment type<select value={current.employment_type} onChange={e => update('employment_type', e.target.value)}>{['employed', 'self_employed', 'internship', 'unemployed', 'other'].map(s => <option value={s} key={s}>{s.replaceAll('_', ' ')}</option>)}</select></label>
        {input('Job title', 'job_title')}{input('Sector', 'sector')}
        <SearchReference token={token} kind="countries" label="Work country" value={current.work_country_id} onChange={v => update('work_country_id', v)} />
        {input('Work city', 'work_city')}{input('Work address', 'work_address')}
        <label className="alumni-field"><input type="checkbox" checked={!!current.is_current} onChange={e => update('is_current', e.target.checked)} /> Current position</label>
      </>}
      {input('Start date', 'start_date', 'date')}
      {!current.is_current && input('End date', 'end_date', 'date')}
      <div className="alumni-actions"><button disabled={busy} type="submit">{busy ? 'Saving...' : 'Save'}</button><button type="button" onClick={() => setCurrent(null)}>Cancel</button></div>
    </form>}
    <h3>Further education</h3>
    <div className="alumni-history">{(data.education || []).map(row => <div key={row.id} className="alumni-history-item">
      <span>{row.institution} · {row.education_level} · {row.program}{row.qualification ? ` · ${row.qualification}` : ''} {row.matched ? '' : ' · Legacy: needs matching'}</span>
      <button type="button" onClick={() => setCurrent({ ...educationBlank, ...row, kind: 'education', start_date: str(row.start_date), end_date: str(row.end_date) })}>Edit / Match</button>
    </div>)}{!data.education?.length && <p>No education history recorded.</p>}</div>
    <h3>Employment</h3>
    <div className="alumni-history">{(data.employment || []).map(row => <div key={row.id} className="alumni-history-item">
      <span>{row.employer || 'No employer'} · {row.job_title || row.employment_type} · {row.location || 'Location not specified'}{row.is_current ? ' · Current' : ''}{row.matched ? '' : ' · Legacy: needs matching'}</span>
      <button type="button" onClick={() => setCurrent({ ...employmentBlank, ...row, kind: 'employment', start_date: str(row.start_date), end_date: str(row.end_date) })}>Edit / Match</button>
    </div>)}{!data.employment?.length && <p>No employment history recorded.</p>}</div>
  </section>;
}
