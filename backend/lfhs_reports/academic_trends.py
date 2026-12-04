from datetime import timedelta
from django.db.models import Q, Count, Sum
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from registry.position_dashboards import has_program_oversight, has_dashboard_role
from registry.models import AcademicYear, Term
from academics.models import TeachingAssignment, SubSubjectAssignment
from .models import LFHSDepartmentMember, WeeklyTeacherReport, TeacherReportItem, WeeklyHoDReport, ProjectReport

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def academic_trends(request):
    u = request.user
    if not u.is_active or str(getattr(u, 'life_status', '')).lower() == 'died' or not (u.is_superuser or has_program_oversight(u) or has_dashboard_role(u, 'school_leadership')):
        raise PermissionDenied()
    raw = request.query_params.get('year', '')
    if not raw.isdigit(): raise ValidationError('Select a valid academic year.')
    ay = AcademicYear.objects.filter(pk=int(raw)).first()
    if not ay: raise ValidationError('Select a valid academic year.')
    lo, hi = ay.start_date, min(ay.end_date, timezone.localdate())
    if hi < lo: return Response(dict(weeks=[], terms=[], departments=[], as_of=str(hi)))
    active = Q(end_date__isnull=True) | Q(end_date__gte=lo)
    members = list(LFHSDepartmentMember.objects.filter(start_date__lte=hi).filter(active).values_list('teacher_id','start_date','end_date','department_id','department__name'))
    assignments = []
    for model, field in ((TeachingAssignment,'class_subject__academic_class__academic_year_id'),(SubSubjectAssignment,'class_sub_subject__class_subject__academic_class__academic_year_id')):
        assignments.extend(model.objects.filter(**{field:ay.pk},start_date__lte=hi).filter(active).values_list('teacher_id','start_date','end_date'))
    reports = WeeklyTeacherReport.objects.filter(academic_year=ay,week_start__lte=hi,week_end__gte=lo)
    reporting = list(reports.filter(Q(items__isnull=False)|~Q(other_notes='')).values_list('teacher_id','week_start','week_end').distinct())
    # Bucket activity once by the report's week start, not by every linked class.
    items = list(TeacherReportItem.objects.filter(report__in=reports).values('report__week_start','kind').annotate(records=Count('pk'),quantity=Sum('count')))
    hods = list(WeeklyHoDReport.objects.filter(academic_year=ay,week_start__lte=hi,week_end__gte=lo).values('week_start').annotate(records=Count('pk')))
    projects = list(ProjectReport.objects.filter(project_list__academic_year=ay,created_at__date__range=(lo,hi)).values('created_at__date').annotate(records=Count('pk')))
    deps = sorted({(d,n) for _,_,_,d,n in members},key=lambda x:x[1].lower())
    def overlap(a,b,s,e): return s<=b and (e is None or e>=a)
    def pct(n,d): return round(100*n/d,1) if d else None
    def week_row(a,b):
        eligible = {t for t,s,e in assignments if overlap(a,b,s,e)} | {t for t,s,e,_,_ in members if overlap(a,b,s,e)}
        # Reporting weeks are matched by their Monday; a partially clipped week is still one reporting opportunity.
        monday = a-timedelta(days=a.weekday())
        covered = {t for t,s,e in reporting if s-timedelta(days=s.weekday())==monday and overlap(a,b,s,e)} & eligible
        ds=[]
        mapped=set()
        for dep,name in deps:
            staff={t for t,s,e,d,_ in members if d==dep and overlap(a,b,s,e)}; mapped |= staff
            ds.append(dict(name=name,eligible=len(staff),reported=len(staff&covered)))
        staff=eligible-mapped
        ds.append(dict(name='Without department',eligible=len(staff),reported=len(staff&covered)))
        # Week totals count each record once by its reporting Monday, even across class links.
        counts={k:0 for k in ('assessment','notebook','homeroom','incident','reflection')}
        quantities={'assessment':0,'notebook':0}
        for r in items:
            s=r['report__week_start']
            if s-timedelta(days=s.weekday())==monday and r['kind'] in counts:
                counts[r['kind']]+=r['records']
                if r['kind'] in quantities: quantities[r['kind']]+=r['quantity'] or 0
        counts['hod']=sum(r['records'] for r in hods if r['week_start']-timedelta(days=r['week_start'].weekday())==monday)
        counts['project']=sum(r['records'] for r in projects if a<=r['created_at__date']<=b)
        return dict(start=str(a),end=str(b),eligible=len(eligible),reported=len(covered),percentage=pct(len(covered),len(eligible)),partial=(b< monday+timedelta(days=6)),counts=counts,quantities=quantities,departments=ds)
    # Split calendar weeks at Monday; avoid double counting weeks in term totals by assigning the week to its first in-year day.
    weeks=[]; a=lo
    while a<=hi:
        b=min(a+timedelta(days=6-a.weekday()),hi)
        weeks.append(week_row(a,b)); a=b+timedelta(days=1)
    terms=[]
    for term in Term.objects.filter(academic_year=ay).order_by('number'):
        rows=[w for w in weeks if str(term.start_date)<=w['start']<=str(term.end_date)]
        eligible=sum(w['eligible'] for w in rows); reported=sum(w['reported'] for w in rows)
        ds=[]
        for name in [n for _,n in deps]+['Without department']:
            dd=[d for w in rows for d in w['departments'] if d['name']==name]
            n=sum(d['reported'] for d in dd); den=sum(d['eligible'] for d in dd)
            ds.append(dict(name=name,eligible=den,reported=n,percentage=pct(n,den)))
        terms.append(dict(name=f'Term {term.number}',weeks=len(rows),eligible=eligible,reported=reported,percentage=pct(reported,eligible),departments=ds,counts={k:sum(w['counts'][k] for w in rows) for k in weeks[0]['counts']}))
    return Response(dict(weeks=weeks,terms=terms,departments=[n for _,n in deps]+['Without department'],as_of=str(hi)))
