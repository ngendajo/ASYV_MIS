import {useEffect, useState} from 'react';
import {RefreshCw} from 'lucide-react';
import {api} from './api';
import './VisitStatistics.css';

const dateLabel = day => new Date(day+'T12:00:00').toLocaleDateString('en-GB',{day:'numeric',month:'short'});

export default function VisitStatistics({token}) {
  const [span,setSpan] = useState(30);
  const [version,setVersion] = useState(0);
  const [report,setReport] = useState(null);
  const [error,setError] = useState('');
  useEffect(()=>{
    let live=true;
    setReport(null);
    setError('');
    api('visits/statistics/?days='+span,{token})
      .then(value=>{if(live) setReport(value)})
      .catch(e=>{if(live) setError(e.message)});
    return ()=>{live=false};
  },[token,span,version]);
  const days=report?.days || [];
  const peak=Math.max(1,...days.map(d=>d.visitors));
  const global=report?.loads!==undefined;
  return <section className="visit-stats">
    <header>
      <div><p className="section-overline">{report?.school || (global?'All schools':'Activity')}</p>
        <h1>Website Statistics</h1></div>
      <div className="visit-controls">
        <select aria-label="Reporting period" value={span} onChange={e=>setSpan(Number(e.target.value))}>
          {[7,30,90].map(n=><option key={n} value={n}>Last {n} days</option>)}
        </select>
        <button className="button outline" onClick={()=>setVersion(v=>v+1)}><RefreshCw size={16}/>Refresh</button>
      </div>
    </header>
    {error?<p role="alert">{error}</p>:!report?<p role="status">Loading visits…</p>:<>
      <div className="visit-totals">
        {[['Unique visitors',report.unique],['Returning visitors',report.returning],
          ['Visitors today',days.at(-1).visitors],...(global?[['Website loads',report.loads]]:[])].map(([label,n])=>
          <article key={label}><span>{label}</span><strong>{n.toLocaleString()}</strong></article>)}
      </div>
      <article>
        <h2>Daily signed-in visitors</h2>
        <p>Each account counts once per day. Returning visitors were active on at least two days in this period.</p>
        <div className="visit-bars" aria-hidden="true">
          {days.map(d=><div key={d.day} title={dateLabel(d.day)+' · '+d.visitors+' visitors'}
            style={{height:Math.max(1,d.visitors*100/peak)+'%',opacity:d.visitors?1:0.18}}/>)}
        </div>
        <div className="visit-axis"><span>{dateLabel(days[0].day)}</span><span>{dateLabel(days.at(-1).day)}</span></div>
      </article>
      <article>
        <h2>Daily breakdown</h2>
        <p>Dates use Kigali time. Tracking starts when this feature goes live.
          {global && ' Website loads include public visits and refreshes, so one person can generate several loads.'}</p>
        <div className="visit-scroll"><table>
          <thead><tr><th>Date</th><th>Signed-in visitors</th>{global&&<th>Website loads</th>}</tr></thead>
          <tbody>{[...days].reverse().map(d=><tr key={d.day}><td>{d.day}</td><td>{d.visitors}</td>{global&&<td>{d.loads}</td>}</tr>)}</tbody>
        </table></div>
      </article>
    </>}
  </section>;
}
