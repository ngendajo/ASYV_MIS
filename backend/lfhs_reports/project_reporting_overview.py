from django.db.models import Q, OuterRef, Subquery
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from registry.position_dashboards import has_program_oversight, has_dashboard_role
from .models import ProjectList, ProjectReport
from .project_weekly_data import project_update_data
from academics.models import TeachingAssignment, SubSubjectAssignment

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def project_reporting_overview(request):
    return _project_reporting_overview(request)

def _project_reporting_overview(request, export_all=False):
    u=request.user
    if not u.is_active or not (u.is_superuser or has_program_oversight(u) or has_dashboard_role(u,'school_leadership')):
        raise PermissionDenied()
    p=request.query_params
    year=p.get('year','')
    if not year.isdigit(): raise ValidationError('Select an academic year.')
    qs=ProjectList.objects.filter(academic_year_id=int(year))
    term=p.get('term','').strip()
    if term: qs=qs.filter(Q(term__iexact=term)|Q(term__iexact=term.replace(' ', '_'))|Q(term__iexact=term.replace('Term ',''))|Q(term__iexact='All terms')|Q(term__iexact='all_terms')|Q(term__exact=''))
    search=p.get('search','').strip()[:200]
    if search:
        qs=qs.filter(Q(title__icontains=search)|Q(description__icontains=search)|Q(legacy_level__icontains=search)|Q(legacy_combination__icontains=search)|Q(legacy_subject__icontains=search)|Q(class_subject__subject__name__icontains=search)|Q(reports__description__icontains=search)).distinct()
    latest=ProjectReport.objects.filter(project_list_id=OuterRef('pk')).order_by('-created_at','-pk')
    qs=qs.annotate(latest_status=Subquery(latest.values('status')[:1]))
    stats={k:qs.filter(latest_status__iexact=k).count() for k in ('assigned','in_progress','completed')}
    stats['no_report']=qs.filter(latest_status__isnull=True).count()
    stats['total']=qs.count()
    stats['other']=stats['total']-sum(stats[k] for k in ('assigned','in_progress','completed','no_report'))
    stats['reports']=ProjectReport.objects.filter(project_list_id__in=qs.values('pk')).count()
    status=p.get('status','')
    if status in ('assigned','in_progress','completed'): qs=qs.filter(latest_status__iexact=status)
    elif status=='no_report': qs=qs.filter(latest_status__isnull=True)
    elif status=='other': qs=qs.exclude(latest_status__isnull=True).exclude(Q(latest_status__iexact='assigned')|Q(latest_status__iexact='in_progress')|Q(latest_status__iexact='completed'))
    elif status: raise ValidationError('Invalid project status.')
    pager=PageNumberPagination(); pager.page_size=30
    def paginate(qs, req):
        return qs if export_all else pager.paginate_queryset(qs, req)
    page=paginate(qs.select_related('class_subject__academic_class','class_subject__subject','class_sub_subject__sub_subject').prefetch_related('reports').order_by('-created_at','-pk'),request)
    rows=[]
    for obj in page:
        cs=obj.class_subject
        candidates = []
        if obj.class_sub_subject_id:
            candidates = list(SubSubjectAssignment.objects.filter(class_sub_subject_id=obj.class_sub_subject_id,start_date__lte=obj.created_at.date()).filter(Q(end_date__isnull=True)|Q(end_date__gte=obj.created_at.date())).values_list('teacher__names',flat=True).distinct())
        elif cs:
            candidates = list(TeachingAssignment.objects.filter(class_subject_id=cs.pk,start_date__lte=obj.created_at.date()).filter(Q(end_date__isnull=True)|Q(end_date__gte=obj.created_at.date())).values_list('teacher__names',flat=True).distinct())
        rows.append(dict(teachers=sorted(set(candidates)),id=obj.pk,title=obj.title,description=obj.description,term=obj.term,class_name=cs.academic_class.name if cs else ' '.join([obj.legacy_level,obj.legacy_combination]).strip(),subject=cs.subject.name if cs else obj.legacy_subject,sub_subject=obj.class_sub_subject.sub_subject.name if obj.class_sub_subject else '',mapped=bool(cs),latest_status=obj.latest_status,assigned_on=obj.assigned_on,due_on=obj.due_on,expected_count=obj.expected_count,count_unit=obj.count_unit,reports=[project_update_data(r) for r in obj.reports.all()]))
    return Response(dict(count=len(rows) if export_all else pager.page.paginator.count, next=False if export_all else bool(pager.get_next_link()),results=rows,stats=stats))
