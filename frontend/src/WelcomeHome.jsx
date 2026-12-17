import React,{useEffect,useState} from 'react';
import {BookOpen, Building2, GraduationCap, LibraryBig, ClipboardList, Users, ArrowRight, X, ShieldCheck, Heart, HeartHandshake, Compass, Leaf, GraduationCap as Cap, ChevronRight} from 'lucide-react';
import backgroundVideo from './image/asyv-bg-video.mp4';
import graduationImage from './image/graduation.jpg';
import graduationImageOne from './image/graduation1.jpg';
import studentImage from './image/student.jpg';
import './WelcomeHome.css';
import {ThemeToggle} from './theme.jsx';

const VALUES = [
 ['Commitment', 'Embrace the mission and go the extra mile.'],
 ['Respect', 'Be considerate and mindful of others and the environment.'],
 ['Role Model', 'Live and lead by example in a positive way.'],
 ['Interest of Child', 'Base every decision on how it impacts the child.'],
 ['Support', 'Help and encourage one another.'],
 ['Integrity', 'Always be honest with yourself and others and act accordingly.'],
 ['Learning Community', 'Seek and maximize opportunities for growth and development.'],
];

const NAV = [
 ['#home', 'Home'],
 ['#about', 'About'],
 ['#workspaces', 'Workspaces'],
 ['#core-values', 'Our values'],
];

const HIGHLIGHTS = [
 { icon: GraduationCap, title: 'Academic excellence', text: 'Curriculum, assessment, reporting and national results for every learner.' },
 { icon: HeartHandshake, title: 'Student wellbeing', text: 'Attendance, family support and residential care in one coordinated view.' },
 { icon: LibraryBig, title: 'Library & resources', text: 'Inventory, circulation and reading support for the whole village.' },
 { icon: Compass, title: 'Guidance & opportunity', text: 'Alumni, careers and scholarship pathways beyond graduation.' },
];

const GLANCE = [
 { value: 'One', label: 'Connected village platform' },
 { value: '7', label: 'Core values we live by' },
 { value: '360°', label: 'View of every learner' },
 { value: '24 / 7', label: 'Access for authorized staff' },
];

const Logo = () => <img src="/asyv-logo.webp" alt="Agahozo-Shalom Youth Village" />;

export default function WelcomeHome({children}) {
 const [showLogin, setShowLogin] = useState(false);
 const [scrolled, setScrolled] = useState(false);
 useEffect(() => { if (!showLogin) return; const handle = (e) => { if (e.key === 'Escape') setShowLogin(false); }; window.addEventListener('keydown', handle); return () => window.removeEventListener('keydown', handle); }, [showLogin]);
 useEffect(() => { const onScroll = () => setScrolled(window.scrollY > 24); onScroll(); window.addEventListener('scroll', onScroll, { passive: true }); return () => window.removeEventListener('scroll', onScroll); }, []);
 useEffect(() => {
  const nodes = document.querySelectorAll('.asyv-welcome [data-reveal]');
  if (!('IntersectionObserver' in window)) { nodes.forEach((n) => n.classList.add('is-visible')); return; }
  const io = new IntersectionObserver((entries) => {
   entries.forEach((entry) => { if (entry.isIntersecting) { entry.target.classList.add('is-visible'); io.unobserve(entry.target); } });
  }, { threshold: 0.15, rootMargin: '0px 0px -8% 0px' });
  nodes.forEach((n) => io.observe(n));
  return () => io.disconnect();
 }, []);
 return <div className="asyv-welcome">
  <header className={'asyv-welcome-header' + (scrolled ? ' is-scrolled' : '')}>
   <a className="asyv-welcome-brand" href="#home" aria-label="ASYV MIS home">
    <Logo/><div className="asyv-welcome-brandtext"><strong>ASYV&nbsp;MIS</strong><span>Learning Community</span></div>
   </a>
   <nav className="asyv-welcome-nav" aria-label="Main navigation">
    {NAV.map(([href, label]) => <a key={href} href={href}>{label}</a>)}
   </nav>
   <ThemeToggle showLabel={false}/>
   <button type="button" className="asyv-welcome-signin" onClick={() => setShowLogin(true)}>Staff sign in</button>
  </header>

  <main>
   {/* ---------- Hero ---------- */}
   <section id="home" className="asyv-welcome-hero">
    <video
     className="asyv-welcome-video"
     autoPlay
     loop
     muted
     playsInline
     aria-hidden="true"
     poster={graduationImage}
     onError={e => e.currentTarget.classList.add('is-unavailable')}
    >
     <source src={backgroundVideo} type="video/mp4"/>
    </video>
    <div className="asyv-welcome-hero-inner">
     <p className="asyv-welcome-eyebrow"><span className="asyv-welcome-rule"/><span className="asyv-welcome-eyebrow-text">Rwanda · Rwamagana</span><span className="asyv-welcome-rule asyv-welcome-rule-right"/></p>
     <h1>Agahozo&#8209;Shalom</h1>
     <p className="asyv-welcome-lede">A village where young people grow into confident, self&#8209;reliant leaders.</p>
     <div className="asyv-welcome-buttons">
      <button type="button" className="asyv-welcome-primary" onClick={() => setShowLogin(true)}>Enter the platform</button>
      <a href="#about" className="asyv-welcome-secondary">Discover our story <ChevronRight size={15}/></a>
     </div>
    </div>
    <a className="asyv-welcome-scroll" href="#about" aria-label="Scroll to content">
     <span>Scroll</span><i aria-hidden="true"/>
    </a>
   </section>

   {/* ---------- At a glance ---------- */}
   <section className="asyv-welcome-glance" aria-label="ASYV MIS at a glance">
    {GLANCE.map(({ value, label }, i) => (
     <div className="asyv-welcome-glance-item" key={label} data-reveal style={{'--d': (i * 90) + 'ms'}}>
      <strong>{value}</strong>
      <span>{label}</span>
     </div>
    ))}
   </section>

   {/* ---------- About ---------- */}
   <section id="about" className="asyv-welcome-about">
    <div className="asyv-welcome-about-media" data-reveal>
     <img
      src={studentImage}
      alt="ASYV students gathered together at a community event"
      loading="lazy"/>
     <div className="asyv-welcome-about-caption"><span>Learning</span><strong>Community in action</strong></div>
    </div>
    <div className="asyv-welcome-about-copy">
     <p className="asyv-welcome-eyebrow asyv-welcome-eyebrow-left" data-reveal>Welcome to ASYV MIS</p>
     <h2 data-reveal style={{'--d':'60ms'}}>A place to learn, gather and grow together.</h2>
     <p className="asyv-welcome-lead" data-reveal style={{'--d':'120ms'}}>ASYV MIS brings the many parts of village life into a single, dependable workspace. Staff plan and report, teachers track learning, families stay connected and leadership sees the full picture — all in real time.</p>
     <ul className="asyv-welcome-about-list">
      {HIGHLIGHTS.map(({ icon: Icon, title, text }, i) => (
       <li key={title} data-reveal style={{'--d': (i * 70) + 'ms'}}>
        <span className="asyv-welcome-about-icon"><Icon size={18}/></span>
        <div><strong>{title}</strong><p>{text}</p></div>
       </li>
      ))}
     </ul>
     <button type="button" className="asyv-welcome-ghost" onClick={() => setShowLogin(true)} data-reveal>Our story <ArrowRight size={16}/></button>
    </div>
   </section>

   {/* ---------- Village moments ---------- */}
   <section className="asyv-welcome-moments" aria-labelledby="moments-title">
    <div className="asyv-welcome-sectionhead">
     <p className="asyv-welcome-eyebrow asyv-welcome-eyebrow-center" data-reveal><span className="asyv-welcome-rule"/><span className="asyv-welcome-eyebrow-text">Life at ASYV</span><span className="asyv-welcome-rule asyv-welcome-rule-right"/></p>
     <h2 id="moments-title" data-reveal style={{'--d':'60ms'}}>Every milestone tells a story.</h2>
     <span data-reveal style={{'--d':'120ms'}}>A community where learners celebrate progress, support one another and step confidently into the future.</span>
    </div>
    <div className="asyv-welcome-moment-grid">
     <figure className="asyv-welcome-moment asyv-welcome-moment-wide" data-reveal>
      <img src={graduationImage} alt="ASYV graduates celebrating together" loading="lazy"/>
      <figcaption><span>Celebrating achievement</span><strong>Graduation day</strong></figcaption>
     </figure>
     <figure className="asyv-welcome-moment" data-reveal style={{'--d':'100ms'}}>
      <img src={graduationImageOne} alt="A proud ASYV graduate raising their arms" loading="lazy"/>
      <figcaption><span>Ready for what comes next</span><strong>Confidence and possibility</strong></figcaption>
     </figure>
    </div>
   </section>

   {/* ---------- Workspaces ---------- */}
   <section id="workspaces" className="asyv-welcome-workspaces">
    <div className="asyv-welcome-sectionhead">
     <p className="asyv-welcome-eyebrow asyv-welcome-eyebrow-center" data-reveal><span className="asyv-welcome-rule"/><span className="asyv-welcome-eyebrow-text">One connected workspace</span><span className="asyv-welcome-rule asyv-welcome-rule-right"/></p>
     <h2 data-reveal style={{'--d':'60ms'}}>Built around the work that matters.</h2>
     <span data-reveal style={{'--d':'120ms'}}>Clear pathways for staff to support learning, wellbeing and opportunity across the village.</span>
    </div>
    <div className="asyv-welcome-workspace-grid">
     {[
      {icon:GraduationCap,title:'Learning & academics',text:'Academic records, teaching resources and school reporting in one place.'},
      {icon:Heart,title:'Student wellbeing',text:'Coordinated tools for attendance, family support and student life.'},
      {icon:LibraryBig,title:'Guidance & opportunity',text:'Library, alumni and career resources that support each next step.'}
     ].map(({icon:Icon,title,text},i)=><article className="asyv-welcome-workspace" key={title} data-reveal style={{'--d':(i*100)+'ms'}}>
      <span className="asyv-welcome-workspace-icon"><Icon size={22}/></span>
      <h3>{title}</h3>
      <p>{text}</p>
      <span className="asyv-welcome-workspace-number">0{i+1}</span>
     </article>)}
    </div>
   </section>

   {/* ---------- Core values ---------- */}
   <section id="core-values" className="asyv-welcome-values">
    <div className="asyv-welcome-sectionhead">
     <p className="asyv-welcome-eyebrow asyv-welcome-eyebrow-center" data-reveal><span className="asyv-welcome-rule"/><span className="asyv-welcome-eyebrow-text">The Agahozo-Shalom spirit</span><span className="asyv-welcome-rule asyv-welcome-rule-right"/></p>
     <h2 data-reveal style={{'--d':'60ms'}}>Our core values</h2>
     <span data-reveal style={{'--d':'120ms'}}>Our values guide how we work together and put the best interests of every child first.</span>
    </div>
    <div className="asyv-welcome-grid">{VALUES.map(([title,description],i)=><article className="asyv-welcome-value" key={title} data-reveal style={{'--d':(i*60)+'ms'}}><span className="asyv-welcome-num">{String(i+1).padStart(2,'0')}</span><h3>{title}</h3><p>{description}</p></article>)}</div>
   </section>

   {/* ---------- Call to action ---------- */}
   <section className="asyv-welcome-cta">
    <div className="asyv-welcome-cta-inner">
     <div>
      <p className="asyv-welcome-eyebrow asyv-welcome-eyebrow-left" data-reveal>Ready when you are</p>
      <h2 data-reveal style={{'--d':'60ms'}}>Continue where the village left off.</h2>
      <p data-reveal style={{'--d':'120ms'}}>Sign in to reach your workspace, dashboards and reports. Access is controlled by your assigned role and permissions.</p>
     </div>
     <button type="button" className="asyv-welcome-primary asyv-welcome-primary-lg" onClick={() => setShowLogin(true)}>Staff sign in</button>
    </div>
   </section>
  </main>

  {/* ---------- Footer ---------- */}
  <footer className="asyv-welcome-footer">
   <div className="asyv-welcome-footer-main">
    <div className="asyv-welcome-footer-brand">
     <div className="asyv-welcome-footer-logo"><Logo/><div><strong>ASYV&nbsp;MIS</strong><span>Integrated Management Information System</span></div></div>
     <p>A safe, nurturing environment where young people grow into empowered, self-reliant leaders. Built for the Agahozo-Shalom Youth Village learning community.</p>
     <div className="asyv-welcome-footer-chips">
      <span><Heart size={14}/> Child-centered</span>
      <span><ShieldCheck size={14}/> Secure access</span>
     </div>
    </div>
    <nav className="asyv-welcome-footer-col" aria-label="Explore">
     <h3>Explore</h3>
     <a href="#home">Home</a>
     <a href="#about">About the platform</a>
     <a href="#workspaces">Workspaces</a>
     <a href="#core-values">Our core values</a>
    </nav>
    <nav className="asyv-welcome-footer-col" aria-label="Workspaces">
     <h3>Workspaces</h3>
     <a href="#workspaces">Learning &amp; academics</a>
     <a href="#workspaces">Student wellbeing</a>
     <a href="#workspaces">Library &amp; resources</a>
     <a href="#workspaces">Guidance &amp; opportunity</a>
    </nav>
    <div className="asyv-welcome-footer-col asyv-welcome-footer-access">
     <h3>Access</h3>
     <button type="button" className="asyv-welcome-footer-signin" onClick={() => setShowLogin(true)}>Staff sign in <ArrowRight size={15}/></button>
     <p className="asyv-welcome-footer-note">Accounts and permissions are issued by the village administrator.</p>
     <span className="asyv-welcome-footer-place"><Cap size={15}/> Agahozo-Shalom Youth Village · Rwanda</span>
    </div>
   </div>
   <div className="asyv-welcome-footer-bottom">
    <span>© {new Date().getFullYear()} ASYV MIS · Agahozo-Shalom Youth Village</span>
    <span className="asyv-welcome-footer-values">Respect · Support · Integrity · Learning Community</span>
    <span>Learn · adapt · lead</span>
   </div>
  </footer>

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
 return <div className="asyv-dashboard-home">
  <section className="asyv-dash-hero">
   <div><p className="asyv-welcome-eyebrow">YOUR ASYV WORKSPACE</p><h1>Welcome{userName?`, ${userName}`:''}</h1><p>Our learning community, connected. Choose a workspace below to continue your work.</p></div>
   <div className="asyv-dash-hero-symbol"><Logo/></div>
  </section>
  {children}
  <div className="asyv-dash-title"><h2>My workspaces</h2><p>Available modules are controlled by your assigned permissions.</p></div>
  <div className="asyv-dash-grid">{services.map(({title,description,icon:Icon,to})=><button key={to} type="button" className="asyv-dash-card" onClick={()=>onNavigate(to)}><span className="asyv-dash-card-icon"><Icon size={25}/></span><strong>{title}</strong><span>{description}</span><span className="asyv-dash-go">Open workspace <ArrowRight size={15}/></span></button>)}</div>
  <section className="asyv-dash-values"><Heart size={20}/><p><strong>Our commitment:</strong> Respect · Support · Integrity · Learning Community</p></section>
 </div>;
}
