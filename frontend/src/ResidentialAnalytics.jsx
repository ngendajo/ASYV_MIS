import React, { useEffect, useMemo, useState } from 'react';
import { api } from './api';
import './ResidentialAnalytics.css';

const AREAS = [
  ['attendance', 'Family Attendance'],
  ['wellbeing', 'Student Wellbeing & Support'],
  ['engagement', 'Family & Guardian Engagement'],
  ['dna', 'Behavioural Support & DNA'],
  ['home', 'Residential Care & Home Routines'],
  ['tbri', 'TBRI Implementation'],
];
const ISO = /^\d{4}-\d{2}-\d{2}$/;
function plusDays(date, days) {
  if (!ISO.test(date || '')) return '';
  const d = new Date(date + 'T12:00:00Z');
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}
function nice(value) { return value == null || !Number.isFinite(Number(value)) ? '—' : Number(value).toLocaleString(undefined,{maximumFractionDigits:1}); }
function pct(value) { return value == null || !Number.isFinite(Number(value)) ? '—' : `${nice(value)}%`; }

export default function ResidentialAnalytics({ token, trends = [], indicators = [], start, end }) {
  const [focus, setFocus] = useState('attendance');
  const [weekly, setWeekly] = useState({});
  const [current, setCurrent] = useState(null);
  const [error, setError] = useState('');
  const weeks = useMemo(() => [...new Set(trends.map(t => t.week).filter(w => ISO.test(w || '')))], [trends]);
  const familyAttendance = indicators.find(i => i.key === 'family_attendance');
  useEffect(() => {
    let live = true;
    setCurrent(null);
    if (!ISO.test(start || '') || !ISO.test(end || '')) return undefined;
    api(`residential-care/summary/?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`, { token })
      .then(x => {if(live){setCurrent(x);setError('');}})
      .catch(e => {if(live)setError(e.message || 'Residential summary unavailable');});
    return () => {live = false;};
  }, [token, start, end]);
  useEffect(() => {
    let live = true;
    setWeekly({});
    if (!weeks.length) return undefined;
    Promise.all(weeks.map(async week => {
      try {
        const result = await api(`residential-care/summary/?start=${week}&end=${plusDays(week, 6)}`, {token});
        return [week, result];
      } catch (e) {return [week, { error: e.message || 'Unavailable' }];}
    })).then(rows => {if(live)setWeekly(Object.fromEntries(rows));});
    return () => {live = false;};
  }, [token, weeks]);
  const trendPoints = trends.map(t => {
    if (focus === 'attendance') return {week:t.week, value:t.values?.family_attendance ?? null};
    const rec = weekly[t.week];
    const found = rec?.by_area?.find(a=>a.key===focus);
    return {week:t.week, value:found?.count ?? null, error:rec?.error};
  });
  const valid = trendPoints.filter(p=>p.value != null && Number.isFinite(Number(p.value)));
  const max = Math.max(focus==='attendance'?100:1, ...valid.map(p=>Number(p.value)));
  const width = 640, height = 232, left = 43, right = 15, top = 15, bottom = 38;
  const px = i => left + i * (width-left-right)/Math.max(1,trendPoints.length-1);
  const py = v => top + (max-Number(v))*(height-top-bottom)/max;
  const path = trendPoints.map((p,i)=>p.value==null?null:{i,p}).filter(Boolean);
  const chartSeries = path.map((v,j)=>`${j?'L':'M'}${px(v.i).toFixed(1)},${py(v.p.value).toFixed(1)}`).join(' ');
  const areaDetails = current?.area_details || [];
  const indicatorsWithValues = AREAS.map(([key,label])=>{
    if (key === 'attendance') return {key,label,value:familyAttendance?.value,unit:'%',target:familyAttendance?.target??95,progress:familyAttendance?.value==null?null:Math.min(100,Number(familyAttendance.value)/Math.max(1,Number(familyAttendance.target??95))*100),note:'Existing Family Attendance records'};
    const a = areaDetails.find(x=>x.key===key);
    return {key,label,value:a?.count,unit:'activities',target:a?.target,progress:a?.progress,note:a?.target_note || 'No reporting data available'};
  });
  const focusLabel = AREAS.find(a=>a[0]===focus)?.[1] || focus;
  return <section className="rc-analytics" aria-label="Residential Care performance analytics">
    <div className="rc-analytics-heading"><h3>Parental Wholeness — Performance Analytics</h3><small>Family Attendance plus five Residential Care reporting areas</small></div>
    {error && <p role="alert">{error}</p>}
    <div className="rc-analytics-panels">
      <section className="rc-analytics-panel">
        <div className="rc-analytics-row"><h4>Weekly trend across the selected term</h4><select aria-label="Residential trend indicator" value={focus} onChange={e=>setFocus(e.target.value)}>{AREAS.map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></div>
        <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${focusLabel} weekly trend`} className="rc-trend-svg">
          {[0,.25,.5,.75,1].map(f=><g key={f}><line x1={left} x2={width-right} y1={py(f*max)} y2={py(f*max)} stroke="#e6ded1"/><text x={left-7} y={py(f*max)+4} textAnchor="end" fontSize="11" fill="#70665b">{nice(f*max)}</text></g>)}
          {chartSeries&&<path d={chartSeries} fill="none" stroke="#39856a" strokeWidth="3" strokeLinejoin="round"/>}
          {trendPoints.map((p,i)=><g key={`${p.week}-${i}`}>
            {p.value!=null&&<circle cx={px(i)} cy={py(p.value)} r="5" fill="#39856a" tabIndex="0" role="img" aria-label={`${p.week}: ${p.value}${focus==='attendance'?'%':' activities'}`}><title>{`${focusLabel}\nWeek starting ${p.week}\n${nice(p.value)}${focus==='attendance'?'%':' activities'}`}</title></circle>}
            <text x={px(i)} y={height-12} textAnchor="middle" fontSize="10" fill="#70665b">{p.week?.slice(5)||''}</text>
          </g>)}
        </svg>
        <p className="rc-analytics-note">{!valid.length?'No chart data available for this indicator in the selected term.':'Hover or focus on a point to see the reporting week and value.'}</p>
      </section>
      <section className="rc-analytics-panel">
        <h4>Target achievement this reporting period</h4>
        <div className="rc-analytics-targets">{indicatorsWithValues.map(a=><div className="rc-analytics-target" key={a.key} title={a.note}>
          <div className="rc-analytics-row"><strong>{a.label}</strong><span>{a.value==null?'—':`${nice(a.value)}${a.unit==='%'?'%':''}`}</span></div>
          <div className="rc-analytics-meter"><div style={{width:`${a.progress==null?0:Math.max(0,Math.min(100,a.progress))}%`}}/></div>
          <small>{a.target==null?'No measurable target in this period':`Target: ${nice(a.target)}${a.key==='attendance'?'%':''} · Progress: ${pct(a.progress)}`}</small>
        </div>)}</div>
        <p className="rc-analytics-note">Activity counts and target-progress percentages are different measures. Targets without a measurable denominator are not reported as achieved.</p>
      </section>
    </div>
  </section>;
}
