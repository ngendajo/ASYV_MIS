from django.db.models import Q, Count, Sum
from django.utils import timezone
from .models import LFHSDepartmentMember, LFHSDepartmentLeader, LFHSSubDepartment
from django.utils.dateparse import parse_date
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from registry.position_dashboards import has_program_oversight, has_dashboard_role
from registry.models import AcademicYear
from .models import WeeklyTeacherReport, TeacherReportItem, WeeklyHoDReport, ProjectList, ProjectReport


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def academic_performance(request):
    return _academic_performance(request)

def _academic_performance(request, export_all=False):
    u = request.user
    if not u.is_active or str(getattr(u, 'life_status', '')).lower() == 'died' or not (u.is_superuser or has_program_oversight(u) or has_dashboard_role(u, 'school_leadership')):
        raise PermissionDenied()
    p = request.query_params
    year = p.get('year', '')
    if not year.isdigit() or not AcademicYear.objects.filter(pk=int(year)).exists():
        raise ValidationError('Select a valid academic year.')
    mode = p.get('mode', 'teacher')
    if mode not in ('teacher', 'hod', 'project', 'roster', 'item'):
        raise ValidationError('Unknown report area.')
    try:
        start = parse_date(p['start']) if p.get('start') else None
        end = parse_date(p['end']) if p.get('end') else None
    except (ValueError, TypeError):
        raise ValidationError('Invalid date range.')
    if (p.get('start') and start is None) or (p.get('end') and end is None) or (start and end and start > end):
        raise ValidationError('Invalid date range.')
    teachers = WeeklyTeacherReport.objects.filter(academic_year_id=year)
    hods = WeeklyHoDReport.objects.filter(academic_year_id=year)
    projects = ProjectList.objects.filter(academic_year_id=year)
    progress = ProjectReport.objects.filter(project_list__academic_year_id=year)
    if start:
        teachers = teachers.filter(week_end__gte=start)
        hods = hods.filter(week_end__gte=start)
        progress = progress.filter(created_at__date__gte=start)
    if end:
        teachers = teachers.filter(week_start__lte=end)
        hods = hods.filter(week_start__lte=end)
        progress = progress.filter(created_at__date__lte=end)
    items = TeacherReportItem.objects.filter(report__in=teachers)
    stats = {'teacher': teachers.count(), 'hod': hods.count(), 'project': progress.count(), 'projects': projects.count(), 'teacher_items': items.count(), 'reporting_teachers': teachers.values('teacher_id').distinct().count()}
    breakdown = {r['kind']: {'records': r['records'], 'quantity': r['quantity'] or 0} for r in items.values('kind').annotate(records=Count('pk'), quantity=Sum('count'))}
    project_status = list(progress.values('status').annotate(records=Count('pk')).order_by('status'))
    ay = AcademicYear.objects.get(pk=year)
    lo = max(start or ay.start_date, ay.start_date)
    hi = min(end or timezone.localdate(), ay.end_date, timezone.localdate())
    memberships = list(LFHSDepartmentMember.objects.filter(start_date__lte=hi).filter(Q(end_date__isnull=True)|Q(end_date__gte=lo)).select_related('department','teacher')) if lo <= hi else []
    leaders = list(LFHSDepartmentLeader.objects.filter(role='hod',start_date__lte=hi).filter(Q(end_date__isnull=True)|Q(end_date__gte=lo)).select_related('teacher')) if lo <= hi else []
    reporting = set(teachers.filter(Q(items__isnull=False)|~Q(other_notes='')).values_list('teacher_id',flat=True).distinct())
    # Count distinct teachers, not only those with departmental memberships.
    from academics.models import TeachingAssignment, SubSubjectAssignment
    departmental_ids = {m.teacher_id for m in memberships}
    assigned_ids = set()
    if lo <= hi:
        for model, year_path in (
            (TeachingAssignment, 'class_subject__academic_class__academic_year_id'),
            (SubSubjectAssignment, 'class_sub_subject__class_subject__academic_class__academic_year_id'),
        ):
            qs = model.objects.filter(**{year_path: year}, start_date__lte=hi).filter(Q(end_date__isnull=True) | Q(end_date__gte=lo))
            assigned_ids.update(qs.values_list('teacher_id', flat=True))
    eligible = departmental_ids | assigned_ids
    stats['total_teachers'] = len(eligible)
    stats['unmapped_teachers'] = len(eligible - departmental_ids)
    stats['eligible_reporting_teachers'] = len(eligible & reporting)
    departments = []
    for dep in LFHSSubDepartment.objects.filter(Q(is_active=True)|Q(pk__in={m.department_id for m in memberships})).order_by('name'):
        staff = {m.teacher_id:m.teacher.names for m in memberships if m.department_id==dep.pk}
        covered = set(staff)&reporting
        departments.append(dict(id=dep.pk,name=dep.name,description=dep.description,eligible=len(staff),reporting=len(covered),percentage=round(100*len(covered)/len(staff),1) if staff else None,hods=sorted({l.teacher.names for l in leaders if l.department_id==dep.pk}),teachers=[dict(name=name,reported=tid in covered) for tid,name in sorted(staff.items(),key=lambda v:v[1].lower())]))
    unmapped = eligible - departmental_ids
    if unmapped:
        from django.contrib.auth import get_user_model
        staff = dict(get_user_model().objects.filter(pk__in=unmapped).values_list('pk','names'))
        covered = unmapped & reporting
        departments.append(dict(id='unmapped', name='Teachers without departmental membership', description='Teaching assignments exist for the selected period, but departmental membership is missing.', eligible=len(unmapped), reporting=len(covered), percentage=round(100*len(covered)/len(unmapped),1), hods=[], teachers=[dict(name=name, reported=tid in covered) for tid,name in sorted(staff.items(),key=lambda v:v[1].lower())]))
    stats['not_reporting_teachers'] = len(eligible - reporting)
    coverage = dict(eligible=len(eligible),reporting=len(eligible&reporting),percentage=round(100*len(eligible&reporting)/len(eligible),1) if eligible else None)
    search = p.get('search', '').strip()[:200]
    pager = PageNumberPagination(); pager.page_size = 30
    def paginate(qs, req):
        return qs if export_all else pager.paginate_queryset(qs, req)
    if mode == 'roster':
        from django.contrib.auth import get_user_model
        ids = set(eligible)
        department = p.get('department', '')
        if department == 'unmapped': ids &= unmapped
        elif department:
            if not department.isdigit(): raise ValidationError('Invalid department.')
            ids &= {m.teacher_id for m in memberships if m.department_id == int(department)}
        status = p.get('reported', '')
        if status == 'yes': ids &= reporting
        elif status == 'no': ids -= reporting
        elif status: raise ValidationError('Invalid reporting status.')
        qs = get_user_model().objects.filter(pk__in=ids)
        if search: qs = qs.filter(Q(names__icontains=search)|Q(reg_number__icontains=search))
        page = paginate(qs.order_by('names','pk'), request)
        rows = [dict(id=t.pk,name=t.names,departments=sorted({m.department.name for m in memberships if m.teacher_id==t.pk}),reported=t.pk in reporting) for t in page]
    elif mode == 'item':
        kind = p.get('kind', '')
        if kind not in ('homeroom','assessment','notebook','incident','reflection'): raise ValidationError('Invalid report kind.')
        qs = items.filter(kind=kind)
        # LFHS_API_OPTIMIZATION_V1
        assessment_type = p.get('assessment_type', '').strip().lower()
        if assessment_type:
            allowed = {'quiz', 'test', 'end_of_unit_test', 'homework', 'assignment', 'midterm', 'project', 'exam', 'assessment', 'practical', 'presentation', 'other'}
            if kind != 'assessment' or assessment_type not in allowed:
                raise ValidationError('Invalid assessment type.')
            from django.db.models.functions import Lower, Trim, Replace
            from django.db.models import Value
            # Normalize casing and separators, but do not search description text for a type.
            qs = qs.annotate(_assessment_type=Replace(Replace(Lower(Trim('title')), Value(' '), Value('_')), Value('-'), Value('_')))
            aliases = {'practical': ['practical', 'practical_assessment'], 'midterm': ['midterm', 'mid_term'], 'exam': ['exam', 'examination'], 'homework': ['homework', 'home_work']}
            qs = qs.filter(_assessment_type__in=aliases.get(assessment_type, [assessment_type]))
        if search:
            qs = qs.filter(Q(report__teacher__names__icontains=search)|Q(title__icontains=search)|Q(description__icontains=search)|Q(class_subject__subject__name__icontains=search)|Q(assessment_class_subjects__subject__name__icontains=search)|Q(class_sub_subject__sub_subject__name__icontains=search)).distinct()
        qs = qs.select_related('report__teacher','class_subject__academic_class','class_subject__subject','class_sub_subject__sub_subject','homeroom_class').prefetch_related('assessment_class_subjects__academic_class','assessment_class_subjects__subject').order_by('-report__week_start','-pk')
        page = paginate(qs, request)
        rows = []
        for i in page:
            links = sorted({f'{cs.academic_class.name} — {cs.subject.name}' for cs in ([i.class_subject] if i.class_subject_id else []) + list(i.assessment_class_subjects.all())})
            if i.homeroom_class_id: links.append(i.homeroom_class.name)
            rows.append(dict(id=i.pk,name=i.report.teacher.names,period=f'{i.report.week_start} – {i.report.week_end}',title=i.title,description=i.description,count=i.count,classes=links,sub_subject=i.class_sub_subject.sub_subject.name if i.class_sub_subject_id else '',resolved=i.is_resolved,priority=i.priority))
    elif mode == 'teacher':
        qs = teachers
        if search:
            qs = qs.filter(Q(teacher__names__icontains=search)|Q(other_notes__icontains=search)|Q(items__title__icontains=search)|Q(items__description__icontains=search)|Q(items__class_subject__subject__name__icontains=search)).distinct()
        qs = qs.select_related('teacher').prefetch_related('items__class_subject__academic_class', 'items__class_subject__subject', 'items__class_sub_subject__sub_subject', 'items__homeroom_class', 'items__assessment_class_subjects__academic_class', 'items__assessment_class_subjects__subject').order_by('-week_start','-pk')
        page = paginate(qs, request)
        rows = []
        for r in page:
            details = []
            for i in r.items.all():
                links = []
                for cs in ([i.class_subject] if i.class_subject_id else []) + list(i.assessment_class_subjects.all()):
                    label = f'{cs.academic_class.name} — {cs.subject.name}'
                    if label not in links: links.append(label)
                if i.homeroom_class_id: links.append(i.homeroom_class.name)
                details.append(dict(id=i.pk, kind_key=i.kind, priority=i.priority, resolved=i.is_resolved, kind=i.get_kind_display(), title=i.title, description=i.description, count=i.count, classes=links, sub_subject=i.class_sub_subject.sub_subject.name if i.class_sub_subject_id else ''))
            deps = [m.department.name for m in memberships if m.teacher_id==r.teacher_id and m.start_date<=r.week_end and (m.end_date is None or m.end_date>=r.week_start)]
            dep_ids = {m.department_id for m in memberships if m.teacher_id==r.teacher_id and m.department.name in deps}
            heads = sorted({l.teacher.names for l in leaders if l.department_id in dep_ids and l.start_date<=r.week_end and (l.end_date is None or l.end_date>=r.week_start)})
            rows.append(dict(id=r.pk, departments=sorted(set(deps)), heads=heads, name=r.teacher.names, period=f'{r.week_start} – {r.week_end}', notes=r.other_notes, items=details))
    elif mode == 'hod':
        qs = hods
        if search: qs = qs.filter(Q(department__name__icontains=search)|Q(submitted_by__names__icontains=search)|Q(collaboration_teamwork__icontains=search)|Q(hod_notes_reflections__icontains=search))
        page = paginate(qs.select_related('department','submitted_by').order_by('-week_start','-pk'), request)
        rows = [dict(id=r.pk, name=r.department.name, period=f'{r.week_start} – {r.week_end}', submitted_by=r.submitted_by.names, created_at=r.created_at, teamwork=r.collaboration_teamwork, notes=r.hod_notes_reflections) for r in page]
    else:
        qs = progress
        if search: qs = qs.filter(Q(project_list__title__icontains=search)|Q(description__icontains=search)|Q(status__icontains=search)|Q(project_list__legacy_subject__icontains=search)|Q(project_list__legacy_combination__icontains=search)|Q(project_list__class_subject__subject__name__icontains=search))
        page = paginate(qs.select_related('project_list__class_subject__academic_class','project_list__class_subject__subject','project_list__class_sub_subject__sub_subject').order_by('-created_at','-pk'), request)
        rows = []
        for r in page:
            obj = r.project_list; cs = obj.class_subject
            rows.append(dict(id=r.pk, name=obj.title, period=r.created_at.date().isoformat(), term=obj.term, class_name=cs.academic_class.name if cs else ' '.join([obj.legacy_level,obj.legacy_combination]).strip(), subject=cs.subject.name if cs else obj.legacy_subject, sub_subject=obj.class_sub_subject.sub_subject.name if obj.class_sub_subject_id else '', mapped=bool(cs), status=r.status, notes=r.description))
    return Response(dict(stats=stats, coverage=coverage, departments=departments, breakdown=breakdown, project_status=project_status, count=len(rows) if export_all else pager.page.paginator.count, next=False if export_all else bool(pager.get_next_link()), results=rows))
