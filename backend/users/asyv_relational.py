"""Current academic roster analytics, using validated Django relationships."""
import re
from collections import defaultdict

def plan(text):
    s=' '.join(text.casefold().strip().rstrip('?.!').split())
    m=re.fullmatch(r'(how many|count|show|group|categorize) (?:current |active )?(students|boys|girls|male students|female students)(?: are)?(?: do we have)? (?:by|per|in each) (?:current )?(class|classes|grade|grades|level|levels)',s)
    if m:
        _,entity,group=m.groups()
        return ('population','class' if group in ('class','classes') else 'grade',{'boys':'male','girls':'female','male students':'male','female students':'female'}.get(entity))
    m=re.fullmatch(r'(?:how many|count) (?:current )?(students|boys|girls|male students|female students)(?: are)?(?: do we have)? in ((?:s[456]|ey)(?: [a-z0-9]+){0,3})',s)
    if m and not re.search(r'\b(?:last|this|next|week|month|term|year|today|yesterday)\b',m[2]):
        return ('population','exact',{'boys':'male','girls':'female','male students':'male','female students':'female'}.get(m[1]),m[2])
    if re.fullmatch(r'(?:list|show|display) (?:the )?(?:current )?teachers (?:and|with) (?:their |the )?subjects(?: they teach)?',s) or s=='list teachers and subjects they teach': return ('subjects',)
    # Phase 15.1 homeroom population
    if re.fullmatch(r'(?:list|show|display) (?:the )?(?:current )?homeroom teachers (?:and|with) (?:their |the )?classes (?:and|with) (?:the )?(?:number of (?:current |enrolled )?students|student counts?|class sizes?)',s): return ('homeroom_counts',)
    if re.fullmatch(r'(?:list|show|display) (?:the )?(?:current )?classes (?:with|and) (?:their )?homeroom teachers (?:and|with) (?:the )?(?:number of (?:current |enrolled )?students|student counts?|class sizes?)',s): return ('homeroom_counts',)
    if re.fullmatch(r'(?:list|show|display) (?:the )?(?:current )?homeroom teachers(?: (?:and|with) (?:their |the )?classes)?',s): return ('homeroom',)
    if re.fullmatch(r'(?:list|show|display) (?:the )?(?:current )?(?:academic |lfhs )?departments (?:and|with) (?:their |the )?(?:hods|heads of department|heads of departments)',s): return ('leaders',)
    return None

def allowed(user):
    from registry.position_dashboards import has_program_oversight, active_dashboard_roles
    return bool(user.is_active and (user.is_superuser or has_program_oversight(user) or any(r['key']=='school_leadership' for r in active_dashboard_roles(user))))

def report(p):
    from django.utils import timezone
    from django.db.models import Q
    from registry.models import AcademicYear
    from academics.models import AcademicClass, ClassEnrollment, TeachingAssignment, SubSubjectAssignment
    from lfhs_reports.models import HomeroomAssignment, LFHSDepartmentLeader, LFHSSubDepartment
    today=timezone.localdate()
    years=list(AcademicYear.objects.filter(start_date__lte=today,end_date__gte=today)[:2])
    if len(years)!=1: raise ValueError('Exactly one current academic year must be configured.')
    year=years[0]
    classes=list(AcademicClass.objects.filter(academic_year=year,is_active=True).select_related('level_combination__level','level_combination__combination'))
    labels={c.pk:c.name for c in classes}; grades={c.pk:c.level_combination.level.name for c in classes}
    rows=[]; note='Current academic year only; active classes and effective assignments as of today.'
    table=None
    # Phase 18 structured tables
    op=p[0]; unit='students'; recommendations=[]
    def effective(q):
        return q.filter(start_date__lte=today).filter(Q(end_date__isnull=True)|Q(end_date__gte=today)).filter(teacher__is_active=True)
    if op=='population':
        group,gender=p[1:3]; ids=set(labels)
        if group=='exact':
            target=p[3]; ids={cid for cid in labels if labels[cid].casefold()==target or grades[cid].casefold()==target}
            if not ids: raise ValueError('No matching current class or grade. Check its registered name.')
        q=ClassEnrollment.objects.filter(academic_class_id__in=ids,status='active',enrolled_on__lte=today,student__status='ongoing')
        if gender: q=q.filter(Q(student__user__gender__iexact=gender)|Q(student__user__gender__iexact=gender[0]))
        buckets=defaultdict(set)
        for cid in ids: buckets[grades[cid] if group=='grade' else labels[cid] if group=='class' else p[3].upper()]
        all_ids=set()
        for cid,sid in q.values_list('academic_class_id','student_id').distinct():
            buckets[grades[cid] if group=='grade' else labels[cid] if group=='class' else p[3].upper()].add(sid); all_ids.add(sid)
        rows=[{'label':k,'value':len(v)} for k,v in sorted(buckets.items())]
        summary=f'{len(all_ids)} distinct matching current students with active class enrollment.'
        if sum(len(v) for v in buckets.values())>len(all_ids): note+=' Overlapping class placements detected; grouped counts may overlap.'
        note+=' Ongoing students without an active class enrollment are excluded. Zero groups mean no matching enrolled students.'
        title='Current '+(gender or 'all')+' students '+('in '+p[3].upper() if group=='exact' else 'by '+group)
    elif op=='subjects':
        q=effective(TeachingAssignment.objects.filter(class_subject__academic_class_id__in=labels)).select_related('teacher','class_subject__subject','class_subject__academic_class')
        buckets=defaultdict(set); names={}
        for a in q:
            names[a.teacher_id]=a.teacher.names; buckets[a.teacher_id].add(f'{labels[a.class_subject.academic_class_id]}: {a.class_subject.subject.name} ({a.get_role_display()})')
        q=effective(SubSubjectAssignment.objects.filter(class_sub_subject__is_active=True,class_sub_subject__class_subject__academic_class_id__in=labels)).select_related('teacher','class_sub_subject__sub_subject','class_sub_subject__class_subject__subject')
        for a in q:
            cs=a.class_sub_subject.class_subject; names[a.teacher_id]=a.teacher.names; buckets[a.teacher_id].add(f'{labels[cs.academic_class_id]}: {cs.subject.name} / {a.class_sub_subject.sub_subject.name} ({a.get_role_display()})')
        rows=[{'label':names[k],'value':'; '.join(sorted(v))} for k,v in sorted(buckets.items(),key=lambda kv:(names[kv[0]].casefold(),kv[0]))]
        title='Teachers and teaching assignments'; unit='Assignments'; summary=f'{len(rows)} distinct teachers with effective subject or sub-subject assignments.'
    elif op in ('homeroom','homeroom_counts'):
        buckets=defaultdict(set)
        for a in effective(HomeroomAssignment.objects.filter(academic_class_id__in=labels)).select_related('teacher'):
            buckets[a.academic_class_id].add(f'{a.teacher.names} ({a.get_role_display()})')
        rows=[{'label':label,'value':'; '.join(sorted(buckets[cid])) or 'Not assigned'} for cid,label in sorted(labels.items(),key=lambda kv:kv[1])]
        title='Homeroom teachers and classes'; unit='Teachers'; summary=f'{len(rows)} current classes; {sum(bool(buckets[cid]) for cid in labels)} have an effective homeroom assignment.'
        recommendations=['Review classes with no homeroom assignment.'] if any(not buckets[cid] for cid in labels) else []
        if op=='homeroom_counts':
            students=defaultdict(set)
            q=ClassEnrollment.objects.filter(academic_class_id__in=labels,status='active',enrolled_on__lte=today,student__status='ongoing').exclude(student__user__life_status__iexact='died')
            for cid,sid in q.values_list('academic_class_id','student_id').distinct():
                students[cid].add(sid)
            rows=[{'label':label,'value':('; '.join(sorted(buckets[cid])) or 'Not assigned')+' | Students: '+str(len(students[cid]))} for cid,label in sorted(labels.items(),key=lambda kv:kv[1])]
            from .asyv_structured import gender_counts, structured
            roles=defaultdict(lambda: defaultdict(set))
            for a in effective(HomeroomAssignment.objects.filter(academic_class_id__in=labels)).select_related('teacher'):
                roles[a.academic_class_id][a.role].add(a.teacher.names)
            details=defaultdict(list)
            for cid,sid,gender in q.values_list('academic_class_id','student_id','student__user__gender').distinct():
                details[cid].append((sid,gender))
            table=structured([('class','Class'),('lead','Homeroom teacher'),('assistant','Assistant'),('boys','Boys'),('girls','Girls'),('unknown','Unspecified gender'),('total','Total')], [dict({'class':label,'lead':'; '.join(sorted(roles[cid]['lead'])) or 'Not assigned','assistant':'; '.join(sorted(roles[cid]['assistant'])) or 'Not assigned'}, **gender_counts(details[cid])) for cid,label in sorted(labels.items(),key=lambda kv:kv[1])])
            from .asyv_structured import append_total
            append_total(table, gender_counts((pair for entries in details.values() for pair in entries)), "class")
            total=len(set().union(*students.values()))
            title='Homeroom teachers, classes and student counts'; unit='Teachers and students'
            summary=f'{len(rows)} current classes; {total} distinct enrolled students; {sum(bool(buckets[cid]) for cid in labels)} classes have an effective homeroom assignment.'
            note+=' Counts include ongoing students with active class enrollment, excluding deceased students. Unplaced students are excluded.'
            if sum(map(len,students.values()))>total: note+=' Overlapping class placements detected; class counts may overlap.'
    elif op=='leaders':
        departments=list(LFHSSubDepartment.objects.filter(is_active=True).order_by('name')); buckets=defaultdict(set)
        for a in effective(LFHSDepartmentLeader.objects.filter(department_id__in=[d.pk for d in departments])).select_related('teacher'):
            buckets[a.department_id].add(f'{a.teacher.names} ({a.get_role_display()})')
        rows=[{'label':d.name,'value':'; '.join(sorted(buckets[d.pk])) or 'Not assigned'} for d in departments]
        title='Academic departments and leaders'; unit='Leaders'; summary=f'{len(rows)} active academic departments; {sum(bool(buckets[d.pk]) for d in departments)} have effective leadership assignments.'
    else: raise ValueError('Unsupported relational operation.')
    return dict(structured_table=table,mode='live',title=title,rows=rows,unit=unit,message=summary,source='Current academic enrollment and assignment records',period=f'{year.name}: current snapshot {today}',as_of=timezone.now().isoformat(),output='table',narrative=dict(summary=summary,findings=[summary],recommendations=recommendations,limitations=note))

def tests():
    cases=[('How many girls are in each class?',('population','class','female')),('Count students by grade',('population','grade',None)),('How many boys in S4 MSI?',('population','exact','male','s4 msi')),('How many students in S6?',('population','exact',None,'s6')),('List teachers and subjects they teach',('subjects',)),('List homeroom teachers and their classes',('homeroom',)),('Show departments and their HoDs',('leaders',)),('List students by class',None),('Count students by grade last year',None),('How many students in S4 last week',None),('Show teachers by family',None),('How many girls are in each current family?',None)]
    for q,want in cases: assert plan(q)==want,(q,plan(q),want)
    print(f'{len(cases)}/{len(cases)} relational planner tests passed.')
if __name__=='__main__': tests()


# Phase 16 contextual academic queries
_base_plan = plan
_base_report = report

def plan(text, context=None):
    s=' '.join(text.casefold().strip().rstrip('?.!').split())
    cls=context.get('class') if isinstance(context,dict) else None
    if not isinstance(cls,str) or not re.fullmatch(r'(?:s[456]|ey)(?: [a-z0-9]+){0,3}',cls): cls=None
    m=re.fullmatch(r'who teaches (?:them|these students) ([a-z][a-z0-9 &/-]{0,79})',s)
    if m: return ('class_teacher',cls,m[1]) if cls else ('context_missing',)
    m=re.fullmatch(r'who teaches ([a-z][a-z0-9 &/-]{0,79}) (?:in|to) ((?:s[456]|ey)(?: [a-z0-9]+){0,3})',s)
    if m: return ('class_teacher',m[2],m[1])
    if re.fullmatch(r'who is (?:their|the) homeroom teacher',s): return ('class_home',cls) if cls else ('context_missing',)
    m=re.fullmatch(r'(?:and|how many(?: are)?) (boys|girls)',s)
    if m: return ('population','exact',{'boys':'male','girls':'female'}[m[1]],cls) if cls else ('context_missing',)
    return _base_plan(text)

def report(p):
    if p[0]=='context_missing':
        return {'mode':'live','message':'Which class do you mean? Ask, for example, Who teaches Chemistry in S4 MSI?'}
    from django.utils import timezone
    from registry.models import AcademicYear
    from academics.models import AcademicClass, ClassSubject, ClassSubSubject, TeachingAssignment, SubSubjectAssignment
    from lfhs_reports.models import HomeroomAssignment
    from django.db.models import Q
    today=timezone.localdate()
    if p[0] not in ('class_teacher','class_home'):
        result=_base_report(p)
        if p[0]=='population' and p[1]=='exact':
            classes=AcademicClass.objects.filter(academic_year__start_date__lte=today,academic_year__end_date__gte=today,is_active=True)
            matches=[c for c in classes if c.name.casefold()==p[3]]
            if len(matches)==1: result['conversation_context']={'class':p[3]}
        return result
    years=list(AcademicYear.objects.filter(start_date__lte=today,end_date__gte=today)[:2])
    if len(years)!=1: raise ValueError('Exactly one current academic year must be configured.')
    matches=[c for c in AcademicClass.objects.filter(academic_year=years[0],is_active=True) if c.name.casefold()==p[1]]
    if len(matches)!=1: raise ValueError('Specify one registered current class, rather than a grade or several classes.')
    c=matches[0]
    def effective(q):
        return q.filter(start_date__lte=today,teacher__is_active=True).filter(Q(end_date__isnull=True)|Q(end_date__gte=today)).select_related('teacher')
    entries=set(); title='Homeroom teachers for '+c.name
    if p[0]=='class_home':
        for a in effective(HomeroomAssignment.objects.filter(academic_class=c)):
            entries.add((a.teacher.names,a.get_role_display()))
    else:
        subject=p[2]
        subjects=ClassSubject.objects.filter(academic_class=c,subject__name__iexact=subject)
        subs=ClassSubSubject.objects.filter(class_subject__academic_class=c,is_active=True).filter(Q(sub_subject__name__iexact=subject)|Q(class_subject__subject__name__iexact=subject))
        if not subjects.exists() and not subs.exists(): raise ValueError('No matching registered subject or sub-subject in '+c.name+'. Specify its exact name.')
        for a in effective(TeachingAssignment.objects.filter(class_subject__in=subjects)).select_related('class_subject__subject'):
            entries.add((a.teacher.names,a.class_subject.subject.name+' — '+a.get_role_display()))
        for a in effective(SubSubjectAssignment.objects.filter(class_sub_subject__in=subs)).select_related('class_sub_subject__sub_subject'):
            entries.add((a.teacher.names,a.class_sub_subject.sub_subject.name+' — '+a.get_role_display()))
        title=subject.title()+' teachers for '+c.name
    rows=[{'label':name,'value':role} for name,role in sorted(entries)]
    summary='Registered effective assignments for '+c.name+'.' if rows else 'No effective teacher assignment found for '+c.name+'.'
    return dict(mode='live',title=title,rows=rows,unit='Assignment',message=summary,source='Current academic teacher assignments',period=str(today),as_of=timezone.now().isoformat(),output='table',conversation_context={'class':p[1]},narrative=dict(summary=summary,findings=[summary],recommendations=[],limitations='Current academic year and effective dates only; inactive teacher accounts excluded.'))

# Phase 16.1 context recovery
_phase161_plan=plan
def plan(text, context=None):
    s=' '.join(text.casefold().strip().rstrip('?.!').split())
    m=re.fullmatch(r'(?:and )?(?:(?:how many)(?: of them)?(?: are| were)? )?(boys|girls|male students|female students)',s)
    if m and (s.startswith(('and ','how many ')) or context):
        return _phase161_plan('and '+('girls' if m[1] in ('girls','female students') else 'boys'),context)
    return _phase161_plan(text,context)


# Phase 18.4 missing weekly submissions
import re as _week_re

def missing_week_plan(text):
    s=' '.join(text.casefold().replace('’',"'").strip().rstrip('?.!').split())
    m=_week_re.fullmatch(r"(?:who are (?:the )?|list (?:the )?|show (?:the )?)teachers (?:who )?(?:didn't|didnt|did not|haven't|havent|have not|failed to) submit (?:their |the )?weekly reports? (?:of |for |in )?week\s+(\d{1,2})(?:\s+(?:of )?((?:this|current|last|previous) term|term [123](?: of \d{4}[-/]\d{4})?))?",s)
    if not m: return None
    return ('missing_weekly_submissions', 'week '+m[1]+' '+(m[2] or 'this term'))

_phase184_previous_plan=plan
_phase184_previous_report=report

def plan(text, *args, **kwargs):
    return missing_week_plan(text) or _phase184_previous_plan(text,*args,**kwargs)

def report(p):
    if p[0]!='missing_weekly_submissions': return _phase184_previous_report(p)
    from django.utils import timezone
    from django.db.models import Q
    from django.contrib.auth import get_user_model
    from registry.models import AcademicYear
    from academics.models import TeachingAssignment, SubSubjectAssignment
    from lfhs_reports.models import LFHSDepartmentMember, WeeklyTeacherReport
    from .asyv_period import resolve
    today=timezone.localdate()
    lo,hi,label=resolve(p[1],today)
    years=list(AcademicYear.objects.filter(start_date__lte=lo,end_date__gte=hi)[:2])
    if len(years)!=1: raise ValueError('Choose a week within one configured academic year.')
    year=years[0]
    effective=Q(end_date__isnull=True)|Q(end_date__gte=lo)
    eligible=set(LFHSDepartmentMember.objects.filter(start_date__lte=hi).filter(effective).values_list('teacher_id',flat=True))
    for model,path in ((TeachingAssignment,'class_subject__academic_class__academic_year'),(SubSubjectAssignment,'class_sub_subject__class_subject__academic_class__academic_year')):
        eligible.update(model.objects.filter(**{path:year},start_date__lte=hi).filter(effective).values_list('teacher_id',flat=True))
    # Same dated membership/teaching roster as LFHS coverage; no login-state change.
    reports=WeeklyTeacherReport.objects.filter(academic_year=year,week_start__lte=hi,week_end__gte=lo,teacher_id__in=eligible)
    submitted=set(reports.filter(status='submitted').values_list('teacher_id',flat=True))
    drafts=set(reports.filter(status='draft').values_list('teacher_id',flat=True))-submitted
    missing=eligible-submitted
    people=get_user_model().objects.filter(pk__in=missing).order_by('names','pk').values_list('pk','names')
    rows=[{'label':name or 'Unnamed teacher','value':'Draft — not submitted' if pk in drafts else 'No submitted report recorded'} for pk,name in people]
    if len(rows)>150: raise ValueError('More than 150 matching teachers; no partial directory shown.')
    summary=f'{len(eligible)} eligible teachers; {len(submitted)} submitted; {len(missing)} not submitted ({len(drafts)} with drafts).'
    note='Week numbers follow the existing academic term calendar (Monday-based, not excluding holidays). Eligibility uses appointments overlapping the selected week; submission requires status=submitted, not simply a saved item. Status is as recorded today, not necessarily at the historical deadline.'
    return dict(mode='live',title='Teachers without submitted weekly reports — '+label,rows=rows,unit='Submission status',message=summary,source='LFHS teaching assignments, department memberships and WeeklyTeacherReport',period=f'{year.name}: {lo} to {hi}',as_of=timezone.now().isoformat(),output='table',narrative=dict(summary=summary,findings=[summary],recommendations=['Verify roster and submission deadlines before following up.'] if missing else [],limitations=note))

# Phase 19A advanced academic reporting
from . import asyv_advanced_academic as _advanced_academic
_phase19a_plan = plan
_phase19a_report = report

def plan(text, *args, **kwargs):
    return _advanced_academic.plan(text) or _phase19a_plan(text, *args, **kwargs)

def report(p):
    if p[0] == 'advanced_academic':
        return _advanced_academic.report(p)
    return _phase19a_report(p)

# Population wording extension: grade/class aliases V1
_grade_wording_previous_plan = plan
def plan(text, *args, **kwargs):
    import re
    s = ' '.join(text.casefold().strip().rstrip('?.!').split())
    m = re.fullmatch(r'(?:how many|count|show|group|categorize|what is the number of|total number of|number of) (?:the )?(?:current |active )?(students|boys|girls|male students|female students)(?: (?:are there|are enrolled|are|do we have|we have|does asyv have|asyv has))? (?:by|per|in each|for each|across each|in every) (?:current |academic )?(grade|grades|level|levels|class|classes)', s)
    if m:
        entity, group = m.groups()
        gender = {'boys':'male','girls':'female','male students':'male','female students':'female'}.get(entity)
        return ('population', 'class' if group in ('class','classes') else 'grade', gender)
    return _grade_wording_previous_plan(text, *args, **kwargs)

# ASYV cohort population V1
_cohort_previous_plan = plan
_cohort_previous_report = report

def plan(text, *args, **kwargs):
    import re
    s = ' '.join(text.casefold().strip().rstrip('?.!').split())
    m = re.fullmatch(r'(?:how many|count|show|group|categorize|number of|total number of|what is the number of) (?:the )?(?:current |active )?(students|boys|girls|male students|female students)(?: (?:are there|are enrolled|are|do we have|we have|does asyv have))? (?:by|per|in each|for each|across each|in every) (?:current |academic )?(grade|grades|cohort|cohorts|level|levels|class|classes)(?:\s*\(([^()]+)\))?', s)
    if m:
        entity, group, names = m.groups()
        gender = {'boys':'male','girls':'female','male students':'male','female students':'female'}.get(entity)
        if group in ('grade','grades','cohort','cohorts'):
            targets = tuple(dict.fromkeys(n.strip() for n in names.split(',') if n.strip())) if names else ()
            return ('cohort_population', gender, targets)
        if not names:
            return ('population','class' if group in ('class','classes') else 'grade',gender)
    return _cohort_previous_plan(text, *args, **kwargs)

def _cohort_rows(records, registered, targets):
    # Group identical cohort names case-insensitively; count each profile once.
    labels = {str(n).casefold().strip():str(n) for n in registered}
    unknown = [n for n in targets if n not in labels]
    if unknown:
        raise ValueError('Unrecognized registered grade/cohort: '+', '.join(unknown)+'. Check the registered names.')
    buckets = {n:set() for n in targets}
    for sid, name in records:
        key = str(name).casefold().strip()
        if targets and key not in buckets: continue
        buckets.setdefault(key,set()).add(sid)
        labels.setdefault(key,str(name))
    return [{'label':labels[k],'value':len(v)} for k,v in sorted(buckets.items())],len(set().union(*buckets.values()))

def report(p):
    if p[0] != 'cohort_population': return _cohort_previous_report(p)
    from registry.models import Grade, StudentProfile
    from django.db.models import Q
    from django.utils import timezone
    _, gender, targets = p
    q = StudentProfile.objects.filter(status='ongoing').exclude(user__life_status__iexact='died')
    if gender:
        q = q.filter(Q(user__gender__iexact=gender)|Q(user__gender__iexact=gender[0]))
    registered = list(Grade.objects.order_by('name').values_list('name',flat=True).distinct())
    # Keep active cohort labels even if the requested gender has zero matches.
    if not targets:
        targets = tuple(sorted({n.casefold().strip() for n in StudentProfile.objects.filter(status='ongoing').exclude(user__life_status__iexact='died').values_list('family__grade__name',flat=True).distinct()}))
    rows,total = _cohort_rows(q.values_list('pk','family__grade__name').distinct(),registered,targets)
    summary = f'{total} distinct current students across {len(rows)} displayed grade/cohort groups.'
    note = 'Counts ongoing student profiles excluding deceased users, through their registered family grade. Class placement is not required. Identical cohort names are combined. Explicitly selected registered cohorts with no matches show zero.'
    return dict(mode='live',title='Current '+(gender or 'all')+' students by grade (cohort)',rows=rows,unit='students',message=summary,source='registry.StudentProfile / Family / Grade',period=f'Current snapshot: {timezone.localdate()}',as_of=timezone.now().isoformat(),output='all',narrative=dict(summary=summary,findings=[summary],recommendations=[],limitations=note))

# ASYV named cohort routing V2
_named_cohort_previous_plan = plan

def plan(text, *args, **kwargs):
    import re
    s = ' '.join(text.casefold().strip().rstrip('?.!').split())
    m = re.fullmatch(r'(?:how many|count|number of|total number of) (?:the )?(?:current |active )?(students|boys|girls|male students|female students)(?: (?:do we have|we have|are there|are enrolled|are|does asyv have))? (?:in|from|belonging to) (?:the )?(.+)', s)
    if m:
        entity, target = m.groups()
        # Require an explicit cohort marker, avoiding accidental class or family routing.
        n = re.fullmatch(r'(?:grade|cohort) (.+)', target) or re.fullmatch(r'(.+?) (?:grade|cohort)', target)
        if n:
            name = n.group(1).strip()
            # Do not silently reinterpret time scopes or other filters as a cohort name.
            if name and not re.search(r'\b(?:last|this|next|during|since|before|after|between|with|without|and|or|per|each|every)\b', name) and re.fullmatch(r"[\w '-]+", name):
                gender = {'boys':'male','girls':'female','male students':'male','female students':'female'}.get(entity)
                return ('cohort_population', gender, (name,))
    return _named_cohort_previous_plan(text, *args, **kwargs)

# Phase 19B assessment curriculum intelligence
from . import asyv_assessment_curriculum as _assessment_curriculum
_phase19b_plan = plan
_phase19b_report = report

def plan(text, *args, **kwargs):
    return _assessment_curriculum.plan(text) or _phase19b_plan(text, *args, **kwargs)

def report(p):
    if p[0] == 'assessment_curriculum':
        return _assessment_curriculum.report(p)
    return _phase19b_report(p)


# Phase 22 weekly report wording correction
_missing_week_previous = missing_week_plan

def missing_week_plan(text):
    import re
    s = ' '.join(text.casefold().replace('’', "'").strip().rstrip('?.!').split())
    m = re.fullmatch(r"(?:list(?: of)?|show|which|who are) (?:the )?teachers (?:who )?(?:(?:don't|dont|do not|does not|haven't|havent|have not|didn't|didnt|did not) (?:have|submit|submitted) (?:a |any |their |the )?(?:weekly )?reports?|(?:have|had|with) no (?:weekly )?reports?|(?:are )?missing (?:their |the )?(?:weekly )?reports?) (?:in|for|of|during) (?:the )?week\s+(\d{1,2})(?:\s+(?:of )?((?:this|current|last|previous) term|term [123](?: of \d{4}[-/]\d{4})?))?", s)
    if m:
        return ('missing_weekly_submissions', 'week '+m[1]+' '+(m[2] or 'this term'))
    return _missing_week_previous(text)


# Missing weekly report default period v1
_week_default_previous = missing_week_plan

def missing_week_plan(text):
    import re
    s = ' '.join(text.casefold().replace('’', "'").strip().rstrip('?.!').split())
    m = re.fullmatch(
        r"(?:(?:list(?: of)?|show|which|who are|find) )?(?:the )?teachers "
        r"(?:who )?(?:without (?:any |a |their |the )?(?:submitted )?(?:weekly )?reports?"
        r"|(?:have|had|with) no (?:submitted )?(?:weekly )?reports?"
        r"|(?:don't|dont|do not|didn't|didnt|did not|haven't|havent|have not) (?:have|submit|submitted) (?:any |a |their |the )?(?:weekly )?reports?"
        r"|(?:are )?missing (?:their |the )?(?:weekly )?reports?)"
        r"(?: (?:in |for |of |during )?(?:the )?(?P<period>(?:this|current|last|previous) week|week \d{1,2}(?: (?:of )?(?:this|current|last|previous) term)?))?", s)
    if m:
        period = m.group('period') or 'last week'
        if re.fullmatch(r'week \d{1,2}', period):
            period += ' this term'
        return ('missing_weekly_submissions', period)
    return _week_default_previous(text)


# ASYV HoD missing reports v1
import re as _hod_re

def hod_missing_plan(text):
    s = ' '.join(text.casefold().replace('’', "'").strip().rstrip('?.!').split())
    m = _hod_re.fullmatch(r"(?:(?:list(?: of)?|show|which|who are|how many|count) (?:the )?)?(?:hods?|heads? of departments?)(?: who)? (?:(?:are )?without (?:a |any |submitted |their )?(?:weekly )?reports?|(?:have|with) no (?:weekly )?reports?|(?:don't|dont|do not|didn't|didnt|did not|have not|haven't) (?:have|submit|submitted) (?:a |any |their )?(?:weekly )?reports?|(?:are )?missing (?:their )?(?:weekly )?reports?)(?: (?:in |for |of |during )?(week [0-9]{1,2}(?: (?:of )?(?:this|current|last|previous) term)?|this week|last week))?", s)
    if not m: return None
    period = m[1] or 'last week'
    if _hod_re.fullmatch(r'week [0-9]{1,2}', period): period += ' this term'
    return ('hod_missing_week', period, 'count' if s.startswith(('how many','count ')) else 'list')

def _hod_missing_rows(leaders, submitted):
    # Each department has one reporting obligation, not one per leader.
    groups = {}
    for department_id, department, teacher_id, teacher in leaders:
        if department_id not in groups: groups[department_id] = (department, {})
        groups[department_id][1][teacher_id] = teacher or 'Unnamed HoD'
    rows = []
    for did, (department, people) in groups.items():
        if did not in submitted:
            rows.append({'label': department, 'value': '; '.join(sorted(people.values()))})
    return sorted(rows, key=lambda r:r['label'].casefold()), len(groups), len(set(groups)&set(submitted))

_hod_previous_plan = plan
_hod_previous_report = report

def plan(text, *args, **kwargs):
    return hod_missing_plan(text) or _hod_previous_plan(text, *args, **kwargs)

def report(p):
    if p[0] != 'hod_missing_week': return _hod_previous_report(p)
    from datetime import timedelta
    from django.utils import timezone
    from django.db.models import Q
    from registry.models import AcademicYear
    from lfhs_reports.models import LFHSDepartmentLeader, WeeklyHoDReport
    from .asyv_period import resolve
    today = timezone.localdate()
    lo, hi, label = resolve(p[1], today)
    monday = lo - timedelta(days=lo.weekday())
    friday = monday + timedelta(days=4)
    end = min(hi, friday)
    if end < lo: raise ValueError('No instructional weekdays in selected period.')
    years = list(AcademicYear.objects.filter(start_date__lte=lo,end_date__gte=end)[:2])
    if len(years) != 1: raise ValueError('Select a week within one configured academic year.')
    leaders = list(LFHSDepartmentLeader.objects.filter(role='hod', department__is_active=True, start_date__lte=end).filter(Q(end_date__isnull=True)|Q(end_date__gte=lo)).values_list('department_id','department__name','teacher_id','teacher__names').distinct())
    submitted = set(WeeklyHoDReport.objects.filter(academic_year=years[0], week_start=monday).values_list('department_id',flat=True))
    rows, expected, done = _hod_missing_rows(leaders, submitted)
    missing = len(rows)
    summary = f'{expected} departments with effective HoD appointments; {done} have recorded reports; {missing} have no recorded report.'
    note = 'One report per department per Monday-start week. WeeklyHoDReport has no draft/submitted status in the archived schema: existence of a saved report counts as recorded, not proof of submission or completion. Only currently active departments with effective HoD appointments are included. Deputies are not separate reporting obligations; a report by a deputy satisfies the departmental record check. Holidays are not excluded.'
    if today <= friday: note += ' This week may still be in progress; missing does not mean overdue.'
    if not expected: note += ' No eligible HoD assignments were found; completeness cannot be assessed.'
    if len(rows)>150: raise ValueError('Too many departments; no partial result shown.')
    if p[2]=='count': rows=[{'label':'Departments without recorded HoD reports','value':missing}]
    return dict(mode='live',title='HoDs without recorded weekly reports — '+label,rows=rows,unit='HoD name(s)' if p[2]=='list' else 'departments',message=summary,source='LFHSDepartmentLeader / WeeklyHoDReport',period=f'{years[0].name}: {lo} to {end}',as_of=timezone.now().isoformat(),output='table',narrative=dict(summary=summary,findings=[summary],recommendations=['Check missing departmental records and confirm reporting deadlines with the HoDs.'] if missing else [],limitations=note))
