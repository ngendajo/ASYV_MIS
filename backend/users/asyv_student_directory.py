import re
from collections import defaultdict

# Phase 21.4.2 flexible directory
COLUMNS={'reg':'Reg. number','name':'Student name','gender':'Gender','class_name':'Class','grade':'Grade name','family':'Family','leap':'LEAP programs','mama':'Mama','homeroom':'Homeroom teachers'}
DEFAULT=('reg','name','gender','class_name','grade','family','leap')
ALIASES={
 'reg':r'(?:registration|reg\.?|admission) numbers?|reg\.?\s*no\.?',
 'name':r'(?:full |student )?names?', 'gender':r'gender', 'class_name':r'class(?:es)?',
 'grade':r'grade names?|grades?|cohorts?', 'family':r'famil(?:y|ies)',
 'leap':r'leap programs?(?: (?:they )?(?:attend|attended|participate in))?',
 'mama':r'mamas?|family mothers?', 'homeroom':r'homeroom teachers?'}

def norm(s): return ' '.join(str(s or '').casefold().split())

def plan(text):
    s=norm(text).rstrip('?.!')
    m=re.fullmatch(r'(?:list|show|display|export)(?: (?:all|the))* (?:current )?(?:(female|male) )?(students|girls|boys)(.*)',s)
    if not m: return None
    gender=m[1] or {'girls':'female','boys':'male'}.get(m[2]); tail=m[3].strip()
    scope=target=absence=None; fields=list(DEFAULT)
    # Only consume a bounded, explicit set of filters; never ignore unknown wording.
    if tail.startswith('in '):
        x=re.fullmatch(r'in (.+?)(?= (?:with|without|including|and) |$)(.*)',tail)
        target=x[1].strip(); tail=x[2].strip()
        if re.fullmatch(r'(?:s[456]|ey)(?: [a-z0-9]+){0,3}',target): scope='class'
        else:
            y=re.fullmatch(r'(?:the )?(?:grade|cohort) (.+)|(?:the )?(.+) (?:grade|cohort)',target)
            if y: scope='grade'; target=y[1] or y[2]
            else:
                y=re.fullmatch(r'(?:the )?family (.+)|(?:the )?(.+) family',target)
                if not y: return None
                scope='family'; target=y[1] or y[2]
        if re.search(r'\b(?:last|next|this|year|term|week|month|today|yesterday)\b',target): return None
    if tail.startswith('without '):
        x=re.fullmatch(r'without (clubs?|leap(?: programs?)?)(.*)',tail)
        if not x: return None
        absence='club' if x[1].startswith('club') else 'leap'; tail=x[2].strip()
    if tail:
        x=re.fullmatch(r'(?:with|including|and) (?:their )?(.+)',tail)
        if not x: return None
        # Recognize only explicit allowed columns, not arbitrary user fields.
        rest=x[1]; fields=[]
        while rest:
            match=None
            for key,pattern in ALIASES.items():
                t=re.match(r'(?:'+pattern+r')(?=\s*(?:,| and |$))',rest)
                if t and (match is None or t.end()>match[1].end()): match=(key,t)
            if match is None: return None
            key,t=match
            if key not in fields: fields.append(key)
            rest=rest[t.end():].strip()
            if rest:
                sep=re.match(r'(?:,\s*(?:and\s+)?|and\s+)(?:their\s+)?',rest)
                if not sep: return None
                rest=rest[sep.end():].strip()
                if not rest: return None
        if 'name' not in fields: fields.insert(1 if fields and fields[0]=='reg' else 0,'name')
        if scope and {'class':'class_name','grade':'grade','family':'family'}[scope] not in fields: fields.append({'class':'class_name','grade':'grade','family':'family'}[scope])
        if gender and 'gender' not in fields: fields.append('gender')
        if absence and 'leap' not in fields: fields.append('leap')
    return dict(gender=gender,scope=scope,target=target,absence=absence,fields=fields)

def report(plan):
    from django.utils import timezone
    from registry.models import StudentProfile, StudentEPEnrollment, AcademicYear
    from academics.models import ClassEnrollment, AcademicClass
    from django.db.models import Q
    from registry.models import Grade, Family
    from .asyv_structured import structured
    today=timezone.localdate()
    # A simple identity projection does not require academic-year or LEAP joins.
    if set(plan['fields']) <= {'reg','name'} and not any(plan[k] for k in ('gender','scope','absence')):
        students=StudentProfile.objects.filter(status='ongoing').exclude(user__life_status__iexact='died')
        records=[{k: {'name': name, 'reg': reg}[k] for k in plan['fields']} for name,reg in students.order_by('user__names','pk').values_list('user__names','user__reg_number').iterator(chunk_size=500)]
        summary=f'{len(records)} distinct current students.'
        return dict(mode='live',title='Current student directory',rows=[],unit='students',output='table',message=summary,source='Registry student profiles and users',period=f'Current snapshot: {today}',as_of=timezone.now().isoformat(),structured_table=structured([(k,COLUMNS[k]) for k in plan['fields']],records),narrative=dict(summary=summary,findings=[summary],recommendations=[],limitations='Ongoing students excluding deceased users.'))
    years=list(AcademicYear.objects.filter(start_date__lte=today,end_date__gte=today)[:2])
    if len(years)!=1:
        return dict(mode='live',message='No unique current academic year is configured. Student directory cannot establish current classes.')
    students=StudentProfile.objects.filter(status='ongoing').exclude(user__life_status__iexact='died')
    scope,target=plan['scope'],plan['target']
    classes=AcademicClass.objects.filter(academic_year=years[0],is_active=True).select_related('level_combination__level','level_combination__combination')
    class_ids=set()
    if scope=='class':
        class_ids={c.pk for c in classes if norm(c.name)==target}
        if not class_ids: raise ValueError('No matching current class')
        students=students.filter(pk__in=ClassEnrollment.objects.filter(academic_class_id__in=class_ids,status='active',enrolled_on__lte=today).values('student_id'))
    elif scope=='grade':
        if not Grade.objects.filter(name__iexact=target).exists(): raise ValueError('No matching grade')
        students=students.filter(family__grade__name__iexact=target)
    elif scope=='family':
        if not Family.objects.filter(name__iexact=target).exists(): raise ValueError('No matching family')
        students=students.filter(family__name__iexact=target)
    if plan['gender']:
        g=plan['gender']; students=students.filter(Q(user__gender__iexact=g)|Q(user__gender__iexact=g[0]))
    if plan['absence']:
        eq=StudentEPEnrollment.objects.filter(program__is_active=True)
        if plan['absence']=='club': eq=eq.filter(program__program_type='club')
        students=students.exclude(pk__in=eq.values('student_id'))
    placements=defaultdict(set); programs=defaultdict(set); student_classes=defaultdict(set); home=defaultdict(set)
    for p in ClassEnrollment.objects.filter(student__in=students,status='active',enrolled_on__lte=today,academic_class__is_active=True,academic_class__academic_year=years[0]).select_related('academic_class__level_combination__level','academic_class__level_combination__combination').iterator(chunk_size=500):
        placements[p.student_id].add(p.academic_class.name)
        student_classes[p.student_id].add(p.academic_class_id)
    for e in StudentEPEnrollment.objects.filter(student__in=students,program__is_active=True).select_related('program').iterator(chunk_size=500):
        programs[e.student_id].add(f'{e.program.name} ({e.program.get_program_type_display()})')
    if 'homeroom' in plan['fields']:
        from lfhs_reports.models import HomeroomAssignment
        for a in HomeroomAssignment.objects.filter(academic_class__in=classes,start_date__lte=today,teacher__is_active=True).filter(Q(end_date__isnull=True)|Q(end_date__gte=today)).select_related('teacher'):
            home[a.academic_class_id].add(f'{a.teacher.names} ({a.get_role_display()})')
    records=[]
    for s in students.select_related('user','family__grade','family__mama__user').order_by('user__names','pk').iterator(chunk_size=500):
        records.append(dict(name=s.user.names,reg=s.user.reg_number,gender=s.user.get_gender_display() or 'Not recorded',class_name='; '.join(sorted(placements[s.pk])) or 'Not assigned',grade=s.family.grade.name,family=s.family.name,leap='; '.join(sorted(programs[s.pk])) or 'No active program recorded'))
        if 'mama' in plan['fields']:
            a=s.family.mama
            records[-1]['mama']=a.user.names if a else 'Not assigned'
        if 'homeroom' in plan['fields']:
            records[-1]['homeroom']='; '.join(sorted({name for cid in student_classes[s.pk] for name in home[cid]})) or 'Not assigned'
    summary=f'{len(records)} distinct current students. {sum(r["class_name"]=="Not assigned" for r in records)} without current class placement; {sum(r["leap"]=="No active program recorded" for r in records)} without a recorded active LEAP program.'
    summary += ' Filters: '+', '.join(str(x) for x in (plan['gender'],plan['scope'] and plan['scope']+' '+plan['target'],plan['absence'] and 'without '+plan['absence']) if x)+'.' if any(plan[k] for k in ('gender','scope','absence')) else ''
    note='Ongoing students excluding deceased users. Grade means family cohort. Class uses current academic-year active placements. LEAP lists active program enrollments, not attendance; enrollment has no academic-year field. Multiple placements/programs remain visible in one student row. Mama is the linked family assignment, not verification of employment. Homeroom teachers use effective assignments with active accounts.'
    return dict(mode='live',title='Current student directory',rows=[],unit='students',output='table',message=summary,source='Registry student profiles, academic class enrollments and LEAP enrollments',period=f'Current snapshot: {today}',as_of=timezone.now().isoformat(),structured_table=structured([(k,COLUMNS[k]) for k in plan['fields']],[{k:r[k] for k in plan['fields']} for r in records]),narrative=dict(summary=summary,findings=[summary],recommendations=[],limitations=note))
