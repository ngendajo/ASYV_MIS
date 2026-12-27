import VisitStatistics from './VisitStatistics';
import {ChartColumn} from 'lucide-react';
import OnlineUsers from './OnlineUsers';
import HRWorkspace from './HRWorkspace';
import BatchTable from './BatchTable';
import AIChat from "./ai_assistant/AIChat";
import PositionDashboard from './PositionDashboard';
import ProgramPerformance from './ProgramPerformance';
import React,{useEffect,useRef,useState} from 'react';
import {api} from './api';
import FamilySearchSelect from './FamilySearchSelect';
import AdminPanel from './AdminPanel';
import AcademicManagement from './AcademicManagement';
import AccountManagement from './AccountManagement';
import AlumniCatalogPanel from './AlumniCatalogPanel';
import LFHSReportsHub from './LFHSReportsHub';
import WelcomeHome, {DashboardHome} from './WelcomeHome';
import {ThemeToggle} from './theme.jsx';
import {Users,GraduationCap,BriefcaseBusiness,HeartHandshake,Search,Plus,Upload,Download,LogOut,Menu,X,RefreshCw,Edit2,ShieldCheck,Save,LockKeyhole,ChevronDown,ChevronLeft,Trash2,Eye,BookOpen,CalendarDays,Settings2,UserCog,Building2,Printer,Home,LayoutDashboard,FileText} from 'lucide-react';
import './styles.css';
import './AcademicYearHeader.css';

const CAT=[['all','All people',Users],['students','Current students',GraduationCap],['alumni','Alumni',GraduationCap],['staff','Staff',BriefcaseBusiness],['guardians','Guardians',HeartHandshake]];
const base={names:'',email:'',reg_number:'',gender:'',life_status:'alive',marital_status:'',birth_day:'',place_of_birth:'',residence:'',is_active:true};
const genders=[['','Select gender'],['male','Male'],['female','Female']];
const marriages=[['','Not specified'],...['single','married','divorced','widowed','separated','other'].map(x=>[x,x[0].toUpperCase()+x.slice(1)])];
const LEAP_TYPES = [
  ['sport', 'Sport'],
  ['club', 'Club'],
  ['ep_art', 'EP Art'],
  ['ep_science', 'EP Science'],
  ['professional_skills', 'Professional Skills']
];
const VALID_LEAP_TYPES = new Set(LEAP_TYPES.map(([key]) => key));
const dummyRefs={families:[],academic_years:[],levels:[],combinations:[],programs:[],departments:[],positions:[],students:[]};
function Field({label,children,wide=false}){return <label className={'field '+(wide?'wide':'')}><span>{label}</span>{children}</label>}
function Input({label,value='',onChange,type='text',required=false,placeholder='',wide=false}){return <Field label={label} wide={wide}><input type={type} required={required} value={value??''} onChange={e=>onChange(e.target.value)} placeholder={placeholder}/></Field>}
function Select({label,value='',onChange,options=[],wide=false}){return <Field label={label} wide={wide}><select value={value??''} onChange={e=>onChange(e.target.value)}>{options.map(([k,v])=><option value={k} key={String(k)}>{v}</option>)}</select></Field>}
function fromRefs(items,placeholder='Select'){return [['',placeholder],...(items||[]).map(x=>[String(x.id),x.name])];}
function Logo({size=44}){return <img src="/asyv-logo.webp" alt="Agahozo-Shalom Youth Village" className="brand-logo" style={{width:size,height:size}}/>}
function Login({onLogin}){
 const [email,setEmail]=useState(''),[password,setPassword]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const cb=useRef(onLogin);useEffect(()=>{cb.current=onLogin},[onLogin]);
 const id=import.meta.env.VITE_GOOGLE_CLIENT_ID;
 useEffect(()=>{if(!id)return;let cancelled=false;const script=document.createElement('script');script.src='https://accounts.google.com/gsi/client';script.async=true;script.onload=()=>{if(cancelled||!window.google?.accounts?.id)return;window.google.accounts.id.initialize({client_id:id,callback:async r=>{try{setError('');cb.current(await api('auth/google/',{method:'POST',body:{credential:r.credential}}))}catch(e){setError(e.message)}}});const el=document.getElementById('google-login');if(el)window.google.accounts.id.renderButton(el,{theme:'outline',size:'large',width:300});};document.head.appendChild(script);return()=>{cancelled=true;script.remove()};},[id]);
 async function submit(e){e.preventDefault();setBusy(true);setError('');try{onLogin(await api('auth/login/',{method:'POST',body:{email,password}}))}catch(e){setError(e.message)}finally{setBusy(false)}}
 return <div className="auth-bg"><section className="auth-card"><Logo size={104}/><h1>ASYV MIS</h1><p className="subheading">Agahozo-Shalom Youth Village<br/>Integrated Management Information System</p><form onSubmit={submit} className="auth-form"><Input label="Email address" type="email" required value={email} onChange={setEmail} placeholder="name@example.com"/><Input label="Password" type="password" required value={password} onChange={setPassword}/>{error&&<p className="err">{error}</p>}<button className="button primary full" disabled={busy}>{busy?'Signing in…':'Sign in'}</button></form><div className="or">or</div>{id?<div id="google-login" className="google-login"/>:<p className="muted center">Google sign-in will appear when its client ID is configured.</p>}<small className="auth-foot">Secure access for registered ASYV users</small></section></div>
}
function ChangePassword({token,onDone,onCancel,required=false}){
 const [old,setOld]=useState(''),[next,setNext]=useState(''),[confirm,setConfirm]=useState('');
 const [error,setError]=useState(''),[busy,setBusy]=useState(false);
 const headingId='personal-password-heading';
 async function save(e){
  e.preventDefault();setError('');
  if(next!==confirm){setError('The new passwords do not match.');return;}
  if(old===next){setError('Choose a new password different from your current password.');return;}
  setBusy(true);
  try{
   await api('registry/auth/change-password/',{token,method:'POST',body:{old_password:old,new_password:next}});
   onDone();
  }catch(ex){setError(ex.message)}finally{setBusy(false)}
 }
 return <div className="overlay password-change-overlay" role="presentation">
  <section className="auth-card password-change-dialog" role="dialog" aria-modal="true" aria-labelledby={headingId}>
   <Logo size={70}/><h2 id={headingId}>{required?'Set your personal password':'Change your password'}</h2>
   <p className="muted">{required?'The initial password is shared for account setup. Choose a private password before accessing the directory.':'Enter your current password and choose a new private password.'}</p>
   <form onSubmit={save} className="auth-form">
    <Input label="Current password" value={old} onChange={setOld} type="password" required/>
    <Input label="New private password" value={next} onChange={setNext} type="password" required/>
    <Input label="Confirm new password" value={confirm} onChange={setConfirm} type="password" required/>
    {error&&<p className="err" role="alert">{error}</p>}
    <button className="button primary full" type="submit" disabled={busy}>{busy?'Saving…':'Save private password'}</button>
    {onCancel&&<button type="button" className="button outline full" disabled={busy} onClick={onCancel}>Cancel</button>}
   </form>
  </section>
 </div>;
}
const cleanId=x=>x?Number(x):null;
function PersonForm({category,initial,refs,token,onClose,onSaved,assignStaff=false}){
 const [baseForm,setBase]=useState(initial?Object.fromEntries(Object.keys(base).map(k=>[k,initial[k]??base[k]])):base);
 const sp=initial?.student;
 const [photo,setPhoto]=useState(null),[student,setStudent]=useState({status:sp?.status||(category==='alumni'?'graduated':'ongoing'),family_id:sp?.family_id||'',admission_date:sp?.admission_date||'',exit_date:sp?.exit_date||'',placements:sp?.placements?.map(a=>({...a}))||[],leap:sp?.leap?.map(x=>({...x}))||[],education:sp?.education?.map(e=>({...e}))||[],employment:sp?.employment?.map(e=>({...e}))||[]});
 const [assignments,setAssignments]=useState([...(initial?.staff_assignments?.map(a=>({...a}))||[]),...(assignStaff?[{department_id:'',position_id:'',start_date:'',end_date:'',is_primary:!(initial?.staff_assignments?.length)}]:[])]);
 const [wards,setWards]=useState(initial?.wards?.map(w=>({...w}))||[]);
 const [error,setError]=useState(''),[saving,setSaving]=useState(false);
 const [roles,setRoles]=useState({student:category==='students'||category==='alumni'||!!sp,staff:assignStaff||category==='staff'||!!initial?.staff_assignments?.length,guardian:category==='guardians'||!!initial?.wards?.length});
 const update=(k,v)=>setBase(f=>({...f,[k]:v}));
 const isStudent=roles.student;
 const isStaff=roles.staff;
 const isGuardian=roles.guardian;
 async function submit(e){e.preventDefault();setSaving(true);setError('');try{
  const fd=new FormData();Object.entries(baseForm).forEach(([k,v])=>fd.append(k,v??''));
  if(photo)fd.append('profile_photo',photo);
  if (isStudent) {
    for (const [index, enrollment] of student.leap.entries()) {
      const program = (refs.programs || []).find(p => String(p.id) === String(enrollment.program_id));
      if (!program || !VALID_LEAP_TYPES.has(program.program_type) || program.program_type !== enrollment.status) {
        setError(`LEAP selection ${index + 1}: select a valid type and then select a matching program.`);
        setSaving(false);
        return;
      }
    }
  }
  const categories={};if(isStudent)categories.student={...student,family_id:cleanId(student.family_id),placements:student.placements.map(a=>({...a,academic_class_id:cleanId(a.academic_class_id)})),leap:student.leap.map(l=>({...l,program_id:cleanId(l.program_id),priority_order:Number(l.priority_order)||1}))};
  if(isStaff)categories.staff_assignments=assignments.map(a=>({...a,department_id:cleanId(a.department_id),position_id:cleanId(a.position_id)}));
  if(isGuardian)categories.wards=wards.map(w=>({...w,student_user_id:cleanId(w.student_user_id)}));
  fd.append('categories_payload',JSON.stringify(categories));
  await api(initial?`registry/people/${initial.id}/`:'registry/people/',{token,method:initial?'PATCH':'POST',body:fd});onSaved();
 }catch(ex){setError(ex.message)}finally{setSaving(false)}}
 function updateArray(setter,index,key,value){setter(old=>old.map((a,i)=>i===index?{...a,[key]:value}:a))}
 return <div className="overlay" onMouseDown={e=>{if(e.currentTarget===e.target)onClose()}}><div className="dialog" role="dialog" aria-modal="true"><div className="dialog-head"><div><h2>{initial?'Edit person':'Register '+(category==='all'?'person':category.slice(0,-1))}</h2><p className="muted">One identity, linked institutional records</p></div><button className="iconbutton" onClick={onClose}><X/></button></div><form onSubmit={submit} className="dialog-body"><div className="role-toggles"><span>Person can be:</span>{[['student','Student / alumni'],['staff','Staff'],['guardian','Guardian']].map(([key,label])=><label key={key}><input type="checkbox" checked={roles[key]} onChange={e=>setRoles(r=>({...r,[key]:e.target.checked}))}/>{label}</label>)}</div><h3>Personal information</h3><div className="form-grid"><Input label="Full names *" value={baseForm.names} onChange={v=>update('names',v)} required/><Input label="Registration number *" value={baseForm.reg_number} onChange={v=>update('reg_number',v)} required/><Input label="Email *" type="email" value={baseForm.email} onChange={v=>update('email',v)} required/><Select label="Gender" value={baseForm.gender} onChange={v=>update('gender',v)} options={genders}/><Select label="Life status" value={baseForm.life_status} onChange={v=>update('life_status',v)} options={[["alive","Alive"],["died","Died"]]}/><Select label="Marital status" value={baseForm.marital_status} onChange={v=>update('marital_status',v)} options={marriages}/><Input label="Birth date" type="date" value={baseForm.birth_day} onChange={v=>update('birth_day',v)}/><Input label="Place of birth" value={baseForm.place_of_birth} onChange={v=>update('place_of_birth',v)}/><Input label="Residence" value={baseForm.residence} onChange={v=>update('residence',v)}/><Field label="Profile photograph"><input type="file" accept="image/jpeg,image/png,image/webp" onChange={e=>setPhoto(e.target.files?.[0]||null)}/></Field></div>
 {isStudent&&<><h3>Student placement</h3><div className="form-grid"><Select label="Student status" value={student.status} onChange={v=>setStudent(s=>({...s,status:v}))} options={[["ongoing","Ongoing"],["dropped","Dropped"],["graduated","Graduated / alumni"],["died","Died"]]}/><FamilySearchSelect label="Family *" value={student.family_id} onChange={v=>setStudent(s=>({...s,family_id:v}))} families={refs.families || []} required /><Input label="Admission date" type="date" value={student.admission_date} onChange={v=>setStudent(s=>({...s,admission_date:v}))}/><Input label="Exit date" type="date" value={student.exit_date} onChange={v=>setStudent(s=>({...s,exit_date:v}))}/></div>
 <div className="repeat-head"><h3>Class placement history</h3><button type="button" className="button outline small" onClick={()=>setStudent(s=>({...s,placements:[...s.placements,{academic_class_id:'',enrolled_on:'',status:'active',exited_on:''}]}))}>+ Add class enrollment</button></div>
 {student.placements.map((p,i)=><div className="repeat-row" key={p.id||i}><div className="field"><span>Academic class *</span><input list={'academic-classes-'+i} disabled={!!p.id} required={!p.id} value={p.class_search ?? refs.academic_classes?.find(x=>String(x.id)===String(p.academic_class_id))?.name ?? p.class_name ?? ''} onChange={e=>{const v=e.target.value;const found=(refs.academic_classes||[]).find(x=>x.name===v);setStudent(s=>({...s,placements:s.placements.map((x,j)=>i===j?{...x,class_search:v,academic_class_id:found?.id||''}:x)}))}} placeholder="Search year and class (e.g. S4 ARH A)"/><datalist id={'academic-classes-'+i}>{(refs.academic_classes||[]).map(c=><option key={c.id} value={c.name}/>)}</datalist></div><Input label="Enrolled on" type="date" value={p.enrolled_on||''} onChange={v=>setStudent(s=>({...s,placements:s.placements.map((x,j)=>j===i?{...x,enrolled_on:v}:x)}))} /><Select label="Status" value={p.status||'active'} onChange={v=>setStudent(s=>({...s,placements:s.placements.map((x,j)=>j===i?{...x,status:v}:x)}))} options={[["active","Active"],["completed","Completed"],["transferred","Transferred"],["withdrawn","Withdrawn"]]}/>{p.status!=='active'&&<Input label="Exit date" type="date" value={p.exited_on||''} onChange={v=>setStudent(s=>({...s,placements:s.placements.map((x,j)=>j===i?{...x,exited_on:v}:x)}))}/>} {p.id?<span className="muted">Historical placement: use Academic Management to transfer or close.</span>:<button type="button" className="iconbutton danger" onClick={()=>setStudent(s=>({...s,placements:s.placements.filter((_,j)=>j!==i)}))}><Trash2 size={17}/></button>}</div>)}

 <div className="repeat-head"><h3>LEAP participation</h3><button type="button" className="button outline small" onClick={()=>setStudent(s=>({...s,leap:[...s.leap,{program_id:'',status:'',priority_order:s.leap.length+1}]}))}>+ Add LEAP</button></div>
 {student.leap.map((l,i)=>{
   const selectedProgram=(refs.programs||[]).find(p=>String(p.id)===String(l.program_id));
   const selectedType=VALID_LEAP_TYPES.has(l.status)?l.status:(selectedProgram?.program_type||'');
   const choices=(refs.programs||[]).filter(p=>p.program_type===selectedType&&(p.is_active!==false||String(p.id)===String(l.program_id)));
   const typed=l.program_search??selectedProgram?.name??'';
   return <div className="repeat-row" key={l.id||i}>
     <Select label="LEAP type *" value={selectedType} onChange={v=>setStudent(s=>({...s,leap:s.leap.map((o,j)=>j===i?{...o,status:v,program_id:'',program_search:''}:o)}))} options={[["","Select type"],...LEAP_TYPES]}/>
     <Field label="Search LEAP program *">
       <input required list={'leap-programs-'+i} value={typed} disabled={!selectedType} placeholder="Type a program name" onChange={e=>{
         const text=e.target.value;
         const match=choices.find(p=>p.name.toLocaleLowerCase()===text.trim().toLocaleLowerCase());
         setStudent(s=>({...s,leap:s.leap.map((o,j)=>j===i?{...o,program_search:text,program_id:match?.id||''}:o)}));
       }}/>
       <datalist id={'leap-programs-'+i}>{choices.map(p=><option key={p.id} value={p.name}/>)}</datalist>
       {selectedType&&!choices.length&&<small className="muted">No programs registered under this type.</small>}
     </Field>
     <Input label="Priority" type="number" value={l.priority_order} onChange={v=>setStudent(s=>({...s,leap:s.leap.map((o,j)=>j===i?{...o,priority_order:v}:o)}))}/>
     <button type="button" className="iconbutton danger" title="Remove LEAP" onClick={()=>setStudent(s=>({...s,leap:s.leap.filter((_,j)=>j!==i)}))}><Trash2 size={17}/></button>
   </div>;
 })}</>}
 {isStudent && student.status==='graduated' && <>
  <div className="repeat-head"><h3>Further education history</h3><button type="button" className="button outline small" onClick={()=>setStudent(st=>({...st,education:[...st.education,{institution:'',education_level:'',program:'',qualification:'',scholarship:'',start_date:'',end_date:'',status:'enrolled'}]}))}>+ Add education</button></div>
  {student.education.map((e,i)=><div className="repeat-row history-row" key={'edu'+i}>
   <Input label="Institution *" value={e.institution} onChange={v=>setStudent(st=>({...st,education:st.education.map((r,j)=>j===i?{...r,institution:v}:r)}))}/>
   <Input label="Education level" value={e.education_level} onChange={v=>setStudent(st=>({...st,education:st.education.map((r,j)=>j===i?{...r,education_level:v}:r)}))}/>
   <Input label="Program" value={e.program} onChange={v=>setStudent(st=>({...st,education:st.education.map((r,j)=>j===i?{...r,program:v}:r)}))}/>
   <Input label="Qualification" value={e.qualification} onChange={v=>setStudent(st=>({...st,education:st.education.map((r,j)=>j===i?{...r,qualification:v}:r)}))}/>
   <Input label="Scholarship" value={e.scholarship} onChange={v=>setStudent(st=>({...st,education:st.education.map((r,j)=>j===i?{...r,scholarship:v}:r)}))}/>
   <Input label="Start date" type="date" value={e.start_date} onChange={v=>setStudent(st=>({...st,education:st.education.map((r,j)=>j===i?{...r,start_date:v}:r)}))}/>
   <Input label="End date" type="date" value={e.end_date} onChange={v=>setStudent(st=>({...st,education:st.education.map((r,j)=>j===i?{...r,end_date:v}:r)}))}/>
   <Select label="Status" value={e.status} onChange={v=>setStudent(st=>({...st,education:st.education.map((r,j)=>j===i?{...r,status:v}:r)}))} options={[["enrolled","Enrolled"],["completed","Completed"],["withdrawn","Withdrawn"],["deferred","Deferred"]]}/>
   <button type="button" className="iconbutton" title="Remove education" onClick={()=>setStudent(st=>({...st,education:st.education.filter((_,j)=>j!==i)}))}><Trash2 size={17}/></button>
  </div>)}
  <div className="repeat-head"><h3>Employment history</h3>{initial && student.status==='graduated' && !roles.staff && <button data-asyv-assign-staff-edit type="button" className="button outline small" onClick={()=>{setRoles(r=>({...r,student:true,staff:true}));setAssignments(a=>[...a,{department_id:'',position_id:'',start_date:'',end_date:''}]);}}>+ Assign ASYV staff position</button>}<button type="button" className="button outline small" onClick={()=>setStudent(st=>({...st,employment:[...st.employment,{employer:'',job_title:'',employment_type:'employed',sector:'',location:'',start_date:'',end_date:'',is_current:false}]}))}>+ Add employment</button></div>
  {student.employment.map((e,i)=><div className="repeat-row history-row" key={'job'+i}>
   <Input label="Employer / business" value={e.employer} onChange={v=>setStudent(st=>({...st,employment:st.employment.map((r,j)=>j===i?{...r,employer:v}:r)}))}/>
   <Input label="Job title" value={e.job_title} onChange={v=>setStudent(st=>({...st,employment:st.employment.map((r,j)=>j===i?{...r,job_title:v}:r)}))}/>
   <Select label="Employment type" value={e.employment_type} onChange={v=>setStudent(st=>({...st,employment:st.employment.map((r,j)=>j===i?{...r,employment_type:v}:r)}))} options={[["employed","Employed"],["self_employed","Self-employed"],["internship","Internship"],["unemployed","Unemployed"],["other","Other"]]}/>
   <Input label="Sector" value={e.sector} onChange={v=>setStudent(st=>({...st,employment:st.employment.map((r,j)=>j===i?{...r,sector:v}:r)}))}/>
   <Input label="Location" value={e.location} onChange={v=>setStudent(st=>({...st,employment:st.employment.map((r,j)=>j===i?{...r,location:v}:r)}))}/>
   <Input label="Start date" type="date" value={e.start_date} onChange={v=>setStudent(st=>({...st,employment:st.employment.map((r,j)=>j===i?{...r,start_date:v}:r)}))}/>
   <Input label="End date" type="date" value={e.end_date} onChange={v=>setStudent(st=>({...st,employment:st.employment.map((r,j)=>j===i?{...r,end_date:v}:r)}))}/>
   <label className="field"><span>Current job</span><input type="checkbox" checked={!!e.is_current} onChange={ev=>setStudent(st=>({...st,employment:st.employment.map((r,j)=>({...r,is_current:j===i?ev.target.checked:false,end_date:j===i&&ev.target.checked?'':r.end_date}))}))}/></label>
   <button type="button" className="iconbutton" title="Remove employment" onClick={()=>setStudent(st=>({...st,employment:st.employment.filter((_,j)=>j!==i)}))}><Trash2 size={17}/></button>
  </div>)}
 </>}
 {isStaff&&<><div className="repeat-head"><h3>Positions and departments</h3><button className="button outline small" type="button" onClick={()=>setAssignments(a=>[...a,{department_id:'',position_id:'',start_date:'',end_date:''}])}>+ Add assignment</button></div>{assignments.map((a,i)=><div className="repeat-row" key={i}><Select label="Department" value={a.department_id} onChange={v=>updateArray(setAssignments,i,'department_id',v)} options={fromRefs(refs.departments)}/><Select label="Position" value={a.position_id} onChange={v=>updateArray(setAssignments,i,'position_id',v)} options={fromRefs(refs.positions)}/><Input label="Start" type="date" value={a.start_date} onChange={v=>updateArray(setAssignments,i,'start_date',v)}/><button type="button" className="iconbutton danger" onClick={()=>setAssignments(a=>a.filter((_,j)=>i!==j))}><Trash2 size={17}/></button></div>)}</>}
 {isGuardian&&<><div className="repeat-head"><h3>Linked students</h3><button type="button" className="button outline small" onClick={()=>setWards(a=>[...a,{student_user_id:'',relationship_type:'guardian'}])}>+ Link student</button></div>{wards.map((w,i)=><div className="repeat-row" key={i}><Field label="Find student by name or registration number"><input list={'student-options-'+i} value={w.student_search??refs.students.find(s=>String(s.id)===String(w.student_user_id))?.names??''} onChange={e=>{const value=e.target.value;const match=refs.students.find(s=>`${s.names} (${s.reg_number})`===value);setWards(old=>old.map((a,j)=>j===i?{...a,student_search:value,student_user_id:match?match.id:''}:a))}} placeholder="Type a student's name..."/><datalist id={'student-options-'+i}>{refs.students.map(s=><option key={s.id} value={`${s.names} (${s.reg_number})`}/>)}</datalist></Field><Input label="Relationship" value={w.relationship_type} onChange={v=>updateArray(setWards,i,'relationship_type',v)}/><button type="button" className="iconbutton danger" onClick={()=>setWards(a=>a.filter((_,j)=>i!==j))}><Trash2 size={17}/></button></div>)}</>}
 {error&&<p className="err">{error}</p>}{!initial&&<p className="hint"><LockKeyhole size={14}/> Initial password: <strong>Amahoro@1</strong>. The user must change it on first email/password login.</p>}
 <div className="dialog-actions"><button type="button" className="button outline" onClick={onClose}>Cancel</button><button type="submit" className="button primary" disabled={saving}><Save size={16}/>{saving?'Saving…':'Save person'}</button></div></form></div></div>
}
function BulkModal({token,category,onClose,onDone}){const [mode,setMode]=useState('create'),[file,setFile]=useState(null),[result,setResult]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');const effective=category==='all'?'students':category;async function upload(e){e.preventDefault();setBusy(true);setError('');try{const form=new FormData();form.append('category',effective);form.append('mode',mode);form.append('file',file);const res=await api('registry/bulk/',{method:'POST',token,body:form});setResult(res);onDone()}catch(ex){setError(ex.message)}finally{setBusy(false)}}async function template(){try{const r=await fetch(`/api/registry/templates/${effective}/${mode}/`,{headers:{Authorization:`Token ${token}`}});if(!r.ok)throw new Error('Template unavailable');const blob=await r.blob();const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=`${effective}_${mode}.xlsx`;a.click();URL.revokeObjectURL(a.href)}catch(e){setError(e.message)}}return <div className="overlay"><div className="dialog compact"><div className="dialog-head"><h2>Bulk Excel {mode==='create'?'registration':'update'}</h2><button className="iconbutton" onClick={onClose}><X/></button></div><div className="dialog-body"><Select label="Operation" value={mode} onChange={setMode} options={[["create","Register new people"],["update","Update existing people"]]}/><p className="muted">Selected category: <strong>{effective}</strong>. Use the downloadable spreadsheet with validated dropdowns. Updates match existing registration numbers.</p><button type="button" className="button outline" onClick={template}><Download size={16}/>Download {mode} template</button><form onSubmit={upload} className="bulk-form"><Field label="Completed Excel file (.xlsx or .csv)"><input type="file" accept=".xlsx,.csv" required onChange={e=>setFile(e.target.files?.[0]||null)}/></Field><button className="button primary" disabled={!file||busy}><Upload size={16}/>{busy?'Importing…':'Validate and import'}</button></form>{error&&<p className="err">{error}</p>}{result&&<div className="import-result"><strong>{result.created} created · {result.updated} updated · {result.errors.length} errors</strong>{result.errors.slice(0,30).map(e=><p key={e.row}>Row {e.row}: {e.error}</p>)}</div>}</div></div></div>}
// The API performs category filtering and search BEFORE 30-row pagination.
// This table renders only columns belonging to the selected directory category.
const dash = (v) => v === null || v === undefined || v === '' ? '—' : String(v);
const commonColumns = [
 ['photo','Photo',u=>u.profile_photo?<img src={u.profile_photo} className="avatar" alt=""/>:<span className="avatar placeholder">{u.names?.[0]}</span>],
 ['reg','Registration no.',u=>dash(u.reg_number)],
 ['names','Full names',u=><strong>{dash(u.names)}</strong>],
 ['email','Email',u=>dash(u.email)],
 ['gender','Gender',u=>dash(u.gender)],
 ['life','Life status',u=>dash(u.life_status)],
 ['marital','Marital status',u=>dash(u.marital_status)],
 ['birth','Birth date',u=>dash(u.birth_day)],
 ['birthplace','Place of birth',u=>dash(u.place_of_birth)],
 ['residence','Residence',u=>dash(u.residence)],
 ['active','Account status',u=>u.is_active?'Active':'Inactive'],
];
const studentColumns=[
 commonColumns[0], commonColumns[1], commonColumns[2], commonColumns[4],
 ['family','Family / Grade',u=>u.student?`${dash(u.student.family)} / ${dash(u.student.grade)}`:'—'],
 ['status','Student status',u=>dash(u.student?.status)],
 ['academics','Class placements',u=><StackedCell values={u.student?.placements?.map(a=>`${a.academic_year}: ${a.class_name} (${a.status})`)}/>],
 ['leap','EPs / Clubs',u=><StackedCell values={u.student?.leap?.map(e=>`${e.program} (${e.status.toUpperCase()}, priority ${e.priority_order})`)}/>],
 ['admission','Admission / exit',u=>`${dash(u.student?.admission_date)} / ${dash(u.student?.exit_date)}`]
];
const alumniColumns=[
 commonColumns[0], commonColumns[1], commonColumns[2],
 ['graduation','Last academic year',u=>dash(u.student?.placements?.at(-1)?.academic_year)],
 ['education','Further education',u=><StackedCell values={u.alumni?.education?.map(e=>`${e.institution} · ${e.education_level||'Education'} · ${e.program||'Program not specified'} · ${e.status} · ${e.start_date||'?'} – ${e.end_date||'present'}`)}/>],
 ['qualification','Qualifications',u=><StackedCell values={u.alumni?.education?.map(e=>e.qualification).filter(Boolean)}/>],
 ['employment','Employment',u=><StackedCell values={u.alumni?.employment?.map(j=>`${j.job_title||j.employment_type} · ${j.employer||'No employer'} · ${j.employment_type} · ${j.sector||'Sector not specified'} · ${j.location||'Location not specified'} · ${j.start_date||'?'} – ${j.is_current?'present':j.end_date||'?'}${j.is_current?' (Current)':''}`)}/>],
 ['sector','Current sector / location',u=>u.alumni?.current_employment?`${dash(u.alumni.current_employment.sector)} / ${dash(u.alumni.current_employment.location)}`:'—']
];
const staffColumns=[
 commonColumns[0],commonColumns[1],commonColumns[2],commonColumns[3],commonColumns[4],
 ['assignments','Departments & Positions',u=><StackedCell values={u.staff_assignments?.map(a=>`${a.department} · ${a.position}${a.is_primary?' (Primary)':''}`)}/>],
 commonColumns[10]
];
const guardianColumns=[
 commonColumns[0],commonColumns[1],commonColumns[2],commonColumns[3],
 ['children','Children — name (registration no.)',u=><StackedCell values={u.wards?.map(w=>`${w.student_names} (${w.student_reg_number}) · ${w.relationship_type}`)}/>],
 commonColumns[10]
];
function StackedCell({values=[]}){
 if(!values?.length)return <span className="muted">—</span>;
 return <div className="stacked-cell">{values.map((v,i)=><span key={i}>{v}</span>)}</div>;
}

function ProfileValue({label,value}){return <div className="profile-field"><span>{label}</span><strong>{value===null||value===undefined||value===''?'Not recorded':String(value)}</strong></div>}
function ProfileList({title,items,render}){return <section className="profile-section"><h3>{title}</h3>{items?.length?<div className="profile-entries">{items.map((x,i)=><div className="profile-entry" key={x.id||i}>{render(x)}</div>)}</div>:<p className="muted">No records available.</p>}</section>}
function PersonPreview({person,category,onClose,onEdit,onAssignStaff,canEdit=true}){
 const s=person.student; const a=person.alumni;
 return <div className="overlay" onMouseDown={e=>{if(e.target===e.currentTarget)onClose()}}><div className="dialog profile-preview" role="dialog" aria-modal="true" aria-label={`Profile of ${person.names}`}>
 <header className="dialog-head"><div className="profile-identity"><div className="profile-photo">{person.profile_photo?<img src={person.profile_photo} alt=""/>:<Users size={32}/>}</div><div><p className="section-overline">PERSON PROFILE · READ ONLY</p><h2>{person.names}</h2><p className="muted">{person.reg_number||'Registration not recorded'} · {s?.status||category} {person.life_status==='died'?'· Deceased':''}</p></div></div><button className="iconbutton" onClick={onClose} aria-label="Close profile"><X/></button></header>
 <div className="dialog-body"><div className="profile-grid"><ProfileValue label="Email" value={person.email}/><ProfileValue label="Gender" value={person.gender}/><ProfileValue label="Date of birth" value={person.birth_day}/><ProfileValue label="Life status" value={person.life_status}/><ProfileValue label="Marital status" value={person.marital_status}/><ProfileValue label="Place of birth" value={person.place_of_birth}/><ProfileValue label="Residence" value={person.residence}/><ProfileValue label="Account status" value={person.is_active?'Active':'Inactive'}/></div>
 {s&&<><section className="profile-section"><h3>Student / alumni record</h3><div className="profile-grid"><ProfileValue label="Grade" value={s.grade}/><ProfileValue label="Family" value={s.family}/><ProfileValue label="Academic status" value={s.status}/><ProfileValue label="Admission date" value={s.admission_date}/><ProfileValue label="Exit date" value={s.exit_date}/></div></section>
 <ProfileList title="Class and academic history" items={s.placements} render={p=><><strong>{p.class_name||'Class'}</strong><p>{p.academic_year||'Academic year not recorded'} · {p.status||'Status not recorded'} · {p.enrolled_on||'Date not recorded'} – {p.exited_on||'Present'}</p></>}/>
 <ProfileList title="EPs, clubs and sports" items={s.leap} render={p=><><strong>{p.program||'Program'}</strong><p>{p.status||'Type not recorded'} · Priority {p.priority_order||'Not recorded'}</p></>}/></>}
 {a&&<><ProfileList title="Further education and qualifications" items={a.education} render={e=><><strong>{e.institution||'Institution not recorded'}</strong><p>{[e.education_level,e.program,e.qualification,e.status].filter(Boolean).join(' · ')||'Not recorded'}</p></>}/><ProfileList title="Employment history" items={a.employment} render={j=><><strong>{j.job_title||j.employment_type||'Employment'}</strong><p>{[j.employer,j.sector,j.location].filter(Boolean).join(' · ')||'Not recorded'} · {j.is_current?'Current':'Historical'}</p></>}/></>}
 <ProfileList title="Staff assignments" items={person.staff_assignments} render={p=><><strong>{p.position||'Position not recorded'}</strong><p>{p.department||'Department not recorded'} · {p.start_date||'Start not recorded'} – {p.end_date||'Present'}</p></>}/>
 <ProfileList title="Guardian relationships" items={person.wards} render={w=><><strong>{w.student_names||'Student'}</strong><p>{w.student_reg_number||'No registration'} · {w.relationship_type||'Guardian'}</p></>}/>
 <div className="dialog-actions"><button className="button outline" onClick={()=>window.print()}><Printer size={16}/>Print</button><button className="button outline" onClick={onClose}>Close</button>{canEdit&&person.student?.status==='graduated'&&<button className="button primary" onClick={()=>onAssignStaff(person)}><BriefcaseBusiness size={16}/>Assign staff position</button>}{canEdit&&<button className="button outline" onClick={()=>onEdit(person)}><Edit2 size={16}/>Edit profile</button>}</div></div></div></div>;
}

function DirectoryTable({category,users,loading,count,onEdit,onView,sentinel,tableScroll,canEdit=true}){
 const columns=category==='students'?studentColumns:category==='alumni'?alumniColumns:category==='staff'?staffColumns:category==='guardians'?guardianColumns:commonColumns;
 return <div className="table-wrap" ref={tableScroll} role="region" aria-label="People directory table" tabIndex={0}>
  <table><thead><tr><th>No.</th>{columns.map(([key,label])=><th key={key}>{label}</th>)}<th>Actions</th></tr></thead>
   <tbody>{users.map((u,i)=><tr key={u.id}><td>{i+1}</td>{columns.map(([key,,render])=><td key={key}>{key==='names'?<button className="person-name-link" onClick={()=>onView(u)}>{u.names||'Not recorded'}</button>:render(u)}</td>)}<td><button className="iconbutton" title={`View ${u.names}`} aria-label={`View ${u.names}`} onClick={()=>onView(u)}><Eye size={17}/></button>{canEdit&&<button className="iconbutton" title={`Edit ${u.names}`} onClick={()=>onEdit(u)}><Edit2 size={17}/></button>}</td></tr>)}
   {!users.length&&!loading&&<tr><td colSpan={columns.length+2} className="empty">No matching people found.</td></tr>}</tbody></table>
  <div ref={sentinel} className="load-more" role="status">{loading?'Loading records…':users.length<count?`Loaded ${users.length} of ${count}`:`Showing ${users.length} of ${count}`}</div>
 </div>;
}

export default function App(){
 const [hrAccess,setHrAccess]=useState(false);
 const [hrSingleWorkspaceToken,setHrSingleWorkspaceToken]=useState(null);
 const hrReturn=useRef('home');
 const [session,setSession]=useState(null),[me,setMe]=useState(null),[category,setCategory]=useState('students'),[query,setQuery]=useState(''),[typed,setTyped]=useState(''),[users,setUsers]=useState([]),[count,setCount]=useState(0),[loading,setLoading]=useState(false),[error,setError]=useState(''),[editor,setEditor]=useState(undefined),[assignStaff,setAssignStaff]=useState(false),[bulk,setBulk]=useState(false),[refs,setRefs]=useState(dummyRefs),[reload,setReload]=useState(0),[menu,setMenu]=useState(false),[section,setSection]=useState('home'),[preview,setPreview]=useState(null);
 const [academicYears,setAcademicYears]=useState([]);
  const [selectedAcademicYear,setSelectedAcademicYear]=useState('');
  const [academicYearError,setAcademicYearError]=useState('');
  const token=session?.token;const admin=!!me?.is_administrator;const directoryViewer=!!(me?.can_view_directory||admin);const sentinel=useRef(null);const tableScroll=useRef(null);const [mustChange,setMustChange]=useState(false);const [ownPassword,setOwnPassword]=useState(false);
  // ASYV_SIDEBAR_TOGGLE: remember whether the user hid the navigation rail.
  const [sidebarCollapsed,setSidebarCollapsed]=useState(()=>{try{return localStorage.getItem('asyv-sidebar')==='collapsed'}catch{return false}});
 const [topbarCollapsed,setTopbarCollapsed]=useState(()=>{try{return localStorage.getItem('asyv-topbar')==='collapsed'}catch{return false}});
  const toggleSidebar=()=>{if(typeof window!=='undefined'&&window.matchMedia('(max-width:960px)').matches){setMenu(v=>!v);return;}setSidebarCollapsed(v=>{const next=!v;try{localStorage.setItem('asyv-sidebar',next?'collapsed':'open')}catch{}return next;});};
 const closeMobileDrawer=()=>{setMenu(false)};
  const collapseSidebar=()=>{setMenu(false);setSidebarCollapsed(true);try{localStorage.setItem('asyv-sidebar','collapsed')}catch{}};
 const toggleTopbar=()=>setTopbarCollapsed(v=>{const next=!v;try{localStorage.setItem('asyv-topbar',next?'collapsed':'open')}catch{}return next});
  useEffect(()=>{
   if(!menu)return;
   const previousOverflow=document.body.style.overflow;
   const closeOnEscape=(event)=>{if(event.key==='Escape')setMenu(false)};
   document.body.style.overflow='hidden';
   window.addEventListener('keydown',closeOnEscape);
   return()=>{
    document.body.style.overflow=previousOverflow;
    window.removeEventListener('keydown',closeOnEscape);
   };
  },[menu]);
 useEffect(()=>{
  const desktop=()=>{if(window.matchMedia('(min-width:961px)').matches)setMenu(false)};
  window.addEventListener('resize',desktop);
  return()=>window.removeEventListener('resize',desktop);
 },[]);
 useEffect(()=>{
  const topbar=document.querySelector('.topbar');
  if(!topbar)return;
  const update=()=>document.documentElement.style.setProperty('--asyv-sticky-top',topbarCollapsed?'0px':`${Math.ceil(topbar.getBoundingClientRect().height)}px`);
  update();
  const observer=new ResizeObserver(update);
  observer.observe(topbar);
  window.addEventListener('resize',update);
  return()=>{
  observer.disconnect();
  window.removeEventListener('resize',update);
  };
 },[session,section,mustChange,topbarCollapsed]);
  useEffect(()=>{let live=true;setHrAccess(false);if(token&&!mustChange)api('hr/me/',{token}).then(()=>{if(live)setHrAccess(true)}).catch(()=>{});return()=>{live=false}},[token,mustChange]);
  // ASYV_HR_SINGLE_WORKSPACE_V1: use server-authorized dashboard roles.
 useEffect(()=>{
   let live=true;
   setHrSingleWorkspaceToken(null);
   if(!token||mustChange||!hrAccess||directoryViewer)return;
   api('registry/my-position-dashboards/',{token}).then(data=>{
     if(!live)return;
     const roles=data?.roles;
     if(data?.default_role==='human_resources'&&Array.isArray(roles)&&roles.length===1&&roles[0].key==='human_resources'){
       setHrSingleWorkspaceToken(token);
       setSection(previous=>previous==='human-resources'?'home':previous);
     }
   }).catch(()=>{});
   return()=>{live=false};
 },[token,mustChange,hrAccess,directoryViewer]);
 // Academic year is a UI filter, not a change to the institution's official active year.
  useEffect(()=>{
    if(!token){setAcademicYears([]);setSelectedAcademicYear('');return;}
    let cancelled=false;
    api('lfhs-reports/academic-years/',{token}).then(data=>{
      if(cancelled)return;
      const years=Array.isArray(data?.results)?data.results:[];
      setAcademicYears(years);
      setAcademicYearError('');
      setSelectedAcademicYear(previous=>years.some(y=>String(y.id)===String(previous))
        ? previous
        : String(data.current_id ?? ''));
    }).catch(err=>{if(!cancelled)setAcademicYearError(err.message)});
    return()=>{cancelled=true};
  },[token]);
 useEffect(()=>{if(!token)return;api('auth/me/',{token}).then(info=>{setMe(info);setMustChange(!!info.must_change_password)}).catch(()=>{setSession(null);setMe(null)})},[token]);
 useEffect(()=>{const t=setTimeout(()=>setQuery(typed),300);return()=>clearTimeout(t)},[typed]);

 useEffect(()=>{if(!token||!admin||mustChange)return;api('registry/references/',{token}).then(setRefs).catch(e=>setError(e.message))},[token,admin,reload,mustChange]);
 // ASYV directory: a single cursor per category/search, with stale-request protection.
 const directoryLoad=useRef(null);
 useEffect(()=>{
   let cancelled=false, pending=false, nextPage=1;
   setUsers([]);setCount(0);setLoading(false);setError('');
   if(!token||!directoryViewer||mustChange||section!=='people') {directoryLoad.current=null;return;}
   async function load(){
     if(cancelled||pending||nextPage===null)return;
     pending=true;const requested=nextPage;setLoading(true);
     try{
       const params=new URLSearchParams({category,page:String(requested),search:query});
       const res=await api(`registry/directory/?${params}`,{token});
       if(cancelled)return;
       if(!Array.isArray(res.results))throw new Error('Unexpected directory response.');
       setUsers(prev=>requested===1?res.results:[...prev,...res.results.filter(r=>!prev.some(p=>p.id===r.id))]);
       setCount(Number(res.count)||0);
       // DRF supplies next as a URL or null; never fetch beyond the final page.
       const n=typeof res.next==='number'?res.next:res.next?Number(new URL(res.next,window.location.origin).searchParams.get('page')):null;
       nextPage=res.results.length&&Number.isInteger(n)&&n>requested?n:null;
     }catch(e){if(!cancelled){nextPage=null;setError(e.message||'Unable to load directory. Use Refresh to retry.');}}
     finally{pending=false;if(!cancelled)setLoading(false);}
   }
   directoryLoad.current=load;load();
   return()=>{cancelled=true;if(directoryLoad.current===load)directoryLoad.current=null;};
 },[token,directoryViewer,mustChange,category,query,reload,section]);
 useEffect(()=>{
   if(section!=='people'||loading||error||users.length>=count||!sentinel.current)return;
   const ob=new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting))directoryLoad.current?.();},{root:tableScroll.current,rootMargin:'180px'});
   ob.observe(sentinel.current);return()=>ob.disconnect();
 },[section,loading,error,users.length,count,category,query,reload]);
 function signed(data){setSection(data.is_administrator?'program-performance':'home');setSession(data);setMe({user:data.user,is_administrator:data.is_administrator,can_view_directory:data.can_view_directory,can_manage_people:data.can_manage_people});setMustChange(!!data.must_change_password)}
 async function logout(){setSection('home');try{await api('auth/logout/',{token,method:'POST'})}catch{}setSession(null);setMe(null)}
 function refresh(){setReload(v=>v+1)}
 if(!session)return <WelcomeHome><Login onLogin={signed}/></WelcomeHome>;
 if(mustChange)return <WelcomeHome><ChangePassword token={token} required onDone={()=>setMustChange(false)}/></WelcomeHome>;
 const active=CAT.find(c=>c[0]===category)||CAT[0];
 const navigation=[
  ['PEOPLE MANAGEMENT', [['people', 'People Directory',Users]]],
  ['USER MANAGEMENT', [['accounts','User Accounts',UserCog]]],
  ['ACADEMIC ADMINISTRATION', [['academic-structure','Years, Terms, Grades & Families',CalendarDays],['leap-admin','LEAP Programs',Settings2],['departments','Departments & Positions',Building2]]],
  ['ACADEMIC MANAGEMENT', [['academic-management','Classes, Curriculum & Progress',BookOpen]]],
  ['ALUMNI ADMINISTRATION', [['alumni-catalog','Alumni Catalog',GraduationCap]]]
 ];
 const titleBySection={'visits':'Website Statistics','human-resources':'Human Resources','program-performance':'Programs Performance & Impact','home':'Home','accounts':'User Accounts','academic-structure':'Academic Structure','leap-admin':'LEAP Programs','departments':'Departments & Positions','academic-management':'Academic Management','alumni-catalog':'Alumni Catalog','lfhs-reports':'LFHS Reports'};
 const isPeople=section==='people';
 const selectSection=(next)=>{setSection(next);setMenu(false);setError('');if(next==='accounts'){setCategory('all');setTyped('');}else if(next==='people'){setCategory('students');setTyped('');}};
 const directoryHeader=section==='accounts'?'USER ACCOUNTS':'PEOPLE DIRECTORY';
 return <div className={'shell'+(sidebarCollapsed?' nav-collapsed':'')+(menu?' drawer-open':'')+(topbarCollapsed?' topbar-collapsed':'')}>
 {token&&<AIChat key={token} token={token}/>} 
 <aside id="primary-navigation" className={'sidebar'+(menu?' expanded':'')} aria-label="Primary navigation">
  <div className="brand"><div className="brand-main"><Logo size={34}/><div className="brand-text"><strong>ASYV MIS</strong><small>Agahozo-Shalom Youth Village</small></div></div><button type="button" className="sidebar-collapse" onPointerDown={e=>e.stopPropagation()} onClick={()=>{if(window.matchMedia('(max-width:960px)').matches)closeMobileDrawer();else collapseSidebar()}} aria-label={menu?'Close navigation':'Hide navigation rail'} aria-expanded={menu} title={menu?'Close navigation':'Hide navigation'}><ChevronLeft className="sidebar-collapse-desktop" size={18}/><X className="sidebar-collapse-mobile" size={20}/></button></div>
  <div className="nav-groups">
   <p className="nav-caption">OVERVIEW</p>
   <button type="button" className={'nav-link'+(section==='home'?' selected':'')} aria-current={section==='home'?'page':undefined} onClick={()=>selectSection('home')}><Home size={18}/><span>Home</span></button>
   {directoryViewer&&<button type="button" className={'nav-link'+(section==='people'?' selected':'')} aria-current={section==='people'?'page':undefined} onClick={()=>selectSection('people')}><Users size={18}/><span>People Directory</span></button>}
   {directoryViewer&&<button type="button" className={'nav-link'+(section==='program-performance'?' selected':'')} aria-current={section==='program-performance'?'page':undefined} onClick={()=>selectSection('program-performance')}><LayoutDashboard size={18}/><span>Programs Performance</span></button>}
   {directoryViewer&&<button type="button" className={'nav-link'+(section==='visits'?' selected':'')} aria-current={section==='visits'?'page':undefined} onClick={()=>selectSection('visits')}><ChartColumn size={18}/><span>Website Statistics</span></button>}
   {hrAccess&&<button type="button" className={'nav-link'+(section==='lfhs-reports'?' selected':'')} aria-current={section==='lfhs-reports'?'page':undefined} onClick={()=>selectSection('lfhs-reports')}><FileText size={18}/><span>LFHS Reports</span></button>}
   {hrAccess&&<button type="button" className={'nav-link'+(section==='human-resources'?' selected':'')} aria-current={section==='human-resources'?'page':undefined} onClick={()=>selectSection('human-resources')}><BookOpen size={18}/><span>Human Resources</span></button>}
   {admin&&<>
    <p className="nav-caption">ADMINISTRATION</p>
    <button type="button" className={'nav-link'+(section==='accounts'?' selected':'')} aria-current={section==='accounts'?'page':undefined} onClick={()=>selectSection('accounts')}><UserCog size={18}/><span>User Accounts</span></button>
    <button type="button" className={'nav-link'+(section==='academic-structure'?' selected':'')} aria-current={section==='academic-structure'?'page':undefined} onClick={()=>selectSection('academic-structure')}><CalendarDays size={18}/><span>Academic Structure</span></button>
    <button type="button" className={'nav-link'+(section==='leap-admin'?' selected':'')} aria-current={section==='leap-admin'?'page':undefined} onClick={()=>selectSection('leap-admin')}><Settings2 size={18}/><span>LEAP Programs</span></button>
    <button type="button" className={'nav-link'+(section==='departments'?' selected':'')} aria-current={section==='departments'?'page':undefined} onClick={()=>selectSection('departments')}><Building2 size={18}/><span>Departments &amp; Positions</span></button>
    <button type="button" className={'nav-link'+(section==='academic-management'?' selected':'')} aria-current={section==='academic-management'?'page':undefined} onClick={()=>selectSection('academic-management')}><BookOpen size={18}/><span>Academic Management</span></button>
    <button type="button" className={'nav-link'+(section==='alumni-catalog'?' selected':'')} aria-current={section==='alumni-catalog'?'page':undefined} onClick={()=>selectSection('alumni-catalog')}><GraduationCap size={18}/><span>Alumni Catalog</span></button>
   </>}
  </div>
  <div className="side-bottom">
   <ThemeToggle/>
   <p className="muted">{me?.user?.names||me?.user?.email||'Signed in'}</p>
   <button type="button" className="nav-link" onClick={logout}><LogOut size={18}/><span>Sign out</span></button>
  </div>
 </aside>
 {menu&&<button type="button" className="mobile-shade" onClick={()=>setMenu(false)} aria-label="Close navigation"/>}
 <div className="main"><header className="topbar"><div className="top-ident"><button type="button" className="mobile-menu iconbutton" onClick={toggleSidebar} aria-label="Toggle navigation" aria-controls="primary-navigation" aria-expanded={menu}><Menu size={22}/></button><div><strong>{section==='people'?'People Directory':titleBySection[section]||'Home'}</strong><span>ASYV Management Information System</span></div><OnlineUsers key={token} token={token} canList={directoryViewer}/></div><div className="top-account"><div className="asyv-year-person"><span className="asyv-person-name">{me?.user?.names||me?.user?.email||'User'}</span><label className="asyv-year-picker"><span>Academic year</span><select aria-label="Academic year" value={selectedAcademicYear} onChange={e=>setSelectedAcademicYear(e.target.value)} disabled={!academicYears.length}><option value="">{academicYearError?'Academic years unavailable':academicYears.length?'Select academic year':'Loading academic years…'}</option>{academicYears.map(y=><option key={y.id} value={String(y.id)}>{y.name}{y.is_current?' (Current)':''}</option>)}</select></label></div><ThemeToggle/><button className="button outline small" onClick={()=>setOwnPassword(true)}>Change password</button><button className="iconbutton" onClick={logout} title="Sign out"><LogOut size={18}/></button><button type="button" className="topbar-hide iconbutton" onClick={toggleTopbar} aria-label="Hide top navigation" title="Hide top navigation"><ChevronDown size={19}/></button></div></header>
 {topbarCollapsed&&<button type="button" className="topbar-reveal iconbutton" onClick={toggleTopbar} aria-label="Show top navigation" title="Show top navigation"><ChevronDown size={19} style={{transform:'rotate(180deg)'}}/></button>}
 {/* ASYV_HR_DASHBOARD_NAV_V2 */}
 {hrAccess&&!(hrSingleWorkspaceToken===token&&section==='home')&&['home','program-performance','lfhs-reports','human-resources'].includes(section)&&<nav className="asyv-hr-dashboard-nav" aria-label="Dashboard workspaces" style={{display:'flex',flexWrap:'wrap',gap:8,padding:'10px 16px',alignItems:'center'}}>
 <button type="button" className={'button '+(section==='human-resources'?'outline':'primary')} onClick={()=>selectSection(section==='human-resources'?hrReturn.current:section==='program-performance'?'program-performance':'home')}> <BookOpen size={17}/> Dashboard</button>
 <button type="button" className={'button '+(section==='human-resources'?'primary':'outline')} aria-current={section==='human-resources'?'page':undefined} onClick={()=>{if(section!=='human-resources'){hrReturn.current=section;selectSection('human-resources')}}}><Users size={17}/> Human Resources</button>
 </nav>}
 {section!=='home'&&section!=='human-resources'&&<div className="asyv-back-home-area">
  <button type="button" className="asyv-back-home" onClick={()=>selectSection('home')} aria-label="Back to Home">← Back to Home</button>
 </div>}
 {section==='people'&&<nav className="asyv-people-boxes" aria-label="People directory categories">{CAT.map(([key,text,Icon])=><button type="button" key={key} className={'asyv-people-tab '+(category===key?'selected':'')} aria-current={category===key?'page':undefined} onClick={()=>{setCategory(key);setTyped('')}}><Icon size={17} aria-hidden="true"/><span>{text}</span></button>)}</nav>}
 
 <div className="content">
   {section==='visits'&&directoryViewer?<VisitStatistics token={token}/>:section==='human-resources'?<HRWorkspace token={token}/>:section==='program-performance'&&directoryViewer?<ProgramPerformance token={token} department="overview" onBack={()=>selectSection('home')}/>:section==='home'?<PositionDashboard hrAccess={hrAccess} token={token} userName={me?.user?.names} isAdmin={!!admin} academicYearId={selectedAcademicYear} onNavigate={selectSection}/>:section==='lfhs-reports'?<LFHSReportsHub accessToken={token} apiBase="/api/lfhs-reports/" academicYearId={selectedAcademicYear} />:isPeople?<>
 <div className="page-head"><div><p className="section-overline">{directoryHeader}</p><h1>{section==='accounts'?'User Accounts':active[1]}</h1><p className="muted">{section==='accounts'?'Browse existing user accounts and open profiles. Account roles and login permissions remain enforced by the backend.':'One person can belong to several institutional categories and departments.'}</p></div>{admin&&<div className="page-actions"><button className="button outline" onClick={()=>setBulk(true)}><Upload size={17}/>Bulk Excel</button><button className="button primary" onClick={()=>setEditor(null)}><Plus size={18}/>Register person</button></div>}</div>
 {error&&<div className="err" onClick={()=>setError('')}>{error} ×</div>}
 {directoryViewer?<section className="panel"><div className="toolbar"><div className="searchbox"><Search size={19}/><input placeholder={category==='guardians'?'Search guardians or their students by name or registration number…':'Search by name, registration, family, class, program or department…'} value={typed} onChange={e=>setTyped(e.target.value)}/></div><button className="iconbutton" title="Refresh" onClick={refresh}><RefreshCw size={19}/></button></div><p className="resultline">{count} matching people · 30 loaded per request · Scroll for more</p><DirectoryTable category={category} users={users} count={count} loading={loading} sentinel={sentinel} tableScroll={tableScroll} onEdit={setEditor} onView={setPreview} canEdit={admin}/></section>:<section className="panel profile-note"><ShieldCheck/>Directory management is available to authorized administrators.</section>}
 </>:admin?<>
 {!['departments','academic-structure','leap-admin'].includes(section)&&<div className="page-head"><div><p className="section-overline">SCHOOL ADMINISTRATION</p><h1>{titleBySection[section]}</h1></div></div>}
 {['departments','academic-structure','leap-admin'].includes(section)&&<nav className="asyv-admin-quick-nav" aria-label="School administration sections">
  {[
   ['departments','Departments & Positions',Building2],
   ['academic-structure','Academic Structure',CalendarDays],
   ['leap-admin','LEAP Programs',Settings2],
  ].map(([target,title,Icon])=><button type="button" key={target} className={'asyv-admin-quick-link '+(section===target?'selected':'')} aria-current={section===target?'page':undefined} onClick={()=>selectSection(target)}><Icon size={18}/><span>{title}</span></button>)}
 </nav>}
 {section==='accounts'&&<AccountManagement token={token}/>}
 {section==='academic-structure'&&<AdminPanel key="academic" section="academic" token={token} onChanged={refresh} onOpenBulk={()=>setBulk(true)}/>}
 {section==='leap-admin'&&<AdminPanel key="leap" section="leap" token={token} onChanged={refresh} onOpenBulk={()=>setBulk(true)}/>}
 {section==='departments'&&<AdminPanel key="departments" section="departments" token={token} onChanged={refresh} onOpenBulk={()=>setBulk(true)}/>}
 {section==='academic-management'&&<AcademicManagement token={token}/>}
 {section==='alumni-catalog'&&<AlumniCatalogPanel token={token}/>}
 </>:<section className="panel profile-note"><ShieldCheck/>Administrator access is required.</section>}
 </div>
 <footer className="asyv-app-footer" role="contentinfo">
  <div className="asyv-app-footer-inner">
   <div className="asyv-app-footer-brand"><Logo size={30}/><div><strong>ASYV Management Information System</strong><span>Agahozo-Shalom Youth Village</span></div></div>
   <p className="asyv-app-footer-note">One connected workspace for academics, student wellbeing, library services and career resources.</p>
   <p className="asyv-app-footer-copy">© {new Date().getFullYear()} ASYV MIS. All rights reserved.</p>
  </div>
 </footer>
 </div>
 {ownPassword&&<ChangePassword token={token} onDone={()=>setOwnPassword(false)} onCancel={()=>setOwnPassword(false)}/>}
 {preview&&<PersonPreview person={preview} category={category} canEdit={admin} onClose={()=>setPreview(null)} onEdit={p=>{setPreview(null);setAssignStaff(false);setEditor(p)}} onAssignStaff={p=>{setPreview(null);setAssignStaff(true);setEditor(p)}}/>}
 {editor!==undefined&&<PersonForm category={category} initial={editor} assignStaff={assignStaff} refs={refs} token={token} onClose={()=>{setEditor(undefined);setAssignStaff(false)}} onSaved={()=>{setEditor(undefined);setAssignStaff(false);refresh()}}/>}
 {bulk&&<BulkModal category={category} token={token} onClose={()=>setBulk(false)} onDone={refresh}/>}
 </div>;
}
