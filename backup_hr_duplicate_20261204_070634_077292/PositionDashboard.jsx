import HRWorkspace from './HRWorkspace';
import FamilyMotherDashboard from './FamilyMotherDashboard';
import AcademicPerformanceReports from './AcademicPerformanceReports';
import TeachingWorkspace from './TeachingWorkspace';
import BatchTable from './BatchTable';
import ProgramPerformance from './ProgramPerformance';
import LibraryDashboard from './LibraryDashboard';
import React,{useEffect,useState} from 'react';
import {api} from './api';
import {DashboardHome} from './WelcomeHome';
import AttendanceWorkspace from './AttendanceWorkspace';
import {BookOpen,Building2,ClipboardList,HeartHandshake,HeartPulse,ShieldCheck,Stethoscope,Users,GraduationCap,RefreshCw} from 'lucide-react';
import './PositionDashboard.css';

const DASHBOARDS={
  human_resources:{title:'Human Resources',subtitle:'Staff registration, leave management and employee services',Icon:Users,modules:[]},
  family_mother:{title:'Family Mother Dashboard',subtitle:'My families, members and attendance',Icon:HeartHandshake,modules:[]},
  lfhs_teacher:{title:'Teacher Dashboard',subtitle:'Teaching assignments and weekly reporting',Icon:BookOpen,modules:[]},
  lfhs_hod:{title:'Head of Department Dashboard',subtitle:'Department members and reporting',Icon:Users,modules:[]},
  lfhs_librarian:{title:'LFHS Librarian',subtitle:'Library inventory, lending and reports',Icon:BookOpen,modules:[]},
  school_leadership:{title:'School Administrator & Principal',subtitle:'School operations and academic leadership',Icon:GraduationCap,
    modules:[['Departments & Positions','Staff, departments and roles','departments',Building2],['People Directory','Students, staff, alumni and guardians','people',Users],['Academic Structure & Families','Years, terms, levels, cohorts and families','academic-structure',GraduationCap],['User Accounts','Accounts and approved access controls','accounts',ShieldCheck],['Academic Classes','Class subjects and teacher assignments','academic-management',BookOpen],['LFHS Reports','Teaching, content coverage, assessments and school reports','lfhs-reports',ClipboardList]],
    attendance:'class',summary:'class',performance:'school_supervision',performanceDepartments:[['academics','Academics (LFHS)'],['crc','Career Resource Center']]},
  student_support:{title:'Student Life & Psychosocial',subtitle:'Family-based daily attendance and coordinated student support',Icon:HeartHandshake,
    modules:[],attendance:'family',summary:'family',performance:'student_support',planned:['Confidential counseling cases and referrals require a separate authorized module']},
  ceo:{title:'CEO',subtitle:'Village-wide program oversight and reporting',Icon:Building2,
    modules:[['LFHS Reports','School and institutional weekly reports','lfhs-reports',ClipboardList],['People Directory','Students, staff, alumni and guardians','people',Users]],summary:'both',performance:'overview'},
  program_director:{title:'Program Director',subtitle:'Overall program coordination and attendance oversight',Icon:Building2,
    modules:[['LFHS Reports','School and institutional weekly reports','lfhs-reports',ClipboardList],['People Directory','Students, staff, alumni and guardians','people',Users]],summary:'both',performance:'overview'},
  health_living_director:{title:'Health and Living Director',subtitle:'Supervision of Clinic and Public Health',Icon:HeartPulse,
    modules:[],performance:'healthy_living',performanceDepartments:[['clinic','Clinic'],['public_health','Public Health']]},
  student_life_director:{title:'Student Life Director',subtitle:'Supervision of Parental Wholeness / Residential Care and LEAP',Icon:HeartHandshake,
    modules:[],summary:'family',performance:'student_life_supervision',performanceDepartments:[['student_support','Parental Wholeness / Residential Care'],['leap','LEAP']]},
  health_nurse:{title:'Health Nurse',subtitle:'Clinic visits, referrals, emergencies and follow-ups',Icon:Stethoscope,modules:[],performance:'clinic'},
  public_health_officer:{title:'Public Health Officer',subtitle:'Public health, Life Skills, hygiene and nutrition',Icon:HeartPulse,modules:[],performance:'public_health'},
  leap_coordinator:{title:'LEAP Coordinator',subtitle:'EP, club and sport attendance per program',Icon:BookOpen,modules:[],performance:'leap'},
  crc_lead:{title:'Career Resources Centre',subtitle:'Career guidance, scholarships and transitions',Icon:GraduationCap,modules:[],performance:'crc'}
};
const today=()=>{const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`};

function AttendanceSummary({token,scope}){
 const [day,setDay]=useState(today()),[report,setReport]=useState(null),[error,setError]=useState('');
 useEffect(()=>{let live=true;setReport(null);setError('');api(`registry/attendance/summary/?date=${day}`,{token}).then(v=>{if(live)setReport(v)}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[token,day]);
 const contexts=report?.contexts||{};
 return <section className="pd-summary-wrap"><h3>Daily attendance overview</h3><div className="pd-summary-filter"><label htmlFor="pd-summary-day">Attendance date</label><input id="pd-summary-day" type="date" value={day} max={today()} onChange={e=>setDay(e.target.value)}/></div>
 {error&&<p className="position-dash-warning">{error}</p>}
 {(scope==='both'?['family','class']:[scope]).map(m=>contexts[m]&&<div key={m} className="pd-summary-wrap"><h3>{m==='family'?'Family attendance':'Academic class attendance'}</h3><div className="pd-summary-grid">{[['present','Present'],['absent','Absent'],['excused','Excused'],['recorded','Recorded']].map(([key,label])=><div key={key}><strong>{contexts[m].totals[key]}</strong><span>{label}</span></div>)}</div><div className="pd-summary-list"><BatchTable><thead><tr><th>{m==='family'?'Family':'Class'}</th><th>Present</th><th>Absent</th><th>Excused</th></tr></thead><tbody>{contexts[m].groups.map(g=><tr key={g.scope}><td>{g.name}</td><td>{g.present}</td><td>{g.absent}</td><td>{g.excused}</td></tr>)}{!contexts[m].groups.length&&<tr><td colSpan="4">No attendance recorded for this date.</td></tr>}</tbody></BatchTable></div></div>)}
 </section>;
}

export default function PositionDashboard({token,userName,isAdmin,onNavigate,academicYearId,hrAccess}){
 const teachingApi=React.useMemo(()=>(endpoint,method='GET',body)=>api('lfhs-reports/'+endpoint,{token,method,body}),[token]);
 const [data,setData]=useState(null),[active,setActive]=useState(''),[workspace,setWorkspace]=useState('');
 const [error,setError]=useState(''),[busy,setBusy]=useState(false);
 async function reload(){setBusy(true);setError('');try{const d=await api('registry/my-position-dashboards/',{token});setData(d);setActive(p=>d.roles?.some(r=>r.key===p)?p:(d.default_role||''));setWorkspace(previous=>{if(previous)return previous;const primary=d.roles?.find(r=>r.key===d.default_role)||d.roles?.[0];const cfg=primary&&DASHBOARDS[primary.key];return primary?.key==='lfhs_librarian'?'library':cfg?.performance?'performance':'';});}catch(e){setError(e.message)}finally{setBusy(false)}}
 useEffect(()=>{if(token)reload()},[token]);
 // The superuser sees the SAME original dashboard, not a replacement/switcher.
 if(data?.is_superuser) return <DashboardHome userName={userName} isAdmin={isAdmin} onNavigate={onNavigate}><AcademicPerformanceReports token={token} academicYearId={academicYearId}/></DashboardHome>;
 const config=DASHBOARDS[active];
 if(active==='lfhs_librarian' && workspace==='library') return <><nav aria-label="Library workspaces" style={{display:'flex',gap:8,flexWrap:'wrap',padding:'8px 0'}}>{hrAccess&&<button type="button" className="button outline" onClick={()=>onNavigate('human-resources')}>Human Resources</button>}</nav><LibraryDashboard token={token} onBack={()=>setWorkspace('')}/></>;
 const role=data?.roles?.find(r=>r.key===active);
 if(workspace && config?.attendance===workspace) return <AttendanceWorkspace token={token} mode={workspace} academicYearId={academicYearId} onBack={()=>setWorkspace('')}/>;
 if(workspace.startsWith('performance:') && config?.performanceDepartments?.some(([key])=>key===workspace.slice(12))) return <ProgramPerformance token={token} department={workspace.slice(12)} onBack={()=>setWorkspace('')}/>;
 if(workspace==='performance' && config?.performance) return <ProgramPerformance token={token} department={config.performance} onBack={()=>setWorkspace('')}/>;
 return <div className="position-dash">
  <div className="position-dash-hero"><div><small>ASYV MIS · POSITION DASHBOARD</small><h1>Welcome{userName?`, ${userName}`:''}</h1><p>{role?`${config?.title} · ${role.department}`:'Your staff workspace'}</p></div><button type="button" onClick={reload} disabled={busy} className="position-dash-refresh"><RefreshCw size={16}/>{busy?'Loading…':'Refresh'}</button></div>
  {error&&<div className="position-dash-warning" role="alert">Cannot load assigned positions: {error}</div>}
  {!data&&!error&&<p>Loading dashboard assignments…</p>}
  {data&&!data.roles?.length&&<section className="position-dash-empty"><h2>No position dashboard assigned</h2><p>Ask the administrator to assign an active staff position in People Directory. Your access has not been changed.</p></section>}
  {!!data?.roles?.length&&<>
   {data.roles.length>1&&<div className="position-dash-switch"><label htmlFor="pd-switch">Dashboard</label><select id="pd-switch" value={active} onChange={e=>{setActive(e.target.value);setWorkspace('')}}>{data.roles.map(r=><option value={r.key} key={r.key}>{r.label} · {r.department}</option>)}</select></div>}
   <div className="position-dash-intro">{config&&<div className="position-dash-roleicon"><config.Icon size={23}/></div>}<div><h2>{config?.title}</h2><p>{config?.subtitle}</p></div></div>
   {['ceo','program_director','school_leadership'].includes(active)&&<AcademicPerformanceReports token={token} academicYearId={academicYearId}/>}
   {active==='lfhs_librarian'&&<div className="position-dash-grid"><button className="position-dash-card" onClick={()=>setWorkspace('library')}><BookOpen size={24}/><strong>Open LFHS Library</strong><span>Inventory, circulation and reports</span></button>{hrAccess&&<button type="button" className="position-dash-card" onClick={()=>onNavigate('human-resources')}><strong>Human Resources</strong><span>Staff directory and leave services</span></button>}</div>}
   {/* ASYV_MAMA_WORKSPACE_V1 */}
   {active==='family_mother'&&<FamilyMotherDashboard token={token}/>}
   {/* ASYV_HR_POSITION_DASHBOARD_V1 */}
   {active==='human_resources'&&<HRWorkspace key="human-resources" token={token}/>}
   {/* ASYV_TEACHING_WORKSPACE_V1 */}
   {['lfhs_teacher','lfhs_hod'].includes(active)&&<TeachingWorkspace key={active} api={teachingApi} academicYearId={academicYearId} mode={active==='lfhs_hod'?'hod':'teacher'}/>}
   {config?.attendance&&<><h3>Attendance registration</h3><div className="position-dash-grid"><button className="position-dash-card" type="button" onClick={()=>setWorkspace(config.attendance)}><ClipboardList size={24}/><strong>{config.attendance==='family'?'Record attendance by family':'Record attendance by academic class'}</strong><span>Choose date, select {config.attendance==='family'?'family':'class'}, mark students individually and save</span><span className="position-dash-action">Open attendance</span></button></div></>}
   {config?.performance&&<><h3>Program performance & impact</h3><div className="position-dash-grid"><button className="position-dash-card" onClick={()=>setWorkspace('performance')}><ClipboardList size={24}/><strong>{config.performance==='overview'?'Open Executive Dashboard':'Open Performance Dashboard'}</strong><span>Prototype-style targets, eight-week trends, action tracker and authorized departmental records.</span><span className="position-dash-action">Open dashboard</span></button></div></>}
   {!!config?.performanceDepartments?.length&&<><h3>Supervised subdepartments</h3><div className="position-dash-grid">{config.performanceDepartments.map(([key,label])=><button key={key} type="button" className="position-dash-card" onClick={()=>setWorkspace(`performance:${key}`)}><ClipboardList size={24}/><strong>{label}</strong><span>Performance indicators, graphs, operational activities, actions and reflections.</span><span className="position-dash-action">Open dashboard</span></button>)}</div></>}
   {!!config?.modules?.length&&<><h3>Workspaces</h3><div className="position-dash-grid">{config.modules.filter(([, , route])=>route==='lfhs-reports'||(route==='people'&&data.can_view_directory)||!!data.can_manage_school).map(([title,description,route,Icon])=><button key={route} className="position-dash-card" onClick={()=>onNavigate(route)}><Icon size={24}/><strong>{title}</strong><span>{description}</span><span className="position-dash-action">Open workspace</span></button>)}</div></>}
   {config?.summary&&<AttendanceSummary token={token} scope={config.summary}/>}
   {config?.planned?.length>0&&<><h3>Planned modules</h3><div className="position-dash-grid">{config.planned.map(title=><article key={title} className="position-dash-card position-dash-planned"><ShieldCheck size={22}/><strong>{title}</strong><span>Not yet enabled — no confidential case or patient details are exposed here.</span></article>)}</div></>}
  </>}
 </div>;
}
