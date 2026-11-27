const ROOT='/api/';
export async function api(path,{method='GET',body,token}={}){
  const headers={};
  if (token) headers.Authorization=`Token ${token}`;
  if (body!==undefined && !(body instanceof FormData)) headers['Content-Type']='application/json';
  let response;
  try {response=await fetch(ROOT+path,{method,headers,body:body===undefined?undefined:(body instanceof FormData?body:JSON.stringify(body))});}
  catch {throw new Error('Cannot connect to the Django server. Check that it is running.');}
  if(response.status===204) return null;
  const data=await response.json().catch(()=>({}));
  if(!response.ok){
    const msg=typeof data.detail==='string'?data.detail:Object.entries(data).map(([k,v])=>`${k}: ${Array.isArray(v)?v.join(', '):v}`).join(' | ');
    const err=new Error(msg||`Request failed (${response.status})`);err.status=response.status;throw err;
  }
  return data;
}
