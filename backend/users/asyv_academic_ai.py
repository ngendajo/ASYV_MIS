"""Aggregate-only academic analytics. No generated SQL, personal data or external models."""
import re
from . import asyv_entities
from collections import Counter
from django.db.models import Count, Sum, Q, OuterRef, Subquery
from django.utils import timezone
from registry.models import AcademicYear, Term
from academics.models import TeachingAssignment, SubSubjectAssignment
from lfhs_reports.models import (LFHSDepartmentMember, WeeklyTeacherReport, TeacherReportItem, WeeklyHoDReport, ProjectList, ProjectReport)

PROMPTS = {
 'lfhs_coverage': 'Show teacher reporting coverage for the current week',
 'lfhs_activities': 'Show academic reporting activities for the current term',
 'lfhs_assessments': 'Show assessment quantities by type for the current term',
 'lfhs_notebooks': 'Show notebook checking quantities for the current term',
 'lfhs_hod': 'Show HoD reporting by department for the current term',
 'lfhs_projects': 'Show project progress for the current academic year',
}
PATTERNS = {
 'lfhs_coverage': r'\b(teacher reporting|reporting coverage|missing reports|teachers (?:who|yet to|have|did not|reported))\b',
 'lfhs_activities': r'\b(academic performance|academic reporting|teacher reports|homeroom|reflections|student incidents)\b',
 'lfhs_assessments': r'\b(assessments?|homework|quizzes|quiz|end of unit test)\b',
 'lfhs_notebooks': r'\b(notebooks?|notebook checking)\b',
 'lfhs_hod': r'\b(hod|heads? of department)\b',
 'lfhs_projects': r'\b(projects?|project progress)\b',
}
def suggestions(text):
    return [k for k,p in PATTERNS.items() if re.search(p,text,re.I)]

def allowed(user, keys):
    # The existing AI permission already rejects inactive or restricted accounts.
    # Attendance is granted only to school leadership and executive oversight.
    return set(PROMPTS) if 'attendance' in keys else set()

def compute(key, requested_period=None, filters=None):
    filters=filters or {}
    today=timezone.localdate()
    year=AcademicYear.objects.filter(start_date__lte=today,end_date__gte=today).order_by('-start_date','pk').first()
    if not year and not requested_period:
        return {'mode':'live','message':'No current academic year is configured.'}
    term=Term.objects.filter(academic_year=year,start_date__lte=today,end_date__gte=today).order_by('-start_date','pk').first()
    from datetime import timedelta
    if requested_period:
        lo,hi,_=requested_period
    elif key=='lfhs_coverage':
        lo=max(year.start_date,today-timedelta(days=today.weekday())); hi=today
    elif key=='lfhs_projects':
        lo=year.start_date; hi=today
    elif term:
        lo=term.start_date; hi=today
    else:
        return {'mode':'live','message':'No current term is configured. No term statistics were calculated.'}
    if requested_period:
        lo,hi,_=requested_period
        year=AcademicYear.objects.filter(start_date__lte=lo,end_date__gte=hi).first()
        if not year:
            return {'mode':'live','message':'Choose a period within one configured academic year for LFHS reporting.'}
    reports=WeeklyTeacherReport.objects.filter(academic_year=year,week_start__lte=hi,week_end__gte=lo)
    items=TeacherReportItem.objects.filter(report__in=reports)
    if filters and key in ("lfhs_assessments","lfhs_notebooks"):
        items=asyv_entities.academic_items(items,key,filters,lo,hi)
    rows=[]; unit='records'; note=''; findings=[]
    def row(label,value): return {'label':label,'value':value}
    if key=='lfhs_coverage':
        active=Q(end_date__isnull=True)|Q(end_date__gte=lo)
        eligible=set(LFHSDepartmentMember.objects.filter(start_date__lte=hi).filter(active).values_list('teacher_id',flat=True))
        for model,path in ((TeachingAssignment,'class_subject__academic_class__academic_year'),(SubSubjectAssignment,'class_sub_subject__class_subject__academic_class__academic_year')):
            eligible.update(model.objects.filter(**{path:year},start_date__lte=hi).filter(active).values_list('teacher_id',flat=True))
        reported=set(items.values_list('report__teacher_id',flat=True)) & eligible
        n=len(eligible); done=len(reported); missing=n-done
        rows=[row('Reported',done),row('Yet to report',missing)]; unit='teachers'
        findings=[f'{done} of {n} eligible teachers recorded at least one reporting item.', f'Reporting coverage: {100*done/n:.1f}%.' if n else 'Coverage is undefined because there are no eligible teachers.']
        note='Distinct teachers with overlapping departmental or teaching assignments. At least one item counts as reporting, not completion of every reporting area. Coverage means at least one report during the selected period, not weekly completion across a term.'
        rec='Review missing reports with departments before the reporting deadline; verify assignment dates.'
    elif key=='lfhs_activities':
        counts=dict(items.order_by().values_list('kind').annotate(n=Count('pk')))
        rows=[row(label,counts.get(k,0)) for k,label in [('homeroom','Homeroom meetings'),('assessment','Assessments'),('notebook','Notebook checks'),('incident','Incidents'),('reflection','Reflections')]]
        note='Counts report items, not students, quantities or unique activities. Zero means no recorded items.'; rec='Check reporting completeness before interpreting activity volumes.'
    elif key=='lfhs_assessments':
        totals=Counter()
        for title,n in items.filter(kind='assessment').order_by().values_list('title').annotate(n=Sum('count')):
            label=re.sub(r'[_\s]+',' ',title.strip().lower()).title() or 'Unclassified'; totals[label]+=n or 0
        rows=[row(k,v) for k,v in sorted(totals.items())]; unit='reported assessments'
        note='Sum of reported quantities by recorded assessment type; each item is counted once even if linked to several classes.'; rec='Review assessment distribution alongside curriculum plans; quantity alone does not measure learning.'
    elif key=='lfhs_notebooks':
        q=items.filter(kind='notebook'); n=q.aggregate(n=Sum('count'))['n'] or 0
        rows=[row('Notebooks checked',n)]; unit='notebooks'; note=f'{q.count()} notebook report items. Quantities are recorded checks, not distinct notebooks or students.'; rec='Compare recorded checks with class sizes and expected checking schedules.'
    elif key=='lfhs_hod':
        q=WeeklyHoDReport.objects.filter(academic_year=year,week_start__lte=hi,week_end__gte=lo)
        if 'department' in filters:
            from lfhs_reports.models import LFHSSubDepartment
            q=q.filter(department_id=asyv_entities.exact(LFHSSubDepartment.objects.all(),filters['department']))
        rows=[row(name,n) for name,n in q.order_by().values_list('department__name').annotate(n=Count('pk'))]; note='Counts recorded HoD weekly reports; departments with no records are not listed.'; rec='Check missing departmental reports against the reporting schedule.'
    elif key=='lfhs_projects':
        latest=ProjectReport.objects.filter(project_list_id=OuterRef('pk'),created_at__date__lte=hi).order_by('-created_at','-pk').values('status')[:1]
        q=ProjectList.objects.filter(academic_year=year,created_at__date__lte=hi).annotate(latest=Subquery(latest))
        totals=Counter()
        for status,n in q.order_by().values_list('latest').annotate(n=Count('pk')):
            label=(status or 'No report').replace('_',' ').title(); totals[label]+=n
        rows=[row(k,v) for k,v in sorted(totals.items())]; unit='projects'; note='Each project is counted once using its latest recorded status as of today; all terms in the current academic year.'; rec='Review projects without progress reports and follow up on incomplete projects.'
    else: raise ValueError('Unsupported academic metric')
    if filters:
        note += ' Filters use recorded relationships only; unmapped records are excluded. Multi-class assessment quantities represent the whole report, not a per-class allocation.'
    if len(rows)>150: return {'mode':'live','message':'Too many categories; no partial result shown.'}
    if not findings:
        findings=[f'Total across displayed categories: {sum(r["value"] for r in rows):,} {unit}.'] if rows else ['No matching records were found.']
    return dict(mode='live',title=PROMPTS[key],rows=rows,unit=unit,message=note,source='LFHS academic reporting and assignment records',period=f'{year.name}: {lo} to {hi}',as_of=timezone.now().isoformat(),narrative=dict(summary=' '.join(findings),findings=findings,recommendations=[rec],limitations=note))
