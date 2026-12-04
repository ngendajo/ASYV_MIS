import BatchTable from './BatchTable';
import React, { useState } from 'react';
import './StaffBulkIssue.css';

const blank = () => ({ key: `${Date.now()}-${Math.random()}`, isbn: '', quantity: 1, book: null, loading: false, error: '' });
const errorText = (e) => e?.message || 'Request failed.';

/** Embedded modal. Parent has already verified this borrower as an eligible staff user. */
export default function StaffBulkIssue({api, borrower, onClose, onIssued}) {
  const [rows, setRows] = useState([blank()]);
  const [helpers, setHelpers] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const update = (key, patch) => setRows(old => old.map(r => r.key === key ? {...r, ...patch} : r));
  const check = async (row) => {
    const isbn = row.isbn.trim();
    if (!isbn) return update(row.key,{error:'Enter an ISBN.'});
    update(row.key,{loading:true,error:'',book:null});
    try {
      const book = await api('library/isbn/?'+new URLSearchParams({isbn}));
      setRows(old => old.map(r => r.key === row.key ? {...r,loading:false,book: r.isbn.trim()===isbn ? book : null} : r));
    } catch(e) { update(row.key,{loading:false,error:errorText(e),book:null}); }
  };
  const submit = async e => {
    e.preventDefault(); setError('');
    const items = rows.map(r=>({isbn:r.isbn.trim(),quantity:Number(r.quantity)}));
    if (rows.some(r=>!r.isbn.trim()||!r.book||r.book.isbn.toLowerCase()!==r.isbn.trim().toLowerCase())) {
      setError('Check every ISBN before issuing.');return;
    }
    const counts = {};
    for (const r of rows) {
      const key = r.book.isbn.toLowerCase();
      counts[key] = (counts[key]||0) + Number(r.quantity);
      if(!Number.isInteger(Number(r.quantity))||Number(r.quantity)<1){setError('All quantities must be positive whole numbers.');return;}
      if(counts[key]>r.book.available_count){setError(`Only ${r.book.available_count} copies available for ${r.book.title}.`);return;}
    }
    if(items.reduce((t,r)=>t+r.quantity,0)>100){setError('Maximum 100 copies per submission.');return;}
    setBusy(true);
    try {
      const data=await api('library/staff-bulk-issue/','POST',{
        borrower_id:borrower.borrower.id,items,
        helper_student_reg_numbers:helpers.split(',').map(s=>s.trim()).filter(Boolean)
      });
      setResult(data);onIssued?.(data);
    }catch(e){setError(errorText(e));}finally{setBusy(false);}
  };
  return <div className="sbi-overlay" onMouseDown={e=>{if(e.target===e.currentTarget && !busy)onClose()}}>
    <section className="sbi-modal" role="dialog" aria-modal="true" aria-label="Issue multiple books to staff">
      <header className="sbi-header"><div><h2>Issue books to staff</h2><p>{borrower.borrower.name} · {borrower.borrower.email}</p></div><button type="button" className="sbi-close" onClick={onClose} disabled={busy}>Close</button></header>
      {result ? <div className="sbi-confirm"><h3>{result.message}</h3><p>Due date: {result.due_date}</p><div className="sbi-scroll"><BatchTable><thead><tr><th>Book</th><th>ISBN</th><th>Library number</th></tr></thead><tbody>{result.loans.map(x=><tr key={x.id}><td>{x.book_name}</td><td>{x.isbn}</td><td>{x.library_number}</td></tr>)}</tbody></BatchTable></div><button onClick={onClose}>Done</button></div>
      : <form onSubmit={submit}>
        <label className="sbi-field">Student helpers (optional; registration numbers separated by commas)<input value={helpers} onChange={e=>setHelpers(e.target.value)} placeholder="2023..., 2023..." disabled={busy}/></label>
        <div className="sbi-row-title"><h3>Book types (ISBN) and quantities</h3><button type="button" onClick={()=>setRows(prev=>prev.length<30?[...prev,blank()]:prev)} disabled={busy||rows.length>=30}>+ Add book type</button></div>
        {rows.map((r,index)=><div className="sbi-bookrow" key={r.key}>
          <div className="sbi-row-controls"><label>ISBN #{index+1}<input value={r.isbn} onChange={e=>update(r.key,{isbn:e.target.value,book:null,error:''})} placeholder="ISBN / ASYV book code" disabled={busy} required/></label><label className="sbi-qty">Quantity<input type="number" min="1" max="100" step="1" value={r.quantity} disabled={busy} onChange={e=>update(r.key,{quantity:e.target.value})} required/></label><button type="button" onClick={()=>check(r)} disabled={busy||r.loading||!r.isbn.trim()}>{r.loading?'Checking…':'Check ISBN'}</button><button type="button" className="sbi-remove" onClick={()=>setRows(prev=>prev.filter(x=>x.key!==r.key))} disabled={busy||rows.length===1} aria-label="Remove book row">×</button></div>
          {r.book&&<p className="sbi-bookinfo"><strong>{r.book.title}</strong> · Available: {r.book.available_count} / {r.book.total_copies}</p>}
          {r.error&&<p className="sbi-error">{r.error}</p>}
        </div>)}
        {error&&<p className="sbi-error" role="alert">{error}</p>}
        <footer className="sbi-footer"><span>Physical copies will be assigned automatically from available library numbers. All-or-nothing transaction.</span><button type="button" className="sbi-secondary" onClick={onClose} disabled={busy}>Cancel</button><button type="submit" disabled={busy||rows.some(r=>!r.book)}>{busy?'Issuing…':`Issue ${rows.reduce((s,r)=>s+(Number(r.quantity)||0),0)} books`}</button></footer>
      </form>}
    </section>
  </div>;
}
