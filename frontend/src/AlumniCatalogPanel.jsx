import BatchTable from './BatchTable';
import React,{useEffect,useRef,useState} from 'react';
import {api} from './api';
import './AlumniCatalog.css';
const KINDS=[['institution','Universities / institutions'],['education_level','Education levels'],['field','Fields of study'],['qualification','Qualifications'],['employer','Employers / companies'],['sector','Industry sectors'],['occupation','Job titles']];
const SPEC={education:[['country','Country'],['institution','University / institution'],['level','Education level'],['field','Field of study'],['qualification','Qualification']],employment:[['country','Country'],['employer','Employer / company'],['sector','Sector'],['occupation','Occupation']]};
function RecordTag({type,record,terms,countries,token,onSaved}){
 const [v,setV]=useState(record.tags||{}),[busy,setBusy]=useState(false),[msg,setMsg]=useState('');
 const [newKind,setNewKind]=useState(''),[newName,setNewName]=useState('');
 useEffect(()=>setV(record.tags||{}),[record.id,record.tags]);
 const selectedCountry=v.country_id;
 async function addItem(){
  if(!newKind||!newName.trim())return;
  setBusy(true);setMsg('');
  try{
   if(newKind==='country')setMsg('For a missing country, register its official ISO code in the Country form above.');
   else {
    const p=await api('alumni-catalog/terms/',{token,method:'POST',body:{kind:newKind,name:newName,country_id:(newKind==='institution'||newKind==='employer')?selectedCountry||null:null}});
    const field=type==='education'?({education_level:'level'}[newKind]||newKind):newKind;
    setV(old=>({...old,[field+'_id']:p.id}));setNewName('');setNewKind('');await onSaved(false);setMsg('Saved to reusable list. Save classification below.')
   }
  }catch(e){setMsg(e.message)}finally{setBusy(false)}
 }
 async function save(){setBusy(true);setMsg('');try{await api(`alumni-catalog/history/${type}/${record.id}/`,{token,method:'PATCH',body:v});setMsg('Classification saved');await onSaved()}catch(e){setMsg(e.message)}finally{setBusy(false)}}
 return <div className="catalog-record"><strong>{record.student}</strong><small>{record.reg_number} · {type==='education'?`${record.institution} — ${record.program||record.level}`:`${record.employer} — ${record.job_title}`}</small>
  <div className="catalog-grid">{SPEC[type].map(([f,label])=>{
   let options=f==='country'?countries:terms.filter(t=>t.kind===(f==='level'?'education_level':f)&&(f==='institution'||f==='employer'?(!selectedCountry||!t.country_id||String(t.country_id)===String(selectedCountry)):true));
   return <label key={f}><span>{label}</span><select value={v[f+'_id']||''} onChange={e=>setV(old=>({...old,[f+'_id']:e.target.value||null,...(f==='country'?{institution_id:null,employer_id:null}:{})}))}><option value="">Not classified</option>{options.map(x=><option value={x.id} key={x.id}>{x.name}</option>)}</select></label>
  })}</div>
  <div className="catalog-other"><select value={newKind} onChange={e=>setNewKind(e.target.value)}><option value="">Add missing choice…</option>{SPEC[type].filter(x=>x[0]!=='country').map(([k,label])=><option key={k} value={k==='level'?'education_level':k}>{label}</option>)}</select><input value={newName} placeholder="Enter new item" onChange={e=>setNewName(e.target.value)}/><button type="button" disabled={busy||!newKind||!newName.trim()} onClick={addItem}>Add to list</button></div>
  <button className="button primary" type="button" disabled={busy} onClick={save}>Save classification</button>{msg&&<small>{msg}</small>}
 </div>
}
export default function AlumniCatalogPanel({token}){
 const [tab,setTab]=useState('education');
 const [terms,setTerms]=useState([]),[countries,setCountries]=useState([]);
 const [history,setHistory]=useState([]),[count,setCount]=useState(0),[next,setNext]=useState(null);
 const [analytics,setAnalytics]=useState({}),[error,setError]=useState('');
 const [newCountry,setNewCountry]=useState({code:'',name:''}),[countryMsg,setCountryMsg]=useState('');
 const [loading,setLoading]=useState(false);
 const currentRequest=useRef(0), loadingRef=useRef(false), nextRef=useRef(null);
 const scrollRoot=useRef(null), sentinel=useRef(null);
 async function loadCatalog(){
  try{
   const [t,c,a]=await Promise.all([
    api('alumni-catalog/terms/',{token}),
    api('alumni-catalog/countries/',{token}),
    api('alumni-catalog/analytics/',{token})
   ]);
   setTerms(t);setCountries(c);setAnalytics(a);setError('');
  }catch(e){setError(e.message)}
 }
 async function loadHistory(page,replace,kind,version){
  if(loadingRef.current&&!replace)return;
  loadingRef.current=true;setLoading(true);
  try{
   const response=await api(`alumni-catalog/history/?kind=${kind}&page=${page}`,{token});
   if(version!==currentRequest.current)return;
   setHistory(old=>replace?response.results:[...old,...response.results.filter(x=>!old.some(y=>y.id===x.id))]);
   setCount(response.count);setNext(response.next);nextRef.current=response.next;
  }catch(e){if(version===currentRequest.current)setError(e.message)}
  finally{if(version===currentRequest.current){loadingRef.current=false;setLoading(false)}}
 }
 useEffect(()=>{if(token)loadCatalog()},[token]);
 useEffect(()=>{
  if(!token)return;
  const version=++currentRequest.current;
  loadingRef.current=false;nextRef.current=null;
  setHistory([]);setCount(0);setNext(null);
  loadHistory(1,true,tab,version);
  return ()=>{++currentRequest.current};
 },[tab,token]);
 useEffect(()=>{
  if(!scrollRoot.current||!sentinel.current||!next||!token)return;
  const observer=new IntersectionObserver(entries=>{
   if(entries[0]?.isIntersecting&&nextRef.current&&!loadingRef.current){
    loadHistory(nextRef.current,false,tab,currentRequest.current);
   }
  },{root:scrollRoot.current,rootMargin:'100px'});
  observer.observe(sentinel.current);
  return ()=>observer.disconnect();
 },[history.length,next,tab,token]);
 async function refresh(){
  const version=++currentRequest.current;
  loadingRef.current=false;nextRef.current=null;
  await Promise.all([loadCatalog(),loadHistory(1,true,tab,version)]);
 }
 async function addCountry(e){e.preventDefault();try{
  await api('alumni-catalog/countries/',{token,method:'POST',body:newCountry});
  setNewCountry({code:'',name:''});setCountryMsg('Country available to select');await refresh();
 }catch(e){setCountryMsg(e.message)}}
 return <div className="catalog-panel"><p className="section-overline">ADMINISTRATION</p><h1>Alumni Reference Data & Analytics</h1><p className="muted">Standardize choices and classify complete alumni education and employment histories.</p>
  {error&&<div className="err">{error}</div>}
  <section className="catalog-block"><h2>Countries</h2><form onSubmit={addCountry} className="catalog-other"><input required maxLength={2} placeholder="ISO code (RW)" value={newCountry.code} onChange={e=>setNewCountry(v=>({...v,code:e.target.value}))}/><input required placeholder="Official country name" value={newCountry.name} onChange={e=>setNewCountry(v=>({...v,name:e.target.value}))}/><button>Add country</button>{countryMsg&&<small>{countryMsg}</small>}</form><small>Use official ISO 3166-1 codes. Manage aliases in Django Admin.</small></section>
  <section className="catalog-block"><h2>Classify alumni history</h2><div className="catalog-other">{['education','employment'].map(x=><button key={x} onClick={()=>setTab(x)} className={tab===x?'active':''}>{x==='education'?'Further education':'Employment'}</button>)}</div>
   <p className="muted">Showing {history.length} of {count} records · 30 per request</p>
   <div ref={scrollRoot} style={{maxHeight:'65vh',overflowY:'auto',overscrollBehavior:'contain'}}>
   {history.map(r=><RecordTag key={tab+r.id} record={r} type={tab} token={token} countries={countries} terms={terms} onSaved={refresh}/>)}
   {!history.length&&!loading&&<p>No {tab} history records yet.</p>}
   <div ref={sentinel} style={{textAlign:'center',padding:16}}>{loading?'Loading…':next?'Scroll for more':`Showing ${history.length} of ${count}`}</div>
   </div>
  </section>
  <section className="catalog-block"><h2>Alumni analytics</h2><p className="muted">Distinct alumni per category; each report currently returns the top 30 groups.</p><div className="catalog-analytics">{Object.entries(analytics).map(([k,values])=><div key={k}><h3>{k.replaceAll('_',' ')}</h3>{values.length?<BatchTable><tbody>{values.map((x,i)=><tr key={i}><td>{Object.values(x)[0]||'Not provided'}</td><td>{x.alumni}</td></tr>)}</tbody></BatchTable>:<small>No classified records</small>}</div>)}</div></section>
 </div>
}
