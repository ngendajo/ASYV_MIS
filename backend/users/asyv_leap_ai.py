import re
from collections import defaultdict
from datetime import timedelta

TYPES={'club':'club','clubs':'club','sport':'sport','sports':'sport','ep art':'ep_art','ep science':'ep_science','professional':'professional','professional skills':'professional_skills'}

def plan(text):
    s=' '.join(text.casefold().strip().rstrip('?.!').split())
    # Phase 18.9.2 EP programs
    ep = re.fullmatch(r'(?:how many|count|list|show) (?:active |current )?(ep programs|ep art programs|ep science programs)(?: (?:do we have|we have|are there))?( with (?:currently enrolled |enrolled |current )?students(?: in (?:the )?(?:current|this) academic year)?)?(?: (?:do we have|we have|are there))?', s)
    if ep:
        types={'ep programs':('ep_art','ep_science'),'ep art programs':('ep_art',),'ep science programs':('ep_science',)}[ep[1]]
        kind='populated' if ep[2] else 'program'
        return (kind+('_list' if s.startswith(('list ','show ')) else '_count'),types)
    # Phase 18.9.1 populated programs
    populated = re.fullmatch(r'(?:how many|count|list|show) (?:active |current )?(leap programs|clubs|sports|ep art programs|ep science programs)(?: (?:do we have|we have|are there))? with (?:currently enrolled |enrolled |current )?students(?: in (?:the )?(?:current|this) academic year)?(?: (?:do we have|we have|are there))?', s)
    if populated:
        typ = {'clubs':'club','sports':'sport','ep art programs':'ep_art','ep science programs':'ep_science'}.get(populated[1])
        return ('populated_list' if s.startswith(('list ', 'show ')) else 'populated_count', typ)
    m=re.fullmatch(r'(?:how many|count|list|show) (?:active |current )?(leap programs|clubs|sports|ep art programs|ep science programs)(?: (?:do we have|we have|are there))?',s)
    if m: return ('program_list' if s.startswith(('list ','show ')) else 'program_count',{'clubs':'club','sports':'sport','ep art programs':'ep_art','ep science programs':'ep_science'}.get(m[1]))
    if re.fullmatch(r'(?:how many|count) (?:current )?students (?:participate in|are enrolled in|are in) leap',s): return ('participants',None)
    if re.fullmatch(r'(?:show|count|categorize|group) (?:current )?(?:leap participants|leap students|students in leap) (?:by|per) (?:program|program type|gender)',s): return ('group',s.rsplit(' by ',1)[-1] if ' by ' in s else s.rsplit(' per ',1)[-1])
    if re.fullmatch(r'(?:how many|count|list) (?:current )?students (?:are )?(?:without|not enrolled in) leap',s): return ('unassigned_list' if s.startswith('list ') else 'unassigned',None)
    m=re.fullmatch(r'(how many|count|list|show) (?:current )?(students|boys|girls) (?:are enrolled in|are in|participate in|in|enrolled in) (?:the )?(?:leap program |club )?(.+)',s)
    if m and not re.search(r'\b(?:last|this|week|term|year|class|family|grade|cohort|level)\b',m[3]) and not re.fullmatch(r'(?:s[456]|ey)(?:\s+.*)?',m[3]):
        # Only explicit LEAP/club or a dynamically verified exact program name can claim this route.
        return ('named_candidate', (m[1],m[2],m[3], bool(re.search(r'\b(?:leap program|club)\b',s))))
    m=re.fullmatch(r'(?:show|compare|calculate) leap attendance (?:by|per) program(?: (this week|last week|this term))?',s)
    if m: return ('attendance',m[1] or 'this week')
    return None

def summarize(rosters, absent):
    return [dict(label=k,value=round(100*(len(v)-len(v & absent.get(k,set())))/len(v),2),numerator=len(v)-len(v & absent.get(k,set())),denominator=len(v)) for k,v in sorted(rosters.items()) if v]

def resolve_candidate(p):
    if not p or p[0]!='named_candidate': return p
    from registry.models import EPProgram
    op,gender,name,explicit=p[1]
    names=list(EPProgram.objects.filter(is_active=True,name__iexact=name).values_list('pk','name')[:2])
    if len(names)==1: return ('named',(op,gender,names[0][0],names[0][1]))
    if explicit: return ('unknown',name)
    return None

def report(p,result):
    from registry.models import EPProgram,StudentEPEnrollment,StudentProfile,Term,AcademicYear
    from program_performance.models import LEAPAttendance
    from django.db.models import Q
    from django.utils import timezone
    today=timezone.localdate(); scope=f'Current snapshot: {today}'
    students=StudentProfile.objects.filter(status='ongoing').exclude(user__life_status__iexact='died')
    programs=EPProgram.objects.filter(is_active=True)
    q=StudentEPEnrollment.objects.filter(student__in=students,program__in=programs)
    kind,arg=p; unit='students'; note='Current ongoing students excluding deceased users; active programs only. Enrollment has no historical dates. Students can belong to multiple programs.'
    source='registry.StudentEPEnrollment / EPProgram / StudentProfile'
    def one(label,n): return [dict(label=label,value=n)]
    def grouped(records):
        buckets=defaultdict(set)
        for sid,label in records: buckets[str(label or 'Unspecified')].add(sid)
        return [dict(label=k,value=len(v)) for k,v in sorted(buckets.items())]
    # Phase 18.9.1 populated report
    if kind in ('populated_count','populated_list'):
        years = list(AcademicYear.objects.filter(start_date__lte=today,end_date__gte=today)[:2])
        if len(years)!=1:
            return dict(mode='live',message='No unique current academic year is configured.')
        if arg: q=q.filter(program__program_type__in=arg if isinstance(arg,tuple) else (arg,))
        from django.db.models import Count
        populated = list(q.order_by().values('program_id','program__name').annotate(total=Count('student_id',distinct=True)).order_by('program__name','program_id'))
        title=f'Active {program_category_label(arg)} with current students'
        note='Current ongoing student roster during the configured academic year; excludes deceased students, inactive programs and empty programs. LEAP enrollment records have no academic-year field, so this is a current snapshot, not verified year-specific enrollment history.'
        rows=one(title,len(populated)) if kind=='populated_count' else [dict(label=x['program__name'],value=x['total']) for x in populated]
        data=result(title,rows,'programs' if kind=='populated_count' else 'students',note,source,scope)
        data['narrative']=dict(summary=f'{len(populated)} active {program_category_label(arg)} have at least one current student.',findings=[],recommendations=[],limitations=note)
        return data
    if kind=='unknown': return dict(mode='live',message='No unique active LEAP program matches '+arg+'. Use its registered name.')
    if kind in ('program_count','program_list'):
        if arg: programs=programs.filter(program_type__in=arg if isinstance(arg,tuple) else (arg,))
        title=f'Active {program_category_label(arg)}'; unit='programs'
        if kind=='program_count': rows=one(title,programs.count())
        else:
            rows=[dict(label=x.name,value=x.get_program_type_display()) for x in programs]; unit='program type'
    elif kind=='participants': title='Distinct LEAP participants'; rows=one(title,q.order_by().values('student_id').distinct().count())
    elif kind=='group':
        title='LEAP participants by '+arg
        field={'program':'program__name','program type':'program__program_type','gender':'student__user__gender'}[arg]
        rows=grouped(q.values_list('student_id',field).distinct())
    elif kind.startswith('unassigned'):
        title='Current students without active LEAP enrollment'; missing=students.exclude(pk__in=q.values('student_id'))
        if kind=='unassigned': rows=one(title,missing.count())
        else: rows=[dict(label=name,value=family) for name,family in missing.values_list('user__names','family__name')]; unit='family'
    elif kind=='named':
        op,gender,pid,name=arg; q=q.filter(program_id=pid)
        if gender!='students':
            g='female' if gender=='girls' else 'male'; q=q.filter(Q(student__user__gender__iexact=g)|Q(student__user__gender__iexact=g[0]))
        title=f'Current {gender} in {name}'
        if op in ('list','show'): rows=[dict(label=n,value=f) for n,f in q.values_list('student__user__names','student__family__name')]; unit='family'
        else: rows=one(title,q.order_by().values('student_id').distinct().count())
    elif kind=='attendance':
        title='LEAP attendance by program'; unit='%'; source+=' / program_performance.LEAPAttendance'
        monday=today-timedelta(days=today.weekday()); start=monday; end=today
        if arg=='last week': start=monday-timedelta(days=7); end=monday-timedelta(days=1)
        if arg=='this term':
            ts=list(Term.objects.filter(start_date__lte=today,end_date__gte=today)[:2])
            if len(ts)!=1: return dict(mode='live',message='No unique current academic term.')
            start=ts[0].start_date
        ys=list(AcademicYear.objects.filter(start_date__lte=today,end_date__gte=today)[:2])
        if len(ys)!=1 or start<ys[0].start_date: return dict(mode='live',message='Current roster attendance cannot establish a historical academic year.')
        days=[start+timedelta(days=i) for i in range((end-start).days+1) if (start+timedelta(days=i)).weekday()<5]
        if not days: return dict(mode='live',message='No elapsed weekdays; attendance undefined.')
        roster=defaultdict(set); absent=defaultdict(set); labels={}
        for sid,pid,n in q.values_list('student_id','program_id','program__name'):
            labels[pid]=n; roster[pid].add(sid)
        for sid,pid in LEAPAttendance.objects.filter(day__in=days,status='absent').values_list('student_id','program_id').distinct():
            if pid in roster and sid in roster[pid]: absent[pid].add(sid)
        rows=[dict(r,label=labels[r['label']]) for r in summarize(roster,absent)]
        scope=f'{start} to {end}'
        note='Absence-only current-roster proxy: unique enrolled students minus those absent at least once on elapsed weekdays. Zero absentees means 100% for a nonempty roster. Session schedules, holidays and historical membership are not reconstructed; this is not a per-session attendance rate.'
    else: raise ValueError('Unsupported LEAP operation')
    data=result(title,rows,unit,note,source,scope)
    if 'rows' in data: data['narrative']=dict(summary=note,findings=[f'{len(rows)} report rows.'] if len(rows)!=1 else [f"{rows[0]['label']}: {rows[0]['value']}"],recommendations=[],limitations=note)
    if kind in ('program_count','program_list') and 'rows' in data:
        count = rows[0]['value'] if kind == 'program_count' else len(rows)
        data['narrative']['summary'] = f'{count} active {program_category_label(arg)} are registered. Includes empty programs.'
    if unit in ('family','program type'): data['output']='table'
    return data

# Phase 18.9.4 unified LEAP context
_phase1894_plan = plan
_PROGRAM_TYPES = {'leap':None,'ep':('ep_art','ep_science'),'ep art':'ep_art','ep science':'ep_science','club':'club','clubs':'club','sport':'sport','sports':'sport','professional':'professional','professional skills':'professional_skills'}
_PROGRAM_KINDS = ('program_count','program_list','populated_count','populated_list')

def plan(text, context=None):
    s=' '.join(text.casefold().strip().rstrip('?.!').split())
    if isinstance(context,dict) and context.get('scope')=='leap_programs':
        category=context.get('category'); populated=context.get('populated')
        if isinstance(category,str) and category in _PROGRAM_TYPES and isinstance(populated,bool):
            if s in ('list them','show them','list all of them','show their names','list the programs','list them with student counts','show names'):
                return ('populated_list' if populated else 'program_list',_PROGRAM_TYPES[category])
            if s in ('how many','how many are there','count them','total','how many of them'):
                return ('populated_count' if populated else 'program_count',_PROGRAM_TYPES[category])
    m=re.fullmatch(r'(?:(how many|count|list|show) )?(?:(?:active|current) )?(leap|ep art|ep science|ep|clubs?|sports?|professional skills|professional)(?: programs?)?(?: (?:do we have|we have|are there))?( with (?:(?:currently enrolled|enrolled|current) )?students(?: in (?:the )?(?:current|this) academic year)?)?(?: (?:do we have|we have|are there))?',s)
    if m and (m[1] or m[3] or 'program' in s):
        kind='populated' if m[3] else 'program'
        return (kind+('_count' if m[1] in ('how many','count') else '_list'),_PROGRAM_TYPES[m[2]])
    return _phase1894_plan(text)

def attach_program_context(data,p):
    if not isinstance(data,dict) or not data.get('title') or not isinstance(data.get('rows'),list): return data
    if p[0] not in _PROGRAM_KINDS: return data
    category=next((k for k,v in _PROGRAM_TYPES.items() if v==p[1]),None)
    if category is not None:
        data['conversation_context']={'scope':'leap_programs','category':category,'populated':p[0].startswith('populated_')}
    return data

# Phase 18.9.5 category labels
def program_category_label(arg):
    types = tuple(arg) if isinstance(arg, (tuple, list)) else (arg,)
    if set(types) == {'ep_art', 'ep_science'}:
        return 'EP programs'
    labels = {None: 'LEAP programs', 'club': 'clubs', 'sport': 'sports',
              'ep_art': 'EP Art programs', 'ep_science': 'EP Science programs',
              'professional': 'professional programs',
              'professional_skills': 'professional skills programs'}
    if len(types) != 1 or types[0] not in labels:
        raise ValueError('Unknown LEAP program category')
    return labels[types[0]]
