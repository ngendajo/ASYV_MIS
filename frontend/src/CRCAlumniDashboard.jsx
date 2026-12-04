import React, { useEffect, useMemo, useState } from 'react';
import { api } from './api';
import './CRCAlumniDashboard.css';

const EMPLOYMENT_COLORS = ['#4d84c4', '#99b85a', '#efbb52', '#d9534f', '#8a8f98'];
const EDUCATION_COLORS = ['#4d84c4', '#99b85a', '#efbb52', '#d9534f', '#8a8f98'];
const STATUS_COLORS = {
  employment_only: '#4d84c4',
  further_education_only: '#99b85a',
  both: '#efbb52',
  neither: '#d9534f',
};
const GENDER_OPTIONS = [
  ['all', 'All'],
  ['male', 'Male'],
  ['female', 'Female'],
  ['unknown', 'Not recorded'],
];

const fmtPct = (value) => value == null ? '0%' : `${Number(value).toFixed(1)}%`;
const friendlyType = (value) => ({ employed: 'Full-time', internship: 'Intern', self_employed: 'Self-employed', other: 'Other', unemployed: 'Unemployed' }[value] || value || 'Other');

function Arc({ cx, cy, r, startAngle, endAngle, color }) {
  if (endAngle - startAngle >= 359.999) return <circle cx={cx} cy={cy} r={r} fill={color}/>;
  const rad = (deg) => (Math.PI / 180) * deg;
  const x1 = cx + r * Math.cos(rad(startAngle));
  const y1 = cy + r * Math.sin(rad(startAngle));
  const x2 = cx + r * Math.cos(rad(endAngle));
  const y2 = cy + r * Math.sin(rad(endAngle));
  const large = endAngle - startAngle > 180 ? 1 : 0;
  return <path d={`M ${cx} ${cy} L ${x1} ${y1} A ${r} ${r} 0 ${large} 1 ${x2} ${y2} Z`} fill={color} />;
}

function SimplePieChart({ title, description, items, colors }) {
  const total = items.reduce((sum, item) => sum + Number(item.count || 0), 0);
  let angle = -90;
  return <section className="crc-card crc-chart-card">
    <h3>{title}</h3>
    {description && <p className="crc-muted">{description}</p>}
    <div className="crc-pie-wrap">
      <svg viewBox="0 0 220 220" className="crc-pie-svg" role="img" aria-label={title}>
        <circle cx="110" cy="110" r="76" fill="#eef3ef" />
        {items.filter(item => item.count > 0).map((item, index) => {
          const sweep = total ? (Number(item.count) / total) * 360 : 0;
          const start = angle;
          const end = angle + sweep;
          angle = end;
          return <Arc key={item.label} cx={110} cy={110} r={76} startAngle={start} endAngle={end} color={colors[index % colors.length]} />;
        })}
        <circle cx="110" cy="110" r="38" fill="#fff" />
        <text x="110" y="102" textAnchor="middle" fontSize="13" fill="#4f5d4f">Total</text>
        <text x="110" y="122" textAnchor="middle" fontSize="18" fontWeight="700" fill="#315a43">{total}</text>
      </svg>
      <div className="crc-legend">{items.map((item, index) => <div key={item.label} className="crc-legend-item"><span className="crc-swatch" style={{ background: colors[index % colors.length] }} /><strong>{item.label}</strong><span>{fmtPct(item.percentage)}</span></div>)}</div>
    </div>
  </section>;
}

function RankList({ title, description, items, formatter }) {
  return <section className="crc-card">
    <h3>{title}</h3>
    {description && <p className="crc-muted">{description}</p>}
    <div className="crc-scroll-list">
      {items.length ? items.map((item) => <div key={item.label} className="crc-rank-item"><strong>{item.label}</strong><span>{formatter ? formatter(item) : (item.count??0)}</span></div>) : <p className="crc-muted">No data available for the selected filter.</p>}
    </div>
  </section>;
}

function CountryChips({ items }) {
  return <section className="crc-card">
    <h3>Colleges Attended by Country</h3>
    <p className="crc-muted">A breakdown of alumni destinations by country for recorded further education.</p>
    <div className="crc-chip-cloud">
      {items.length ? items.map(item => <span key={item.label} className="crc-chip">{item.label} ({item.count})</span>) : <p className="crc-muted">No country data available for the selected filter.</p>}
    </div>
  </section>;
}

function TrendChart({ trends = [] }) {
  return <div className="crc-trend-chart">
    {trends.map(row => {
      const total = Number(row.total || 0) || 1;
      return <div key={row.year} className="crc-trend-col">
        <div className="crc-trend-bar">
          {['employment_only', 'further_education_only', 'both', 'neither'].map((key) => {
            const count = Number(row[key]?.count || 0);
            const height = total ? (count / total) * 100 : 0;
            return <div key={key} className="crc-trend-segment" title={`${row.year} · ${key.replaceAll('_', ' ')}: ${count}`} style={{ height: `${height}%`, background: STATUS_COLORS[key] }} />;
          })}
        </div>
        <div className="crc-trend-year">{row.year}</div>
        <small>{row.total}</small>
      </div>;
    })}
  </div>;
}

function TrendTable({ trends = [] }) {
  const years = trends.map(x => x.year);
  const rowValue = (key, part = 'count') => trends.map(item => key === 'total' ? item.total : item[key]?.[part] || 0);
  const rows = [
    ['Total Alumni', rowValue('total')],
    ['Employment Only (Count)', rowValue('employment_only')],
    ['Employment Only (%)', rowValue('employment_only', 'percentage')],
    ['Further Edu Only (Count)', rowValue('further_education_only')],
    ['Further Edu Only (%)', rowValue('further_education_only', 'percentage')],
    ['Both (Count)', rowValue('both')],
    ['Both (%)', rowValue('both', 'percentage')],
    ['Neither recorded (Count)', rowValue('neither')],
    ['Neither recorded (%)', rowValue('neither', 'percentage')],
  ];
  return <div className="crc-table-wrap"><table className="crc-table"><thead><tr><th>Metric</th>{years.map(year => <th key={year}>{year}</th>)}</tr></thead><tbody>{rows.map(([label, values]) => <tr key={label}><th>{label}</th>{values.map((value, index) => <td key={`${label}-${years[index]}`}>{label.endsWith('(%)') ? fmtPct(value) : value}</td>)}</tr>)}</tbody></table></div>;
}

function EventEditor({ event, onClose, onSave, busy }) {
  const [title, setTitle] = useState(event?.title || '');
  const [eventDate, setEventDate] = useState(event?.event_date || '');
  const [location, setLocation] = useState(event?.location || '');
  const [description, setDescription] = useState(event?.description || '');
  const [photo, setPhoto] = useState(null);
  const [clearPhoto, setClearPhoto] = useState(false);
  const submit = (e) => {
    e.preventDefault();
    const form = new FormData();
    form.append('title', title);
    form.append('event_date', eventDate);
    form.append('location', location);
    form.append('description', description);
    if (photo) form.append('photo', photo);
    if (clearPhoto) form.append('clear_photo', '1');
    if (event?.id) form.append('id', event.id);
    onSave(form);
  };
  return <div className="crc-modal-backdrop" onMouseDown={e => e.target === e.currentTarget && onClose()}>
    <div className="crc-modal">
      <div className="crc-modal-head"><h3>{event?.id ? 'Edit alumni event' : 'Add alumni event'}</h3><button type="button" onClick={onClose}>×</button></div>
      <form onSubmit={submit} className="crc-form-grid">
        <label>Title<input required value={title} onChange={e => setTitle(e.target.value)} /></label>
        <label>Date<input required type="date" value={eventDate} onChange={e => setEventDate(e.target.value)} /></label>
        <label>Location<input value={location} onChange={e => setLocation(e.target.value)} /></label>
        <label className="crc-form-wide">Description<textarea rows={3} value={description} onChange={e => setDescription(e.target.value)} /></label>
        <label className="crc-form-wide">Photo<input type="file" accept="image/*" onChange={e => setPhoto(e.target.files?.[0] || null)} /></label>
        {event?.photo_url && <label className="crc-inline-check"><input type="checkbox" checked={clearPhoto} onChange={e => setClearPhoto(e.target.checked)} /> Remove current photo</label>}
        <div className="crc-modal-actions"><button type="button" onClick={onClose}>Cancel</button><button type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save event'}</button></div>
      </form>
    </div>
  </div>;
}

// ASYV_CRC_EVENTS_SEPARATE_TAB_V1
export default function CRCAlumniDashboard({ token, mode = "analytics" }) {
  const eventsOnly = mode === "events";
  const [canEditEvents, setCanEditEvents] = useState(false);
  const [eventsLoading, setEventsLoading] = useState(true);
  const [data, setData] = useState(null);
  const [events, setEvents] = useState([]);
  const [years, setYears] = useState([]);
  const [gender, setGender] = useState('all');
  const [showTable, setShowTable] = useState(false);
  const [eventView, setEventView] = useState('calendar');
  const [editor, setEditor] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [eventError, setEventError] = useState('');
  const [grades, setGrades] = useState([]);
  const query = useMemo(() => {
    const params = new URLSearchParams();
    if (years.length) params.set('years', years.join(','));
    if (grades.length) params.set('grades', grades.join(','));
    if (gender && gender !== 'all') params.set('gender', gender);
    return params.toString();
  }, [years, gender, grades]);

  const loadAnalytics = async () => {
    setError('');
    try {
      const response = await api(`program-performance/crc-alumni-dashboard/${query ? `?${query}` : ''}`, { token });
      setData(response);
    } catch (e) { setError(e.message); }
  };
  const loadEvents = async () => {
    setEventError('');
    setEventsLoading(true);
    setCanEditEvents(false);
    try {
      const response = await api('program-performance/crc-alumni-events/', { token });
      setEvents(response.results || []);
      setCanEditEvents(response.can_edit === true);
    } catch (e) { setEventError(e.message); }
    finally { setEventsLoading(false); }
  };

  useEffect(() => { if (token && !eventsOnly) loadAnalytics(); }, [token, query, eventsOnly]);
  useEffect(() => { if (token && eventsOnly) loadEvents(); }, [token, eventsOnly]);

  const saveEvent = async (form) => {
    setBusy(true);
    setEventError('');
    try {
      const existing = form.get('id');
      await api('program-performance/crc-alumni-events/', { token, method: existing ? 'PATCH' : 'POST', body: form });
      setEditor(null);
      await loadEvents();
    } catch (e) { setEventError(e.message); }
    finally { setBusy(false); }
  };
  const removeEvent = async (event) => {
    if (!window.confirm(`Delete "${event.title}"?`)) return;
    setBusy(true);
    setEventError('');
    try {
      await api('program-performance/crc-alumni-events/', { token, method: 'DELETE', body: { id: event.id } });
      await loadEvents();
    } catch (e) { setEventError(e.message); }
    finally { setBusy(false); }
  };

  const groupedEvents = useMemo(() => {
    const groups = {};
    for (const item of events) {
      const key = item.event_month || 'Events';
      groups[key] = groups[key] || [];
      groups[key].push(item);
    }
    return Object.entries(groups);
  }, [events]);

  return <div className="crc-dashboard-root">
    {!eventsOnly && <>
    <div className="crc-filters">
      <fieldset className="crc-filter-group"><legend>Grade / Cohort</legend>
        <div className="crc-filter-options"><button type="button" aria-pressed={!grades.length} onClick={()=>setGrades([])}>All grades</button>
          {(data?.available_grades || []).map(g=><button type="button" key={g.id} aria-pressed={grades.includes(g.id)} onClick={()=>setGrades(v=>v.includes(g.id)?v.filter(x=>x!==g.id):[...v,g.id])}>{g.name}</button>)}
        </div>
      </fieldset>
      <fieldset className="crc-filter-group"><legend>Graduation year</legend>
        <div className="crc-filter-options"><button type="button" aria-pressed={!years.length} onClick={()=>setYears([])}>All years</button>
          {(data?.available_years || []).map(y=><button type="button" key={y} aria-pressed={years.includes(y)} onClick={()=>setYears(v=>v.includes(y)?v.filter(x=>x!==y):[...v,y])}>{y}</button>)}
        </div>
      </fieldset>
      <label>Filter by Gender
        <select value={gender} onChange={e => setGender(e.target.value)}>{GENDER_OPTIONS.map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select>
      </label>
    </div>
    {error && <p className="crc-error" role="alert">{error}</p>}
    {!data && !error && <p>Loading CRC alumni dashboard…</p>}
    {data && <>
      <p className="crc-muted">Living graduates only. Employment includes current recorded jobs, self-employment and internships. Missing records do not prove unemployment. Unknown graduation year: {data.summary.unknown_graduation_year ?? 0}.</p>
      <div className="crc-summary-grid">
        <article className="crc-summary-card"><h4>Total Living Alumni</h4><div className="crc-summary-value">{data.summary.total_alumni??0}</div></article>
        <article className="crc-summary-card"><h4>Current employment / internship</h4><div className="crc-summary-value">{data.summary.employed??0}</div><p>{fmtPct(data.summary.employed_percentage)}</p></article>
        <article className="crc-summary-card"><h4>Further Education</h4><div className="crc-summary-value">{data.summary.further_education??0}</div><p>{fmtPct(data.summary.further_education_percentage)}</p></article>
      </div>

      <section className="crc-card crc-trends-card">
        <div className="crc-section-head"><div><h3>Alumni Outcomes Trends</h3><p className="crc-muted">Outcome distribution by graduation year for the selected alumni group.</p></div><button type="button" onClick={() => setShowTable(v => !v)}>{showTable ? 'Show Chart' : 'Show Data Table'}</button></div>
        <div className="crc-trend-legend">{[['employment_only', 'Employment Only (%)'], ['further_education_only', 'Further Edu Only (%)'], ['both', 'Both (%)'], ['neither', 'Neither recorded (%)']].map(([key, label]) => <span key={key}><i style={{ background: STATUS_COLORS[key] }} />{label}</span>)}</div>
        {showTable ? <TrendTable trends={data.trends} /> : <TrendChart trends={data.trends} />}
      </section>

      <div className="crc-detail-grid">
        <SimplePieChart title="Employment Status Distribution" description="Distribution of the current recorded employment type for employed alumni." items={data.distributions.employment_types} colors={EMPLOYMENT_COLORS} />
        <SimplePieChart title="Degree Level Distribution" description="Distribution of education levels for alumni with recorded further education." items={data.distributions.degree_levels} colors={EDUCATION_COLORS} />
        <CountryChips items={data.distributions.countries} />
        <RankList title="Areas of Study" description="Most common recorded study programs among alumni in further education." items={data.distributions.areas_of_study} formatter={(item) => item.count} />
        <RankList title="Industry Distribution" description="Industries or work sectors represented in the current employment records." items={data.distributions.industries} formatter={(item) => item.count} />
        <RankList title="Top 10 Employers" description="Employers with the highest number of recorded alumni." items={data.distributions.top_employers} formatter={(item) => `${item.count} alumni`} />
      </div>

    </>}
    </>}
    {eventsOnly && <section className="crc-events-section">
        <div className="crc-section-head">
          <div><h3>CRC Alumni Events & Photos</h3><p className="crc-muted">Showcase alumni engagement activities from Career Resource Centre events.</p></div>
          <div className="crc-section-actions">
            <button type="button" className={eventView === 'calendar' ? 'active' : ''} onClick={() => setEventView('calendar')}>Calendar</button>
            <button type="button" className={eventView === 'photos' ? 'active' : ''} onClick={() => setEventView('photos')}>Photos</button>
            {canEditEvents && <button type="button" onClick={() => setEditor({})}>Add Event</button>}
          </div>
        </div>
        {eventError && <p className="crc-error" role="alert">{eventError}</p>}
        {eventsLoading ? <p role="status">Loading alumni events…</p> : !eventError && (eventView === 'calendar' ? <div className="crc-calendar-groups">{groupedEvents.length ? groupedEvents.map(([month, items]) => <div key={month} className="crc-card"><h4>{month}</h4><div className="crc-calendar-list">{items.map(item => <article key={item.id} className="crc-calendar-item"><div><strong>{item.title}</strong><p>{item.event_date}</p><p>{item.location || 'Location not recorded'}</p></div><div className="crc-calendar-actions">{canEditEvents && <><button type="button" onClick={() => setEditor(item)}>Edit</button><button type="button" onClick={() => removeEvent(item)} disabled={busy}>Delete</button></>}</div></article>)}</div></div>) : <p className="crc-muted">No alumni events have been added yet.</p>}</div>
        : <div className="crc-photo-grid">{events.length ? events.map(item => <article key={item.id} className="crc-photo-card"><div className="crc-photo-frame">{item.photo_url ? <img src={item.photo_url} alt={item.title} /> : <div className="crc-photo-placeholder">No photo</div>}</div><div className="crc-photo-body"><h4>{item.title}</h4><p>{item.event_date}</p><p>{item.location || 'Location not recorded'}</p><div className="crc-photo-actions">{canEditEvents && <><button type="button" onClick={() => setEditor(item)}>Edit</button><button type="button" onClick={() => removeEvent(item)} disabled={busy}>Delete</button></>}</div></div></article>) : <p className="crc-muted">No alumni event photos have been added yet.</p>}</div>)}
      </section>}
    {eventsOnly && canEditEvents && editor && <EventEditor event={editor.id ? editor : null} onClose={() => setEditor(null)} onSave={saveEvent} busy={busy} />}
  </div>;
}
