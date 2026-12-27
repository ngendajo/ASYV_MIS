import {useEffect, useRef, useState} from 'react';
import {createPortal} from 'react-dom';
import {api} from './api';
import './OnlineUsers.css';

export default function OnlineUsers({token, canList}) {
  const [data,setData] = useState(null);
  const [open,setOpen] = useState(false);
  const [error,setError] = useState('');
  const dialog = useRef(null);
  const details = open && canList;
  useEffect(() => {
    let active = true, pending = false;
    async function refresh() {
      if (document.hidden || pending) return;
      pending = true;
      try {
        const result = await api('auth/online/', {token,method:'POST',body:{details}});
        if (active) { setData(result); setError(''); }
      } catch (e) {
        if (active) {
          setData(null);
          setError(e.status===403 ? 'You do not have access to this list.' : 'Live count unavailable. Retrying…');
        }
      } finally { pending = false; }
    }
    refresh();
    const timer = setInterval(refresh,30000);
    document.addEventListener('visibilitychange',refresh);
    return () => {
      active = false;
      clearInterval(timer);
      document.removeEventListener('visibilitychange',refresh);
    };
  },[token,details]);
  useEffect(() => {
    if (details) dialog.current.showModal();
  },[details]);
  const scope = data?.school ?? 'All schools';
  return <>
    <button type="button" className="online-count" disabled={!canList}
      title={error || (data ? scope+' · Active in the last 90 seconds' : 'Checking activity…')}
      onClick={()=>setOpen(true)} aria-haspopup={canList?'dialog':undefined}>
      {data?.count ?? '—'} online
    </button>
    {details && createPortal(
      <dialog className="online-list" ref={dialog} aria-labelledby="online-title"
        onClose={()=>{setOpen(false); setData(old=>old && {...old,users:undefined});}}>
        <button type="button" className="button outline small" style={{float:'right'}} onClick={()=>dialog.current.close()}>Close</button>
        <h2 id="online-title">Online users {data && '('+data.count+')'}</h2>
        {data && <p>{scope} · Active in the last 90 seconds</p>}
        {data?.users ? <ul>{data.users.map((user,i)=>
          <li key={i}>{user.names}{!data.school && <small>{user.school_code}</small>}</li>
        )}</ul> : <p role="status">{error || 'Loading…'}</p>}
      </dialog>,document.body)}
  </>;
}
