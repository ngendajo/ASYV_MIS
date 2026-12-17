import {watchPageScroll} from './watchPageScroll';
import BatchTable from './BatchTable';
import React, {useState, useEffect, useCallback} from 'react';
import './LibraryCirculation.css';
import StaffBulkIssue from './StaffBulkIssue';

const readError = e => e?.message || 'Request failed';

function CirculationPicker({api, kind, onPick, disabled}) {
  const [term,setTerm]=useState(''), [rows,setRows]=useState([]), [count,setCount]=useState(0), [page,setPage]=useState(1), [loading,setLoading]=useState(false), [error,setError]=useState(''), [closed,setClosed]=useState(false);
  const seq=React.useRef(0), root=React.useRef(null), lock=React.useRef(false);
  const load=useCallback(async (n,append=false)=>{
    if(append&&lock.current)return;
    const ticket=++seq.current; lock.current=true;setLoading(true);setError('');
    try{const data=await api('library/circulation-search/?'+new URLSearchParams({kind,search:term.trim(),page:String(n)}));if(ticket!==seq.current)return;setRows(old=>append?[...old,...data.results.filter(x=>!old.some(y=>y.id===x.id))]:data.results);setCount(data.count);setPage(n)}
    catch(e){if(ticket===seq.current)setError(readError(e))}finally{if(ticket===seq.current){lock.current=false;setLoading(false)}}
  },[api,kind,term]);
  useEffect(()=>{++seq.current;lock.current=false;setRows([]);setCount(0);setPage(1);setLoading(false);setError('');if(closed||!term.trim())return;const t=setTimeout(()=>load(1),250);return()=>{clearTimeout(t);++seq.current;lock.current=false}},[load,term,closed]);
  useEffect(()=>watchPageScroll(root.current,!closed&&!loading&&rows.length<count,()=>load(page+1,true)),[closed,loading,rows.length,count,page,load]);
  const columns=kind==='book'?[['title','Book title'],['isbn','ISBN'],['category','Category'],['author','Author']]:[['name','Names'],['reg_number','Registration no.'],['email','Email'],...(kind==='student'?[['class_name','Class'],['family','Family'],['grade','Grade']]:[['position','Position'],['department','Department']])];
  return <div><div className="lc-inline"><label>{kind==='book'?'Search book title or ISBN':'Search name, registration number or email'}<input disabled={disabled} value={term} onChange={e=>{++seq.current;setRows([]);setCount(0);setClosed(false);setTerm(e.target.value)}} placeholder={kind==='book'?'Enter book title or ISBN':'Enter name, registration number or email'}/></label></div>
    {!closed&&term.trim()&&<div><div className="lfhs-reports-table-scroll asyv-server-scroll" style={{maxHeight:320,overflow:'auto'}} ref={root}><table><thead><tr>{columns.map(([key,label])=><th key={key}>{label}</th>)}<th>Action</th></tr></thead><tbody>{rows.map(row=><tr key={row.id}>{columns.map(([key])=><td key={key}>{row[key]||'—'}</td>)}<td><button type="button" disabled={disabled} onClick={()=>{setClosed(true);onPick(row)}}>Select</button></td></tr>)}</tbody></table></div>{error&&<p className="lc-error">{error}</p>}<p>{loading?'Searching…':`${rows.length} of ${count} matches`}</p>{rows.length<count&&<button type="button" disabled={loading||disabled} onClick={()=>load(page+1,true)}>Load next 30</button>}</div>}
  </div>;
}

export default function LibraryCirculation({api}) {
  const [bulkOpen,setBulkOpen]=useState(false);
  const [kind,setKind]=useState('student');
  const [identifier,setIdentifier]=useState('');
  const [borrower,setBorrower]=useState(null);
  const [isbn,setIsbn]=useState('');
  const [book,setBook]=useState(null);
  const [number,setNumber]=useState('');
  const [helperRegs,setHelperRegs]=useState('');
  const [error,setError]=useState('');
  const [success,setSuccess]=useState('');
  const [busy,setBusy]=useState(false);
  const [mode,setMode]=useState('issue');
  const [search,setSearch]=useState('');
  const [filter,setFilter]=useState('active');
  const [records,setRecords]=useState([]);
  const [page,setPage]=useState(1);
  const [count,setCount]=useState(0);
  const [selected,setSelected]=useState([]);
  const loanScrollSentinel=React.useRef(null);
  const loanScrollRoot=React.useRef(null);
  const pageRequest=React.useRef(0), pageLock=React.useRef(false);
  const reset=()=>{setBorrower(null);setBook(null);setIsbn('');setNumber('');setHelperRegs('');setError('');setSuccess('')};
  const lookup=async(row)=>{
    setIdentifier(kind==='student'?row.reg_number:row.email);setBusy(true);reset();try{
      const data=await api('library/borrower-check/?'+new URLSearchParams({kind,borrower_id:String(row.id)}));
      setBorrower({...data,borrower:{...data.borrower,position:row.position,department:row.department}});
    }catch(e){setError(readError(e))}finally{setBusy(false)}
  };
  const fetchCopies=id=>api('library/isbn/?'+new URLSearchParams({book_id:String(id)}));
  const findBook=async(row)=>{
    setIsbn(row.isbn||'');setBook(null);setNumber('');setError('');setBusy(true);
    try{setBook(await fetchCopies(row.id))}
    catch(e){setError(readError(e))}finally{setBusy(false)}
  };
  const load=useCallback(async(n=1,append=false)=>{
    if(append&&pageLock.current)return;
    const seq=++pageRequest.current;pageLock.current=true;
    if(!append){setRecords([]);setCount(0);setPage(1);if(loanScrollRoot.current)loanScrollRoot.current.scrollTop=0;}
    setBusy(true);setError('');try{
      const data=await api('loans/?'+new URLSearchParams({page:String(n),search,status:filter}));
      if(seq!==pageRequest.current)return;
      setRecords(prev=>append?[...prev,...(data.results||[]).filter(x=>!prev.some(y=>y.id===x.id))]:data.results||[]);
      setCount(data.count??0);setPage(n);
    }catch(e){if(seq===pageRequest.current)setError(readError(e))}finally{if(seq===pageRequest.current){pageLock.current=false;setBusy(false)}}
  },[api,search,filter]);
  useEffect(()=>{if(mode==='returns')load()},[mode,load]);
  useEffect(()=>watchPageScroll(loanScrollRoot.current,mode==='returns'&&!busy&&records.length<count,()=>load(page+1,true)),[mode,busy,records.length,count,page,load]);
  const issue=async(e)=>{
    e.preventDefault();setError('');setSuccess('');setBusy(true);
    try{
      try {
        await api('library/issue/','POST',{kind,borrower_id:borrower.borrower.id,book_id:book.id,library_number:number,helper_student_reg_numbers:kind==='staff'?helperRegs.split(',').map(x=>x.trim()).filter(Boolean):[]});
      } catch (issueError) {
        setNumber('');
        setBook(await fetchCopies(book.id).catch(()=>null));
        throw issueError;
      }
      setSuccess('Book issued successfully.');setBook(null);setNumber('');setIsbn('');
      const fresh=await api('library/borrower-check/?'+new URLSearchParams({kind,borrower_id:String(borrower.borrower.id)}));setBorrower({...fresh,borrower:{...fresh.borrower,position:borrower.borrower.position,department:borrower.borrower.department}});
    }catch(e){setError(readError(e))}finally{setBusy(false)}
  };
  const returnOne=async(row)=>{
    if(!window.confirm(`Return ${row.book_name} (library no. ${row.library_number})?`))return;
    setBusy(true);setError('');try{await api(`loans/${row.id}/return_book/`,'POST',{});setSuccess('Book returned successfully.');await load();setSelected([])}
    catch(e){setError(readError(e))}finally{setBusy(false)}
  };
  const returnSelected=async()=>{
    if(!selected.length)return;
    if(!window.confirm(`Return ${selected.length} selected copies?`))return;
    setBusy(true);setError('');try{
      // Deliberately sequential to avoid failing silently on partial returns.
      for(const id of selected)await api(`loans/${id}/return_book/`,'POST',{});
      setSuccess(`${selected.length} copies returned.`);setSelected([]);await load();
    }catch(e){setError(`Some returns may have completed: ${readError(e)}. Refresh the list.`);await load()}
    finally{setBusy(false)}
  };
  return <section className="lfhs-reports-panel lc-main">
    <div className="lfhs-reports-heading"><div><h2>Library borrowing and returns</h2><p>Search borrower → verify status → search book → select a physical copy</p></div></div>
    <div className="lc-tabs"><button className={mode==='issue'?'active':''} onClick={()=>{setMode('issue');setError('');setSuccess('')}}>Issue books</button><button className={mode==='returns'?'active':''} onClick={()=>{setMode('returns');setError('');setSuccess('')}}>Borrowed books / returns</button></div>
    {error&&<p className="lc-error" role="alert">{error}</p>}{success&&<p className="lc-success" role="status">{success}</p>}
    {mode==='issue'?<>
      <h3>1. Identify the borrower</h3>
      <div className="lc-tabs"><button className={kind==='student'?'active':''} onClick={()=>{setKind('student');setIdentifier('');reset()}}>Student</button><button className={kind==='staff'?'active':''} onClick={()=>{setKind('staff');setIdentifier('');reset()}}>Staff</button></div>
      <CirculationPicker key={kind} api={api} kind={kind} onPick={lookup} disabled={busy}/>
      {borrower&&<div className="lc-card"><h3>{borrower.borrower.name}</h3><div className="lc-detail"><span>Reg. no.: <strong>{borrower.borrower.reg_number}</strong></span><span>Email: <strong>{borrower.borrower.email}</strong></span>{kind==='staff'&&<><span>Position: <strong>{borrower.borrower.position||'—'}</strong></span><span>Department: <strong>{borrower.borrower.department||'—'}</strong></span></>}{kind==='student'&&<><span>Grade: <strong>{borrower.borrower.grade||'—'}</strong></span><span>Family: <strong>{borrower.borrower.family||'—'}</strong></span><span>Class (latest record): <strong>{borrower.borrower.class_name||'No class recorded'}</strong></span></>}</div>
        <h4>Current borrowed books: {borrower.active_count}{kind==='student'?' / 3':''}</h4>
        {borrower.active_loans.length?<div className="lfhs-reports-table-scroll"><BatchTable><thead><tr><th>Book</th><th>ISBN</th><th>Library no.</th><th>Issued</th><th>Due</th><th>Status</th></tr></thead><tbody>{borrower.active_loans.map(x=><tr key={x.id}><td>{x.book_name}</td><td>{x.isbn}</td><td>{x.library_number}</td><td>{x.issuedate}</td><td>{x.due_date}</td><td>{x.overdue?`Overdue ${x.days_overdue} days`:'Active'}</td></tr>)}</tbody></BatchTable></div>:<p>No currently borrowed books.</p>}
        {!borrower.eligible&&<p className="lc-error">Borrowing blocked: {borrower.reasons.join(' ')}</p>}
      </div>}
      {borrower?.eligible&&<>{kind==='staff'&&<div className="lc-card"><h3>Bulk staff borrowing</h3><p>Issue multiple book titles and quantities in one submission, as in the previous LFHS library system.</p><button type="button" onClick={()=>setBulkOpen(true)}>+ Issue multiple books to staff</button></div>}<h3>2. Search and select book</h3><CirculationPicker key={borrower.borrower.id+":"+kind} api={api} kind="book" onPick={findBook} disabled={busy}/>
        {book&&<div className="lc-card"><h3>{book.title}</h3><p><strong>ISBN:</strong> {book.isbn||'—'} · <strong>Category:</strong> {book.category} · <strong>Author:</strong> {book.author}</p><p><strong>Physical copies:</strong> {book.total_copies} · <strong>On loan:</strong> {book.borrowed_copies} · <strong>Available:</strong> {book.available_count}</p>
          {kind==='student'&&borrower.active_loans.some(x=>String(x.isbn).trim().toLowerCase()===String(book.isbn).trim().toLowerCase())?<p className="lc-error">This student already has the same ISBN on loan.</p>:book.available_count?<form className="lc-inline" onSubmit={issue}>{kind==='staff'&&<label>Student helper registration numbers (optional, comma-separated)<input value={helperRegs} onChange={e=>setHelperRegs(e.target.value)} placeholder="2023..., 2023..."/></label>}<label>Available physical library number<select required value={number} onChange={e=>setNumber(e.target.value)}><option value="">Select available copy</option>{[...book.available_copies].sort((a,b)=>String(a.library_number).localeCompare(String(b.library_number), undefined, {numeric:true})).map(x=><option key={x.library_number} value={x.library_number}>{x.library_number}{x.condition && String(x.condition).trim() && String(x.condition).trim().toLowerCase() !== "unknown" ? ` · ${x.condition}` : ""}</option>)}</select></label><button disabled={busy||!number}>Issue book</button></form>:<p className="lc-error">All physical copies are currently unavailable.</p>}
        </div>}
      </>}
    </>:<><div className="lc-inline"><label>Search name, registration no., email, ISBN or library no.<input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search borrowed books…"/></label><label>Loan status<select value={filter} onChange={e=>setFilter(e.target.value)}><option value="active">Active loans</option><option value="overdue">Overdue</option><option value="returned">Returned</option><option value="">All transactions</option></select></label><button onClick={()=>load()} disabled={busy}>Refresh</button></div>
      <button disabled={busy||!selected.length} onClick={returnSelected}>Return selected copies ({selected.length})</button>
      <div className="lfhs-reports-table-scroll asyv-server-scroll" ref={loanScrollRoot}><table><thead><tr><th>Select</th><th>Borrower</th><th>Book</th><th>ISBN</th><th>Library no.</th><th>Issued</th><th>Due</th><th>Returned</th><th>Action</th></tr></thead><tbody>{records.map(x=><tr key={x.id}><td>{!x.actual_return_date&&<input type="checkbox" checked={selected.includes(x.id)} onChange={e=>setSelected(old=>e.target.checked?[...old,x.id]:old.filter(id=>id!==x.id))}/>}</td><td>{x.borrower_name}{x.student_details && (
          <small style={{display:"block", marginTop:4, lineHeight:1.5, whiteSpace:"normal"}}>
            Family: {x.student_details.family || "—"} · Grade: {x.student_details.grade || "—"} · Class: {x.student_details.class_name || "—"}
          </small>
        )}</td><td>{x.book_name}</td><td>{x.isbnumber||'—'}</td><td>{x.library_number}</td><td>{x.issuedate}</td><td>{x.returndate}</td><td>{x.actual_return_date||'—'}</td><td>{!x.actual_return_date&&<button disabled={busy} onClick={()=>returnOne(x)}>Return</button>}</td></tr>)}{!records.length&&<tr><td colSpan={9}>No transactions found.</td></tr>}</tbody></table><div ref={loanScrollSentinel} className="lfhs-reports-load-more">{busy?"Loading…":records.length<count?"Scroll to load next 30":"End of results"}</div></div>
      <p>Showing {records.length} of {count} · Loads 30 records per request</p>{records.length<count&&<button disabled={busy} onClick={()=>load(page+1,true)}>Load next 30</button>}
    </>}
    {bulkOpen&&borrower&&kind==='staff'&&<StaffBulkIssue api={api} borrower={borrower} onClose={()=>setBulkOpen(false)} onIssued={async()=>{try{const fresh=await api('library/borrower-check/?'+new URLSearchParams({kind,borrower_id:String(borrower.borrower.id)}));setBorrower({...fresh,borrower:{...fresh.borrower,position:borrower.borrower.position,department:borrower.borrower.department}});setBook(null);setIsbn('');setNumber('')}catch(e){setError(readError(e))}}}/>}
  </section>;
}
