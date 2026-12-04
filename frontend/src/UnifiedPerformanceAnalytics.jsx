import React, { useEffect, useMemo, useState } from 'react';
import { api } from './api';
import './UnifiedPerformanceAnalytics.css';

// The five new Residential Care indicators are added to the existing API KPIs.
// Family Attendance stays in the original KPI list: never add it twice.
const RESIDENTIAL = [
  ['wellbeing', 'Student Wellbeing & Support'],
  ['engagement', 'Family & Guardian Engagement'],
  ['dna', 'Behavioural Support & DNA'],
  ['home', 'Residential Care & Home Routines'],
  ['tbri', 'TBRI Implementation'],
];
const RESIDENTIAL_SCOPES = new Set(['overview', 'student_life_supervision', 'student_support']);
const ISO = /^\d{4}-\d{2}-\d{2}$/;
function endOfWeek(iso) {
  if (!ISO.test(iso || '')) return '';
  const day = new Date(`${iso}T12:00:00Z`);
  day.setUTCDate(day.getUTCDate() + 6);
  return day.toISOString().slice(0, 10);
}
function numberText(value, suffix = '') {
  return value == null || !Number.isFinite(Number(value))
    ? `0${suffix}`
    : `${Number(value).toLocaleString(undefined, { maximumFractionDigits: 1 })}${suffix}`;
}
function barPercent(value, target, direction = 'min') {
  if (value == null || target == null || Number(target) <= 0) return null;
  const ratio = direction === 'max'
    ? (Number(value) === 0 ? 1 : Number(target) / Number(value))
    : Number(value) / Number(target);
  return Math.max(0, Math.min(100, ratio * 100));
}

export default function UnifiedPerformanceAnalytics({
  token, department = 'overview', trends = [], indicators = [], start, end,
}) {
  const includeResidential = RESIDENTIAL_SCOPES.has(department);
  const [chosen, setChosen] = useState('');
  const [currentResidential, setCurrentResidential] = useState(null);
  const [weeklyResidential, setWeeklyResidential] = useState({});
  const [error, setError] = useState('');

  // Existing KPI list is already filtered by the backend for the user's role.
  // Add five Residential Care indicators only on authorized dashboard scopes.
  const options = useMemo(() => {
    const general = indicators.map(k => ({
      key: k.key, label: k.label, department: k.department,
      value: k.value, target: k.target, direction: k.direction,
      unit: k.unit || '', type: 'general',
    }));
    if (!includeResidential) return general;
    const keys = new Set(general.map(k => k.key));
    return [...general, ...RESIDENTIAL.filter(([key]) => !keys.has(`residential_${key}`))
      .map(([key, label]) => ({key: `residential_${key}`, label,
        department: 'student_support', type: 'residential', area: key}))];
  }, [indicators, includeResidential]);

  useEffect(() => {
    setChosen(prev => options.some(x => x.key === prev) ? prev : (options[0]?.key || ''));
  }, [options]);

  const weeks = useMemo(() => [...new Set(trends.map(t => t.week).filter(w => ISO.test(w || '')))], [trends]);
  useEffect(() => {
    let live = true;
    setCurrentResidential(null);
    setError('');
    if (!includeResidential || !ISO.test(start || '') || !ISO.test(end || '')) return () => {live = false;};
    api(`residential-care/summary/?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`, {token})
      .then(result => {if (live) setCurrentResidential(result);})
      .catch(e => {if (live) setError(e.message || 'Residential Care summary unavailable');});
    return () => {live = false;};
  }, [token, start, end, includeResidential]);

  useEffect(() => {
    let live = true;
    setWeeklyResidential({});
    if (!includeResidential || weeks.length === 0) return () => {live = false;};
    Promise.all(weeks.map(async week => {
      try {
        const response = await api(`residential-care/summary/?start=${week}&end=${endOfWeek(week)}`, {token});
        return [week, response];
      } catch (e) {
        return [week, {error: e.message || 'Unavailable'}];
      }
    })).then(items => {if (live) setWeeklyResidential(Object.fromEntries(items));});
    return () => {live = false;};
  }, [token, includeResidential, weeks]);

  const selected = options.find(x => x.key === chosen) || options[0];
  const points = trends.map(t => {
    if (!selected) return {week: t.week, value: null};
    if (selected.type === 'general') return {week:t.week, value:t.values?.[selected.key] ?? 0};
    const summary = weeklyResidential[t.week];
    return {week:t.week, value:summary && !summary.error ? (summary.by_area?.find(a => a.key === selected.area)?.count ?? 0) : null};
  });
  const numeric = points.filter(p => p.value != null && Number.isFinite(Number(p.value)));
  const validMax = numeric.length ? Math.max(...numeric.map(p => Number(p.value))) : 0;
  const percentMetric = selected?.type === 'general' && selected.unit === '%';
  const max = percentMetric ? 100 : Math.max(1, validMax * 1.15);
  const W=680, H=260, L=45, R=17, T=18, B=42;
  const px = idx => L + idx * (W-L-R) / Math.max(1, points.length-1);
  const py = value => T + (max-Number(value)) * (H-T-B) / max;
  // Separate path runs so missing weeks don't create misleading connecting lines.
  const runs = [];
  let run = [];
  points.forEach((p, i) => {
    if (p.value == null || !Number.isFinite(Number(p.value))) {
      if (run.length) runs.push(run);
      run=[];
    } else run.push({p, i});
  });
  if (run.length) runs.push(run);

  const residentialDetails = currentResidential?.area_details || [];
  const targetRows = options.map(k => {
    if (k.type === 'general') return {
      ...k, progress:barPercent(k.value, k.target, k.direction),
      text:k.target == null ? 'Target not configured' : `Target ${k.direction === 'max' ? '≤' : '≥'} ${numberText(k.target, k.unit)}`,
    };
    const item = residentialDetails.find(d => d.key === k.area);
    return {...k, value:item?.count ?? currentResidential?.by_area?.find(a => a.key === k.area)?.count ?? null,
      target:item?.target ?? null,
      progress:item?.progress ?? null,
      text:item?.target_note || (item?.target == null ? 'Target not measurable this period' : `Target: ${numberText(item.target, item.target_unit || '')}`),
      unit:' activities'};
  });

  return <section className="asyv-unified-analytics" aria-label="Performance analytics">
    <div className="asyv-unified-panels">
      <section className="asyv-unified-panel">
        <div className="asyv-unified-heading">
          <h3>Weekly trend across the selected term</h3>
          <label className="asyv-unified-selector">
            <span className="sr-only">Choose performance indicator</span>
            <select value={selected?.key || ''} onChange={e => setChosen(e.target.value)} aria-label="Indicator for trend">
              {options.map(o => <option key={o.key} value={o.key}>{o.label}</option>)}
            </select>
          </label>
        </div>
        {error && <p role="alert" className="asyv-unified-error">{error}</p>}
        {selected && <svg className="asyv-unified-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${selected.label} weekly trend`}>
          {[0,.25,.5,.75,1].map(f => <g key={f}>
            <line x1={L} x2={W-R} y1={py(f*max)} y2={py(f*max)} stroke="#e7dfd3"/>
            <text x={L-7} y={py(f*max)+4} textAnchor="end" fontSize="11" fill="#766c61">{numberText(f*max)}</text>
          </g>)}
          {runs.map((series, i) => <path key={i} d={series.map((x,j)=>`${j?'L':'M'}${px(x.i)},${py(x.p.value)}`).join(' ')} fill="none" stroke="#41805a" strokeWidth="3"/>)}
          {points.map((p,i) => <g key={`${p.week}-${i}`}>
            {p.value != null && <circle cx={px(i)} cy={py(p.value)} r="5" fill="#41805a" tabIndex="0" role="img" aria-label={`${selected.label}, week ${p.week}: ${numberText(p.value, percentMetric?'%':'')}`} data-chart-tooltip={`${selected.label}: ${numberText(p.value, percentMetric?'%':'')} · Week ${p.week}`}>
              <title>{`${selected.label}\nWeek starting ${p.week}\n${numberText(p.value, percentMetric?'%':'')}`}</title>
            </circle>}
            <text x={px(i)} y={H-12} textAnchor="middle" fontSize="10" fill="#766c61">{p.week?.slice(5) || ''}</text>
          </g>)}
        </svg>}
        <p className="asyv-unified-note">{numeric.length ? 'Hover or focus on a point for the week and recorded value.' : 'No reported trend values are available for this indicator.'}</p>
      </section>
      <section className="asyv-unified-panel">
        <h3>Target achievement this reporting period</h3>
        <div className="asyv-unified-targets">
          {targetRows.map(row => <div key={row.key} className="asyv-unified-target" title={row.text}>
            <div className="asyv-unified-target-head">
              <span>{row.label}</span><strong>{numberText(row.value, row.type === 'general' ? row.unit : '')}</strong>
            </div>
            <div className="asyv-unified-meter" role="progressbar" aria-label={row.label}
              aria-valuemin={0} aria-valuemax={100} aria-valuenow={row.progress == null ? undefined : Math.round(row.progress)}>
              <div style={{width:`${row.progress == null ? 0 : Math.max(0, Math.min(100, row.progress))}%`}}/>
            </div>
            <small>{row.text}{row.progress == null ? ' · Progress unavailable' : ` · Progress ${numberText(row.progress, '%')}`}</small>
          </div>)}
        </div>
      </section>
    </div>
  </section>;
}
