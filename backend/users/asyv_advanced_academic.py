
import re
from collections import defaultdict
from datetime import timedelta


def plan(text):
    s=' '.join(text.casefold().replace('’',"'").strip().rstrip('?.!').split())
    term=r'(?:this|current|last|previous) term|term [123](?: of \d{4}[-/]\d{4})?'
    m=re.search(r' (?:for |in |during |of )?('+term+r')$',s)
    scope=m[1] if m else 'this term'
    if m: s=s[:m.start()]
    patterns={
        'never':r'(?:which|list|show|who are) (?:the )?teachers (?:who )?(?:have )?never submitted (?:a |any |their )?weekly reports?',
        'all':r'(?:which|list|show|who are) (?:the )?teachers (?:who )?(?:have )?submitted all (?:their )?weekly reports?',
        'departments':r'(?:rank|compare|show) (?:academic |lfhs )?departments by (?:weekly )?reporting completeness',
        'percent':r'(?:show|list|calculate) (?:each teacher\'s|teachers\'|teacher) weekly reporting percent(?:age)?s?',
        'assessments':r'(?:which|list|show|who are) (?:the )?teachers (?:who )?(?:have not|haven\'t|did not|didn\'t) reported (?:any )?assessments?',
        'notebooks':r'(?:which|list|show|who are) (?:the )?teachers (?:who )?have outstanding notebook checks?',
        'missing_notebooks':r'(?:which|list|show|who are) (?:the )?teachers (?:who )?(?:have not|haven\'t|did not|didn\'t) reported (?:any )?notebook checks?',
    }
    for op,p in patterns.items():
        if re.fullmatch(p,s): return ('advanced_academic',op,scope,())
    m=re.fullmatch(r'compare teacher reporting in weeks? (\d{1,2}) (?:and|vs\.?|versus) (?:week )?(\d{1,2})',s)
    if m: return ('advanced_academic','compare',scope,(int(m[1]),int(m[2])))
    return None


def weeks(start,end):
    monday=start-timedelta(days=start.weekday()); result=[]
    while monday<=end:
        lo=max(start,monday); hi=monday+timedelta(days=4)
        if lo<=hi<=end: result.append((monday,lo,hi))
        monday+=timedelta(days=7)
    return result


def metrics(expected,submitted):
    n=len(expected); k=len(expected & submitted)
    return k,n,round(100*k/n,2) if n else None


def report(p):
    from django.utils import timezone
    from django.db.models import Q
    from django.contrib.auth import get_user_model
    from registry.models import AcademicYear
    from academics.models import TeachingAssignment,SubSubjectAssignment
    from lfhs_reports.models import LFHSDepartmentMember,WeeklyTeacherReport,TeacherReportItem
    from .asyv_period import resolve
    from .asyv_structured import structured
    _,op,scope,numbers=p; today=timezone.localdate()
    lo,hi,_=resolve(scope,today)
    year=list(AcademicYear.objects.filter(start_date__lte=lo,end_date__gte=hi)[:2])
    if len(year)!=1: raise ValueError('Select a term within one configured academic year.')
    year=year[0]; spans=weeks(lo,hi)
    if not spans: raise ValueError('No completed Monday–Friday reporting week in this period.')
    first=lo-timedelta(days=lo.weekday())
    if op=='compare':
        selected={first+timedelta(weeks=n-1) for n in numbers if n>0}
        if len(selected)!=2 or not selected.issubset({w[0] for w in spans}): raise ValueError('Select two different completed weeks within the requested term.')
        spans=[w for w in spans if w[0] in selected]
    # Match Phase 18.4 roster: dated memberships plus subject/sub-subject assignments.
    # Fetch date ranges once, then evaluate each teacher-week without counting duplicates.
    def overlap(q): return q.filter(start_date__lte=hi).filter(Q(end_date__isnull=True)|Q(end_date__gte=lo))
    members=list(overlap(LFHSDepartmentMember.objects.all()).values_list('teacher_id','start_date','end_date','department__name'))
    assignments=[]
    for model,path in ((TeachingAssignment,'class_subject__academic_class__academic_year'),(SubSubjectAssignment,'class_sub_subject__class_subject__academic_class__academic_year')):
        assignments.extend(overlap(model.objects.filter(**{path:year})).values_list('teacher_id','start_date','end_date'))
    expected=set(); dept=defaultdict(set)
    for monday,a,b in spans:
        for tid,start,end,name in members:
            if start<=b and (end is None or end>=a): expected.add((tid,monday)); dept[name].add((tid,monday))
        for tid,start,end in assignments:
            if start<=b and (end is None or end>=a): expected.add((tid,monday))
    ids={t for t,w in expected}; dates=[w[0] for w in spans]
    if not ids: raise ValueError('No eligible teacher appointments found for these weeks; verify the roster.')
    reports=WeeklyTeacherReport.objects.filter(academic_year=year,week_start__in=dates,teacher_id__in=ids)
    submitted=set(reports.filter(status='submitted').values_list('teacher_id','week_start')) & expected
    drafts=(set(reports.filter(status='draft').values_list('teacher_id','week_start')) & expected)-submitted
    names=dict(get_user_model().objects.filter(pk__in=ids).values_list('pk','names'))
    by_teacher=defaultdict(set)
    for pair in expected: by_teacher[pair[0]].add(pair)
    records=[]; rows=[]; unit='percent'; columns=[]
    k,n,pct=metrics(expected,submitted)
    summary=f'{k} of {n} expected teacher-week reports submitted ({pct}%). {len(ids)} distinct eligible teachers; {len(drafts)} draft teacher-weeks.'
    note='Completed Monday–Friday weeks only; no holiday exclusions are configured here. A teacher is eligible if a dated membership or teaching assignment overlaps the instructional week. Submission is status=submitted as recorded now, not necessarily on time. Teachers in multiple departments contribute once to each department, but once overall. Dates and roster, not login status, determine eligibility.'
    if op in ('departments','compare'):
        buckets=dept if op=='departments' else {f'Week {(w-first).days//7+1}':{x for x in expected if x[1]==w} for w in dates}
        columns=[('label','Department' if op=='departments' else 'Academic week'),('expected','Expected'),('submitted','Submitted'),('draft','Draft'),('missing','Not submitted'),('percent','Completeness (%)')]
        for label,pairs in buckets.items():
            a,b,c=metrics(pairs,submitted); records.append(dict(label=label,expected=b,submitted=a,draft=len(pairs&drafts),missing=b-a,percent=c))
        if op=='departments':
            records.sort(key=lambda r:(-r['percent'],r['label']))
            unassigned=expected-set().union(*dept.values()) if dept else expected
            note+=f' {len(unassigned)} expected teacher-weeks have no overlapping department membership and are not ranked.'
        rows=[dict(label=r['label'],value=r['percent'],numerator=r['submitted'],denominator=r['expected']) for r in records if r['percent'] is not None]
    elif op in ('assessments','notebooks','missing_notebooks'):
        kind='assessment' if op=='assessments' else 'notebook'
        items=TeacherReportItem.objects.filter(report__in=reports,kind=kind)
        counts=defaultdict(int); draft_counts=defaultdict(int)
        for tid,w,status,resolved in items.values_list('report__teacher_id','report__week_start','report__status','is_resolved'):
            if (tid,w) not in expected: continue
            if op=='notebooks' and resolved: continue
            counts[tid]+=1
            if status!='submitted': draft_counts[tid]+=1
        columns=[('label','Teacher'),('value','Recorded unresolved items' if op=='notebooks' else 'Recorded items'),('draft','Items in unsubmitted reports')]; unit='items'
        for tid in sorted(ids,key=lambda t:((names.get(t) or '').casefold(),t)):
            if (counts[tid]>0 if op=='notebooks' else counts[tid]==0):
                label=names.get(tid) or 'Unnamed teacher'; records.append(dict(label=label,value=counts[tid],draft=draft_counts[tid])); rows.append(dict(label=label,value=counts[tid]))
        summary=f'{len(records)} of {len(ids)} eligible teachers match the recorded {kind} criteria.'
        note+=' Both draft and submitted items are considered. '+('Outstanding means recorded notebook item with is_resolved=False; this flag does not establish whether a required check was actually missed.' if op=='notebooks' else 'No recorded item does not prove the activity never occurred.')
    else:
        columns=[('label','Teacher'),('expected','Expected weeks'),('submitted','Submitted'),('draft','Draft'),('missing','Not submitted'),('percent','Completeness (%)')]
        for tid,pairs in sorted(by_teacher.items(),key=lambda x:((names.get(x[0]) or '').casefold(),x[0])):
            a,b,c=metrics(pairs,submitted)
            if op=='never' and a!=0 or op=='all' and a!=b: continue
            label=names.get(tid) or 'Unnamed teacher'; records.append(dict(label=label,expected=b,submitted=a,draft=len(pairs&drafts),missing=b-a,percent=c)); rows.append(dict(label=label,value=c,numerator=a,denominator=b))
        summary=f'{len(records)} of {len(ids)} eligible teachers match this request. '+summary
    if len(records)>150: raise ValueError('More than 150 results; narrow the reporting period or request a scoped report.')
    titles={'never':'Teachers with no submitted weekly reports','all':'Teachers with all expected weekly reports submitted','departments':'Academic department reporting completeness','percent':'Weekly reporting completeness by teacher','compare':'Teacher reporting comparison by week','assessments':'Teachers without recorded assessments','notebooks':'Teachers with recorded unresolved notebook checks','missing_notebooks':'Teachers without recorded notebook checks'}
    return dict(mode='live',title=titles[op],rows=rows,structured_table=structured(columns,records),unit=unit,message=summary,source='LFHSDepartmentMember / TeachingAssignment / SubSubjectAssignment / WeeklyTeacherReport / TeacherReportItem',period=f'{year.name}: {scope}, completed weeks {spans[0][0]} to {spans[-1][2]}',as_of=timezone.now().isoformat(),output='table',narrative=dict(summary=summary,findings=[summary],recommendations=['Verify calendar exceptions, appointment dates and recorded evidence before individual follow-up.'],limitations=note))


def tests():
    from datetime import date
    cases=[('Which teachers have never submitted a weekly report this term?','never'),('Which teachers submitted all their weekly reports?','all'),('Rank departments by reporting completeness.','departments'),('Compare teacher reporting in weeks 10 and 11.','compare'),("Show each teacher's weekly reporting percentage.",'percent'),('Which teachers have not reported any assessments this term?','assessments'),('Which teachers have outstanding notebook checks?','notebooks'),('Which teachers have not reported any notebook checks?','missing_notebooks')]
    for q,op in cases: assert plan(q)[1]==op,(q,plan(q))
    assert plan('Who is Joseph?') is None
    assert plan('Rank departments by reporting completeness last term')[2]=='last term'
    assert plan('Compare teacher reporting in weeks 10 and 11')[3]==(10,11)
    assert len(weeks(date(2026,9,7),date(2026,12,2)))==12
    assert weeks(date(2026,9,7),date(2026,9,9))==[]
    assert metrics({(1,1),(1,2),(2,1)},{(1,1),(2,1),(3,1)})==(2,3,66.67)
    assert metrics(set(),set())==(0,0,None)
    print('15 planner, calendar and completeness checks passed.')
