import React, {useEffect, useState} from 'react';
import {BookOpen, Building2, GraduationCap, LibraryBig, ClipboardList, Users, ArrowRight, X, ShieldCheck, Heart} from 'lucide-react';
import './WelcomeHome.css';

const VALUES = [
 ['Commitment', 'Embrace the mission and go the extra mile.'],
 ['Respect', 'Be considerate and mindful of others and the environment.'],
 ['Role Model', 'Live and lead by example in a positive way.'],
 ['Interest of Child', 'Base every decision on how it impacts the child.'],
 ['Support', 'Help and encourage one another.'],
 ['Integrity', 'Always be honest with yourself and others and act accordingly.'],
 ['Learning Community', 'Seek and maximize opportunities for growth and development.'],
];
const Logo=()=> <img src="/asyv-logo.webp" alt="Agahozo-Shalom Youth Village"/>;
export default function WelcomeHome({children}) {
 const [showLogin,setShowLogin]=useState(false);
 useEffect(()=>{if(!showLogin)return;const handle=(e)=>{if(e.key==='Escape')setShowLogin(false)};window.addEventListener('keydown',handle);return()=>window.removeEventListener('keydown',handle)},[showLogin]);
 return <div className="asyv-welcome">
  <header className="asyv-welcome-header"><div className="asyv-welcome-brand"><Logo/><div><strong>ASYV MIS</strong><span>Agahozo-Shalom Youth Village</span></div></div><button type="button" className="asyv-welcome-signin" onClick={()=>setShowLogin(true)}>Staff sign in <ArrowRight size={17}/></button></header>
  <main>
   <section className="asyv-welcome-hero"><div className="asyv-welcome-copy"><p className="asyv-welcome-eyebrow">Learn adapt lead</p><h1>Thriving futures start here.</h1><p>A safe, nurturing environment where young people grow into empowered, self-reliant leaders. One connected place for school academics, reporting, library services and career resources.</p><div className="asyv-welcome-buttons"><button type="button" className="asyv-welcome-primary" onClick={()=>setShowLogin(true)}>Login to your account <ArrowRight size={18}/></button><a href="#core-values" className="asyv-welcome-secondary">Explore our values</a></div></div></section>
   <section id="core-values" className="asyv-welcome-values"><div className="asyv-welcome-sectionhead"><p>THE AGHOZO-SHALOM SPIRIT</p><h2>Our core values</h2><span>Our values guide how we work together and put the best interests of every child first.</span></div><div className="asyv-welcome-grid">{VALUES.map(([title,description],i)=><article className="asyv-welcome-value" key={title}><div className="asyv-welcome-num">{String(i+1).padStart(2,'0')}</div><h3>{title}</h3><p>{description}</p></article>)}</div></section>
  </main><footer className="asyv-welcome-footer">Agahozo-Shalom Youth Village · Integrated Management Information System</footer>
  {showLogin&&<div className="asyv-welcome-overlay" onMouseDown={e=>{if(e.target===e.currentTarget)setShowLogin(false)}}><div className="asyv-welcome-modal" role="dialog" aria-modal="true" aria-label="Sign in to ASYV MIS"><button className="asyv-welcome-close" type="button" onClick={()=>setShowLogin(false)} aria-label="Close login"><X size={22}/></button>{children}</div></div>}
 </div>;
}

export function DashboardHome({userName,isAdmin,onNavigate,children}){
 const services=[
  {title:'LFHS Reports',description:'Teaching, sub-departments, homeroom, CRC and library reporting.',icon:ClipboardList,to:'lfhs-reports'},
  ...(isAdmin?[{title:'Programs Performance & Impact',description:'Executive overview, Healthy Living, School and Student Life departmental dashboards.',icon:Building2,to:'program-performance'}]:[]),
  ...(isAdmin?[
   {title:'Academic Management',description:'Classes, subjects, teacher assignments and content coverage.',icon:BookOpen,to:'academic-management'},
   {title:'People Directory',description:'Students, alumni, staff and guardians.',icon:Users,to:'people'},
   {title:'Departments & Positions',description:'Manage departments and staff positions.',icon:Building2,to:'departments'},
   {title:'Academic Structure & Families',description:'Manage academic years, terms, grades, families, levels and combinations.',icon:GraduationCap,to:'academic-structure'},
   {title:'LEAP Programs',description:'Manage EPs, clubs, sports and other LEAP programs.',icon:BookOpen,to:'leap-admin'},
   {title:'Alumni Catalog',description:'Alumni information and related records.',icon:GraduationCap,to:'alumni-catalog'},
   {title:'User Accounts',description:'Accounts and access administration.',icon:ShieldCheck,to:'accounts'},
  ]:[])
 ];
 return <div className="asyv-dashboard-home"><section className="asyv-dash-hero"><div><p className="asyv-welcome-eyebrow">YOUR ASYV WORKSPACE</p><h1>Welcome{userName?`, ${userName}`:''}</h1><p>Our learning community, connected. Choose a workspace below to continue your work.</p></div><div className="asyv-dash-hero-symbol"><Logo/></div></section>{children}<div className="asyv-dash-title"><h2>My workspaces</h2><p>Available modules are controlled by your assigned permissions.</p></div><div className="asyv-dash-grid">{services.map(({title,description,icon:Icon,to})=><button key={to} type="button" className="asyv-dash-card" onClick={()=>onNavigate(to)}><span className="asyv-dash-card-icon"><Icon size={25}/></span><strong>{title}</strong><span>{description}</span><span className="asyv-dash-go">Open workspace <ArrowRight size={15}/></span></button>)}</div><section className="asyv-dash-values"><Heart size={20}/><p><strong>Our commitment:</strong> Respect · Support · Integrity · Learning Community</p></section></div>;
}
