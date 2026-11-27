import React, {useEffect, useId, useMemo, useRef, useState} from 'react';
import './SmartSelect.css';

// Controlled, keyboard-accessible search picker. Value is a string or number.
// Options may be [value,label] tuples or {value,label} objects.
// onCreate(name) is OPTIONAL and must persist the new item on the server,
// returning {id,name} / {value,label}. Without it, adding is unavailable.
export default function SmartSelect({value='', onChange, options=[], onCreate,
  placeholder='Search or choose...', required=false, disabled=false,
  label, maxLength=200}) {
  const root=useRef(null), input=useRef(null);
  const listId=useId();
  const [open,setOpen]=useState(false),[query,setQuery]=useState('');
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const [extra,setExtra]=useState([]),[active,setActive]=useState(0);
  const normalized=useMemo(()=>[...options,...extra].map(x=>Array.isArray(x)?
    {value:String(x[0]),label:String(x[1])}:
    {value:String(x.value??x.id??''),label:String(x.label??x.name??'')}),[options,extra]);
  const selected=normalized.find(x=>x.value===String(value??''));
  const results=normalized.filter(x=>x.label.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
  const exact=normalized.some(x=>x.label.trim().toLocaleLowerCase()===query.trim().toLocaleLowerCase());
  const showAdd=!!onCreate&&query.trim().length>0&&!exact;
  const count=results.length+(showAdd?1:0);
  useEffect(()=>setActive(0),[query]);
  useEffect(()=>{
    function outside(e){if(root.current&&!root.current.contains(e.target))setOpen(false)}
    document.addEventListener('pointerdown',outside);
    return()=>document.removeEventListener('pointerdown',outside);
  },[]);
  function pick(x){onChange(x.value);setQuery('');setOpen(false);setError('')}
  async function add(){
    const name=query.trim();if(!showAdd||busy)return;
    setBusy(true);setError('');
    try{
      const created=await onCreate(name);
      const x={value:String(created.value??created.id??''),label:String(created.label??created.name??name)};
      if(!x.value)throw new Error('Server did not return an item ID');
      setExtra(old=>[...old.filter(v=>String(v.value)!==x.value),x]);pick(x);
    }catch(e){setError(e.message||'Unable to add item')}
    finally{setBusy(false)}
  }
  function keyboard(e){
    if(e.key==='Escape'){setOpen(false);return}
    if(e.key==='ArrowDown'||e.key==='ArrowUp'){
      e.preventDefault();setOpen(true);
      setActive(v=>count?Math.max(0,Math.min(count-1,v+(e.key==='ArrowDown'?1:-1))):0);
    }
    if(e.key==='Enter'&&open&&count){e.preventDefault();if(active<results.length)pick(results[active]);else add()}
  }
  return <div className="smart-select" ref={root}>
    <input ref={input} role="combobox" aria-label={label||placeholder}
      aria-expanded={open} aria-controls={open?listId:undefined}
      aria-autocomplete="list" disabled={disabled} required={required&&!value}
      maxLength={maxLength} value={open?query:(selected?.label??String(value??''))}
      placeholder={placeholder}
      onFocus={()=>{setQuery('');setOpen(true)}}
      onClick={()=>{if(!open){setQuery('');setOpen(true)}}}
      onKeyDown={keyboard}
      onChange={e=>{setQuery(e.target.value);setOpen(true);setError('')}}/>
    <button className="smart-toggle" type="button" disabled={disabled}
      aria-label="Show choices" onClick={()=>{setOpen(v=>!v);setQuery('');input.current?.focus()}}>⌄</button>
    {open&&<div className="smart-menu" role="listbox" id={listId}>
      {results.slice(0,100).map((x,i)=><button type="button" role="option"
        aria-selected={x.value===String(value)} className={i===active?'smart-active':''}
        key={x.value} onMouseEnter={()=>setActive(i)} onClick={()=>pick(x)}>{x.label}</button>)}
      {showAdd&&<button type="button" role="option" aria-selected={false}
        className="smart-add" disabled={busy} onClick={add}>{busy?'Saving…':`+ Add “${query.trim()}”`}</button>}
      {!count&&<div className="smart-empty">No matching items</div>}
      {results.length>100&&<div className="smart-empty">Showing first 100 results. Refine your search.</div>}
    </div>}
    {error&&<small className="smart-error" role="alert">{error}</small>}
  </div>
}
