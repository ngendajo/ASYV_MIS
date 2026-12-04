import re
from collections import defaultdict, Counter


def plan(text):
    s=' '.join(text.casefold().replace('’',"'").strip().rstrip('?.!').split())
    scope='this term'
    m=re.search(r' (?:for |in |during )?((?:this|current|last|previous) term)$',s)
    if m: scope=m[1]; s=s[:m.start()]
    m=re.fullmatch(r'(?:show|list|compare|rank) (?:reported )?assessment (?:quantities|counts|totals) (?:by|per) (teacher|department|subject|class)',s)
    if m: return ('assessment_curriculum','assessment',scope,m[1])
    m=re.fullmatch(r'(?:which|list|show) teachers (?:who )?(?:have not|haven\'t|never|did not|didn\'t) (?:administered|reported|recorded|given|administer|report|record|give) (?:any )?(quizzes|quiz|tests|test|homework|assessments)',s)
    if m: return ('assessment_curriculum','missing',scope,{'quizzes':'quiz','tests':'test'}.get(m[1],m[1]))
    m=re.fullmatch(r'(?:show|list|compare) curriculum (?:topic )?completion(?: percentages?)? (?:by|per) (subject|class|teacher|level)',s)
    if m and not re.search(r' term$',text.strip().rstrip('?.!'),re.I): return ('assessment_curriculum','curriculum','current academic year',m[1])
    if s in ('list subjects with incomplete syllabus coverage','show subjects with incomplete syllabus coverage','which teachers have incomplete syllabus coverage','list teachers with incomplete syllabus coverage','which subjects are behind their teaching schedules','which classes are receiving insufficient assessments','which classes received insufficient assessments') and not m:
        if 'behind' in s or 'insufficient' in s: return ('assessment_curriculum','target_required',scope,s)
        if not re.search(r' term$',text.strip().rstrip('?.!'),re.I): return ('assessment_curriculum','incomplete','current academic year','teacher' if 'teachers' in s else 'subject')
    return None


def assessment_type(title):
    s=re.sub(r'[_\s-]+',' ',(title or '').strip().casefold())
    return {'quizzes':'quiz','tests':'test'}.get(s,s)


def quantities(items, links):
    # One item per group, including items linked to multiple class subjects.
    out=Counter()
    for item_id,n in items.items():
        for label in set(links.get(item_id,())) or {'Unassigned'}:
            out[label]+=n or 0
    return out


def report(p):
    from django.utils import timezone
    from django.db.models import Q, Count, F
    from django.contrib.auth import get_user_model
    from registry.models import AcademicYear
    from academics.models import ClassSubject, TopicProgress, TeachingAssignment, SubSubjectAssignment
    from lfhs_reports.models import LFHSDepartmentMember, TeacherReportItem
    from .asyv_period import resolve
    from .asyv_structured import structured
    _,op,scope,arg=p; today=timezone.localdate()
    if op=='target_required':
        raise ValueError('A verified assessment minimum or dated teaching schedule is required to classify performance as insufficient or behind schedule. Ask for assessment quantities by class or curriculum completion by subject instead.')
    if op in ('curriculum','incomplete'):
        ys=list(AcademicYear.objects.filter(start_date__lte=today,end_date__gte=today)[:2])
        if len(ys)!=1: raise ValueError('Exactly one current academic year is required.')
        year=ys[0]
        base=ClassSubject.objects.filter(academic_class__academic_year=year,academic_class__is_active=True)
        subjects=list(base.select_related('subject','academic_class__level_combination__level','academic_class__level_combination').annotate(planned=Count('curriculum__units__topics',distinct=True)))
        done=dict(TopicProgress.objects.filter(class_subject__in=base,status='completed',topic__unit__curriculum_id=F('class_subject__curriculum_id'),completed_date__lte=today).order_by().values_list('class_subject_id').annotate(n=Count('topic_id',distinct=True)))
        owners=defaultdict(set)
        if arg=='teacher':
            for model,path in ((TeachingAssignment,'class_subject_id'),(SubSubjectAssignment,'class_sub_subject__class_subject_id')):
                for sid,tid,name in model.objects.filter(**{path+'__in':[x.pk for x in subjects]},start_date__lte=today).filter(Q(end_date__isnull=True)|Q(end_date__gte=today)).values_list(path,'teacher_id','teacher__names'):
                    owners[sid].add((tid,name))
        buckets=defaultdict(lambda:[0,0,0]); unknown=0
        for cs in subjects:
            if not cs.planned: unknown+=1; continue
            if arg=='teacher': keys=owners[cs.pk] or {(None,'Unassigned')}
            elif arg=='class': keys={(cs.academic_class_id,str(cs.academic_class.name))}
            elif arg=='level': keys={(cs.academic_class.level_combination.level_id,str(cs.academic_class.level_combination.level))}
            else: keys={(cs.subject_id,str(cs.subject))}
            for key in keys:
                b=buckets[key]; b[0]+=cs.planned; b[1]+=done.get(cs.pk,0); b[2]+=1
        records=[dict(label=k[1],planned=v[0],completed=v[1],remaining=v[0]-v[1],percent=round(100*v[1]/v[0],2)) for k,v in buckets.items() if op!='incomplete' or v[1]<v[0]]
        records.sort(key=lambda r:(r['percent'],r['label']))
        columns=[('label',arg.title()),('planned','Planned topics'),('completed','Completed topics'),('remaining','Remaining topics'),('percent','Completion (%)')]
        rows=[dict(label=r['label'],value=r['percent'],numerator=r['completed'],denominator=r['planned']) for r in records]
        note=f'Current academic-year snapshot; {unknown} class-subjects with no planned topics excluded. Missing progress is not recorded complete. Completion is against the full curriculum, not a term deadline. Teacher grouping reflects whole assigned class-subject coverage shared with co-teachers; it does not measure individual responsibility or sub-subject allocations.'
        summary=f'{len(records)} {arg} groups match. Across all configured class-subjects, {sum(done.get(x.pk,0) for x in subjects if x.planned)} of {sum(x.planned for x in subjects)} planned topics are recorded complete.'
        unit='%'; title='Recorded curriculum completion by '+arg; period=f'{year.name}: current snapshot {today}'
    else:
        lo,hi,_=resolve(scope,today)
        ys=list(AcademicYear.objects.filter(start_date__lte=lo,end_date__gte=hi)[:2])
        if len(ys)!=1: raise ValueError('Select a period within one academic year.')
        year=ys[0]; active=Q(end_date__isnull=True)|Q(end_date__gte=lo)
        members=list(LFHSDepartmentMember.objects.filter(start_date__lte=hi).filter(active).values_list('teacher_id','department__name'))
        eligible={t for t,d in members}; departments=defaultdict(set)
        for t,d in members: departments[t].add(d)
        for model,path in ((TeachingAssignment,'class_subject__academic_class__academic_year'),(SubSubjectAssignment,'class_sub_subject__class_subject__academic_class__academic_year')):
            eligible.update(model.objects.filter(**{path:year},start_date__lte=hi).filter(active).values_list('teacher_id',flat=True))
        if not eligible: raise ValueError('No eligible teacher appointments found.')
        names=dict(get_user_model().objects.filter(pk__in=eligible).values_list('pk','names'))
        q=TeacherReportItem.objects.filter(kind='assessment',report__academic_year=year,report__week_start__lte=hi,report__week_end__gte=lo,report__teacher_id__in=eligible).select_related('report','class_subject__subject','class_subject__academic_class__level_combination','class_sub_subject__class_subject__subject','class_sub_subject__class_subject__academic_class__level_combination').prefetch_related('assessment_class_subjects__subject','assessment_class_subjects__academic_class__level_combination')
        items={}; links={}; positive=set()
        for item in q:
            tid=item.report.teacher_id; n=item.count or 0
            if op=='missing' and arg!='assessments' and assessment_type(item.title)!=arg: continue
            if n>0: positive.add(tid)
            items[item.pk]=n
            if arg=='teacher': labels={(tid,names.get(tid) or 'Unnamed teacher')}
            elif arg=='department': labels=departments[tid]
            elif arg in ('class','subject'):
                cs=list(item.assessment_class_subjects.all())
                if item.class_subject_id: cs.append(item.class_subject)
                if item.class_sub_subject_id: cs.append(item.class_sub_subject.class_subject)
                labels={str(x.subject) if arg=='subject' else str(x.academic_class.name) for x in cs}
            else: labels=set()
            links[item.pk]=labels
        if op=='missing':
            records=[dict(label=names.get(t) or 'Unnamed teacher',value=0) for t in sorted(eligible-positive,key=lambda t:(names.get(t) or '',t))]
            columns=[('label','Teacher'),('value','Reported quantity')]; summary=f'{len(records)} of {len(eligible)} eligible teachers have no positive recorded {arg} quantity.'; title='Teachers without positive recorded '+arg+' quantities'
        else:
            totals=quantities(items,links)
            if arg=='teacher':
                for t in eligible: totals.setdefault((t,names.get(t) or 'Unnamed teacher'),0)
            records=[dict(label=k[1] if isinstance(k,tuple) else k,value=v) for k,v in sorted(totals.items(),key=lambda kv:(-kv[1],str(kv[0])))]; columns=[('label',arg.title()),('value','Reported quantity')]; summary=f'{sum(items.values())} assessments recorded across {len(items)} distinct report items; {len(records)} groups displayed.'; title='Assessment quantities by '+arg
        rows=records; unit='reported assessments'; period=f'{year.name}: {lo} to {hi}'
        note='Draft and submitted reports included. Quantities are reported counts, not independently verified activities. Zero recorded quantity does not prove no assessment was administered. Multi-class items and multiple department memberships contribute once to each matching group, so group totals may overlap. Weekly records overlapping the period are included.'
    if len(records)>150: raise ValueError('More than 150 matching groups; use a narrower report.')
    return dict(mode='live',title=title,rows=rows,structured_table=structured(columns,records),unit=unit,message=summary,source='LFHS teacher reports / academic assignments / curriculum topic progress',period=period,as_of=timezone.now().isoformat(),narrative=dict(summary=summary,findings=[summary],recommendations=['Verify reporting completeness and approved teaching or assessment targets before drawing performance conclusions.'],limitations=note))


def tests():
    for question,operation,arg in [('Show assessment quantities by teacher','assessment','teacher'),('Show assessment counts per class last term','assessment','class'),('Which teachers have not administered quizzes this term?','missing','quiz'),('Which teachers have not reported any homework?','missing','homework'),('Show curriculum completion by subject','curriculum','subject'),('Which teachers have incomplete syllabus coverage','incomplete','teacher'),('Which subjects are behind their teaching schedules','target_required','which subjects are behind their teaching schedules')]:
        p=plan(question); assert p and p[1]==operation and p[3]==arg,(question,p)
    assert plan('Show curriculum completion by subject last term') is None
    assert plan('Who is CEO?') is None
    assert quantities({1:3,2:4},{1:['A','A','B'],2:['A']})=={'A':7,'B':3}
    assert assessment_type('End_Of_Unit_Test')=='end of unit test'
    print('11 parser and calculation checks passed.')
