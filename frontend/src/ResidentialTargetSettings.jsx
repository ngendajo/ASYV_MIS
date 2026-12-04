import BatchTable from './BatchTable';
// ASYV_RESIDENTIAL_EDITABLE_TARGETS_V1
import React, {useEffect, useState} from 'react';
import {api} from './api';

export default function ResidentialTargetSettings({token, onSaved}) {
  const [rows,setRows]=useState([]);
  const [values,setValues]=useState({});
  const [canEdit,setCanEdit]=useState(false);
  const [busy,setBusy]=useState('');
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const load=()=>api('residential-care/targets/', {token}).then(result=>{
    setRows(result.results||[]);setCanEdit(!!result.can_edit);
    setValues(Object.fromEntries((result.results||[]).map(r=>[r.area,String(r.target)])));
  });
  useEffect(()=>{let live=true;api('residential-care/targets/', {token}).then(d=>{
    if(!live)return;setRows(d.results||[]);setCanEdit(!!d.can_edit);
    setValues(Object.fromEntries((d.results||[]).map(r=>[r.area,String(r.target)])));
  }).catch(e=>{if(live)setError(e.message||'Could not load Residential Care targets')});
    return()=>{live=false};},[token]);
  const save=async row=>{
    setBusy(row.area);setError('');setNotice('');
    try {
      const number=Number(values[row.area]);
      if(!Number.isFinite(number)||number<=0||number>row.maximum)throw new Error(`Target must be between 0 and ${row.maximum}.`);
      await api('residential-care/targets/',{token,method:'POST',body:{area:row.area,target:number}});
      await load();setNotice(`${row.label} target saved.`);onSaved?.();
    }catch(e){setError(e.message||'Unable to save target')}finally{setBusy('')}
  };
  return <section className="perf-card" aria-label="Residential Care targets">
    <h3>Parental Wholeness / Residential Care targets</h3>
    <p className="perf-muted">These targets feed the Residential Care cards, trend analytics and progress calculations. Family Attendance (95%) remains in the existing KPI target editor above.</p>
    {error&&<p className="perf-error" role="alert">{error}</p>}
    {notice&&<p className="perf-success" role="status">{notice}</p>}
    <div className="perf-scroll"><BatchTable className="perf-table" style={{width:'100%'}}>
      <thead><tr><th>Reporting area</th><th>Measure</th><th>Target</th><th>Action</th></tr></thead>
      <tbody>{rows.map(row=><tr key={row.area}>
        <td><strong>{row.label}</strong></td><td>{row.metric}<div className="perf-muted">{row.unit}</div></td>
        <td><input aria-label={`Target for ${row.label}`} type="number" min="0.01" max={row.maximum} step="0.01" style={{minWidth:100,maxWidth:150,width:'100%'}} disabled={!canEdit} value={values[row.area]??''} onChange={e=>setValues(v=>({...v,[row.area]:e.target.value}))}/></td>
        <td>{canEdit?<button type="button" className="perf-primary" disabled={Boolean(busy)} onClick={()=>save(row)}>{busy===row.area?'Saving…':'Save target'}</button>:<span className="perf-muted">View only</span>}</td>
      </tr>)}{!rows.length&&!error&&<tr><td colSpan={4}>Loading Residential Care targets…</td></tr>}</tbody>
    </BatchTable></div>
    <p className="perf-muted">Follow-up targets measure completion among actions due in the period, not whether completion was on time. For weeks without any due follow-ups, progress remains unavailable.</p>
  </section>;
}
