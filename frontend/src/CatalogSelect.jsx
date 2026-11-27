import React,{useEffect,useState} from 'react';
import {api} from './api';
import './AlumniCatalog.css';

/** Persisted dictionary picker: choosing "Other" creates a reusable term via API. */
export default function CatalogSelect({label,kind,value='',onChange,token,countryId=null}){
 const [items,setItems]=useState([]),[other,setOther]=useState(false),[typed,setTyped]=useState('');
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 async function load(){
  const q=new URLSearchParams({kind});if(countryId)q.set('country',countryId);
  try{setItems(await api('alumni-catalog/terms/?'+q,{token}))}catch(e){setError(e.message)}
 }
 useEffect(()=>{load()},[kind,countryId,token]);
 async function create(){
  const name=typed.trim();if(!name){setError('Enter a name');return}
  setBusy(true);setError('');
  try{
   const result=await api('alumni-catalog/terms/',{token,method:'POST',body:{kind,name,country_id:countryId||null}});
   await load();onChange(result.name);setTyped('');setOther(false);
  }catch(e){setError(e.message)}finally{setBusy(false)}
 }
 const known=items.some(x=>x.name===value);
 return <label className="field"><span>{label}</span>
  <select value={other?'__other__':known?value:''} onChange={e=>{
    if(e.target.value==='__other__'){setOther(true);setTyped('');return}
    setOther(false);onChange(e.target.value)
  }}>
   <option value="">Select {label.toLowerCase()}</option>
   {items.map(x=><option key={x.id} value={x.name}>{x.name}</option>)}
   <option value="__other__">Other — add a new item</option>
  </select>
  {!known&&value&&!other&&<small>Previously entered: {value}. Select “Other” to standardize it.</small>}
  {other&&<div className="catalog-other"><input value={typed} onChange={e=>setTyped(e.target.value)} placeholder={'New '+label.toLowerCase()} maxLength={200}/><button type="button" disabled={busy} onClick={create}>Save item</button><button type="button" onClick={()=>setOther(false)}>Cancel</button></div>}
  {error&&<small className="catalog-error">{error}</small>}
 </label>
}
