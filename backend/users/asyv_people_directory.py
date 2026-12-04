"""Bounded reporting only. Called inside the existing executive-authorized read-only staff transaction."""

def entry(people, identity, name):
    return people.setdefault(identity, {'name':name or 'Unnamed person','categories':set(),'classes':set(),'families':set(),'cohorts':set(),'appointments':set()})

def records_for(people):
    return [dict(name=p['name'], **{k:'; '.join(sorted(p[k])) or '—' for k in ('categories','classes','families','cohorts','appointments')}) for _,p in sorted(people.items(),key=lambda pair:(pair[1]['name'].casefold(),pair[0]))]

def report_people(scope, query, staff, today, person_matches):
    from django.utils import timezone
    from registry.models import StudentProfile
    from academics.models import ClassEnrollment
    from .asyv_structured import structured
    # Phase 18.3 profile details
    profile=scope=='profile'
    if profile: scope='all'
    if scope not in ('all','staff','student','alumni'):
        raise ValueError('Invalid people search scope')
    people={}; limit=100
    # Phase 18.4 initials: allow candidate names without literal initials.
    def narrowed(q, field):
        words=query.split()
        if len(words)==1 and 2<=len(words[0])<=4 and words[0].isalpha(): return q
        for word in words: q=q.filter(**{field+'__icontains':word})
        return q
    def too_many():
        return {'mode':'live','message':'More than 100 distinct people match. Enter a fuller registered name to narrow the search.'}
    if scope in ('all','staff'):
        for a in narrowed(staff,'user__names').select_related('user','position','department').order_by('user_id','pk').iterator(chunk_size=200):
            if not person_matches(query,a.user.names): continue
            p=entry(people,a.user_id,a.user.names)
            p['categories'].add('Staff'); p['appointments'].add(f'{a.position.name} / {a.department.name}')
            if len(people)>limit: return too_many()
    if scope in ('all','student','alumni'):
        statuses={'student':['ongoing'],'alumni':['graduated'],'all':['ongoing','graduated']}[scope]
        profiles=narrowed(StudentProfile.objects.filter(status__in=statuses).exclude(user__life_status__iexact='died'),'user__names').select_related('user','family__grade').order_by('pk')
        students={}
        for s in profiles.iterator(chunk_size=200):
            if not person_matches(query,s.user.names): continue
            p=entry(people,s.user_id,s.user.names)
            p['categories'].add('Current student' if s.status=='ongoing' else 'Alumni')
            p['families'].add(s.family.name); p['cohorts'].add(s.family.grade.name)
            if s.status=='ongoing': students[s.pk]=s.user_id
            if len(people)>limit: return too_many()
        if students:
            placements=ClassEnrollment.objects.filter(student_id__in=students,status='active',enrolled_on__lte=today,academic_class__is_active=True,academic_class__academic_year__start_date__lte=today,academic_class__academic_year__end_date__gte=today).select_related('academic_class__level_combination__level','academic_class__level_combination__combination')
            for placement in placements.iterator(chunk_size=200):
                people[students[placement.student_id]]['classes'].add(placement.academic_class.name)
            for uid in students.values():
                if not people[uid]['classes']: people[uid]['classes'].add('No current class recorded')
    records=records_for(people)
    if profile and len(people)==1 and not (len(query.split())==1 and 2<=len(query)<=4 and query.isalpha()):
        from django.db.models import Q
        from lfhs_reports.models import HomeroomAssignment
        uid=next(iter(people))
        details=records[0]
        mamas=set(); homerooms=set()
        current=StudentProfile.objects.filter(user_id=uid,status='ongoing').exclude(user__life_status__iexact='died').select_related('family__mama__user')
        for student in current:
            mama=student.family.mama
            if mama: mamas.add(mama.user.names)
        class_ids=ClassEnrollment.objects.filter(student__in=current,status='active',enrolled_on__lte=today,academic_class__is_active=True,academic_class__academic_year__start_date__lte=today,academic_class__academic_year__end_date__gte=today).values_list('academic_class_id',flat=True)
        assignments=HomeroomAssignment.objects.filter(academic_class_id__in=class_ids,start_date__lte=today,teacher__is_active=True).filter(Q(end_date__isnull=True)|Q(end_date__gte=today)).select_related('teacher','academic_class__level_combination__level','academic_class__level_combination__combination')
        for a in assignments:
            homerooms.add(f'{a.academic_class.name}: {a.teacher.names} ({a.get_role_display()})')
        labels=[('name','Full name'),('categories','Category'),('classes','Current class'),('families','Family'),('cohorts','Cohort'),('appointments','Position / department')]
        fields=[{'label':label,'value':details[key]} for key,label in labels]
        if 'Current student' in people[uid]['categories']:
            fields.extend([{'label':'Registered Mama','value':'; '.join(sorted(mamas)) or 'Not recorded'},{'label':'Current homeroom teachers','value':'; '.join(sorted(homerooms)) or 'Not recorded'}])
        summary='One distinct registered person matches the supplied name.'
        return dict(mode='live',title='Profile: '+details['name'],rows=fields,unit='Registered details',message=summary,source='Registry and current academic assignments',period=f'Current snapshot: {today}',as_of=timezone.now().isoformat(),output='table',structured_table=structured([('label','Field'),('value','Registered information')],fields),narrative=dict(summary=summary,findings=[summary],recommendations=[],limitations='Mama is the registered family link, not independently verified employment. No contact details or internal IDs displayed. Current class and homeroom assignments only.'))
    if not records: return {'mode':'live','message':'No matching registered people in the requested categories. Try another registered name.'}
    counts={k:sum(k in p['categories'] for p in people.values()) for k in ('Staff','Current student','Alumni')}
    title='Registered people matching '+query.title()
    summary=f'{len(people)} distinct registered people match. '
    summary+='; '.join(f'{k}: {v}' for k,v in counts.items() if scope=='all' or (scope,k) in [('staff','Staff'),('student','Current student'),('alumni','Alumni')])+'.'
    if profile and len(people)>1: summary+=' Multiple people match; use a fuller name before requesting an individual profile.'
    note='Exact name tokens or possible consecutive initials; initials can match multiple people and are not verified aliases. Staff use existing employment eligibility; students are ongoing and alumni graduated, excluding deceased users. Categories can overlap for one person. Class is current only; cohort is the registered family cohort. No internal IDs or contact details displayed.'
    rows=[{'label':r['name'],'value':' | '.join(r[k] for k in ('categories','classes','families','cohorts','appointments') if r[k]!='—')} for r in records]
    return dict(mode='live',title=title,rows=rows,unit='Category / distinguishing details',message=summary,source='Registry profiles, staff appointments and academic class enrollments',period=f'Current snapshot: {today}',as_of=timezone.now().isoformat(),output='table',structured_table=structured([('name','Full name'),('categories','Category'),('classes','Current class'),('families','Family'),('cohorts','Cohort'),('appointments','Position / department')],records),narrative=dict(summary=summary,findings=[summary],recommendations=['Use a fuller registered name if several people match.'] if len(people)>1 else [],limitations=note))
