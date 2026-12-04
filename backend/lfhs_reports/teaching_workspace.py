from datetime import timedelta
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from academics.models import TeachingAssignment, SubSubjectAssignment
from registry.models import AcademicYear
from registry.position_dashboards import has_program_oversight
from . import models as m, serializers as s


def active(q, day):
    return q.filter(start_date__lte=day).filter(Q(end_date__isnull=True)|Q(end_date__gte=day))


def eligible(u):
    return u.is_authenticated and u.is_active and str(getattr(u,'life_status','')).lower()!='died'


def assignments(ids, year, day):
    result=[]
    for model, path in [(TeachingAssignment,'class_subject'),(SubSubjectAssignment,'class_sub_subject__class_subject')]:
        q=active(model.objects.filter(teacher_id__in=ids, **{path+'__academic_class__academic_year_id':year}),day)
        for a in q.select_related(path+'__academic_class__level_combination',path+'__subject', 'teacher'):
            sub=getattr(a,'class_sub_subject',None)
            cs=sub.class_subject if sub else a.class_subject
            result.append(dict(teacher=a.teacher_id,teacher_name=a.teacher.names, class_id=cs.academic_class_id,class_name=cs.academic_class.name,subject=cs.subject.name,sub_subject=sub.sub_subject.name if sub else '',class_subject=cs.pk,class_sub_subject=sub.pk if sub else None,role=a.role))
    return result


@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic
def teaching_workspace(request):
    u=request.user
    if not eligible(u): raise PermissionDenied()
    today=timezone.localdate()
    p=request.query_params if request.method=='GET' else request.data
    year=AcademicYear.objects.filter(pk=p.get('year') if str(p.get('year','')).isdigit() else None).first()
    try: day=parse_date(str(p.get('date','')))
    except ValueError: day=None
    if not year or not day or not year.start_date<=day<=year.end_date: raise ValidationError('Select a date inside the academic year.')
    start=day-timedelta(days=day.weekday()); end=start+timedelta(days=4)
    term=year.terms.filter(start_date__lte=day,end_date__gte=day).first()
    leaders=active(m.LFHSDepartmentLeader.objects.filter(teacher=u),today)
    oversight=has_program_oversight(u)
    from registry.position_dashboards import has_dashboard_role
    oversight=oversight or has_dashboard_role(u,'school_leadership')
    dep_ids=list(m.LFHSSubDepartment.objects.values_list('pk',flat=True)) if oversight else list(leaders.values_list('department_id',flat=True))
    own=assignments([u.pk],year.pk,day)
    homerooms=m.HomeroomAssignment.objects.filter(teacher=u,academic_class__academic_year=year,start_date__lte=min(end,today)).filter(Q(end_date__isnull=True)|Q(end_date__gte=start)).select_related('academic_class__level_combination__level','academic_class__level_combination__combination')
    homeroom_choices=[dict(id=h.academic_class_id,name=h.academic_class.name,role=h.role) for h in homerooms]
    teacher_ok=bool(active(TeachingAssignment.objects.filter(teacher=u),today).exists() or active(SubSubjectAssignment.objects.filter(teacher=u),today).exists() or active(m.LFHSDepartmentMember.objects.filter(teacher=u),today).exists() or leaders.exists() or active(m.HomeroomAssignment.objects.filter(teacher=u),today).exists())
    if not (teacher_ok or oversight): raise PermissionDenied()
    dep=str(p.get('department') or '')
    if dep and (not dep.isdigit() or int(dep) not in dep_ids): raise PermissionDenied()
    members=list(active(m.LFHSDepartmentMember.objects.filter(department_id=dep),today).values_list('teacher_id',flat=True)) if dep else []
    mode=p.get('mode','teacher')
    if mode=='hod' and not dep_ids: raise PermissionDenied()
    if mode not in ('teacher','hod'): raise ValidationError('Invalid workspace.')
    ids=list(set(members+list(active(m.LFHSDepartmentLeader.objects.filter(department_id=dep),today).values_list('teacher_id',flat=True)))) if mode=='hod' and dep else [u.pk] if mode=='teacher' else []
    rows=assignments(ids,year.pk,day)
    allowed={(a['class_subject'],a['class_sub_subject']) for a in own}
    readable={(a['class_subject'],a['class_sub_subject']) for a in rows}
    def projects(pairs):
        q=Q(pk__in=[])
        for cs,sub in pairs:q|=Q(class_subject_id=cs,class_sub_subject_id=sub)
        return m.ProjectList.objects.filter(q,academic_year=year)
    def text(key,limit=10000):
        v=str(p.get(key) or '').strip()
        if len(v)>limit: raise ValidationError(key+' is too long.')
        return v
    def integer(key,default=0):
        try: v=int(p.get(key,default))
        except (TypeError,ValueError): raise ValidationError('Invalid '+key)
        if not 0<=v<=100000:raise ValidationError('Invalid '+key)
        return v
    if request.method=='POST':
        action=p.get('action')
        if day>today:raise ValidationError('Future reporting dates are not allowed.')
        if action in ('item','notes','delete_item'):
            if mode!='teacher' or not teacher_ok:raise PermissionDenied()
            report,_=m.WeeklyTeacherReport.objects.get_or_create(teacher=u,academic_year=year,week_start=start,defaults={'week_end':end})
            if action=='notes':
                report.other_notes=text('description');report.save(update_fields=['other_notes','updated_at'])
            elif action=='delete_item':
                report.items.filter(pk=integer('id')).delete()
            else:
                kind=text('kind',20); desc=text('description')
                if kind not in dict(m.TeacherReportItem.TYPES) or not desc:raise ValidationError('Select a report type and enter details.')
                cs=integer('class_subject') or None
                hc=integer('homeroom_class') or None
                if kind=='homeroom':
                    if hc not in {h['id'] for h in homeroom_choices}:raise PermissionDenied('Only an appointed homeroom teacher can report for this class and week.')
                    cs=None
                else:
                    hc=None
                    if cs and cs not in {a[0] for a in allowed}:raise PermissionDenied('Not your teaching assignment.')
                # ASYV_REPORT_SUBSUBJECT_V1
                sub=integer('class_sub_subject') or None
                if kind=='homeroom' and sub:raise ValidationError('Homeroom meetings cannot have a sub-subject.')
                if sub and (cs,sub) not in allowed:raise PermissionDenied('Not your sub-subject teaching assignment.')
                if p.get('id') and 'class_sub_subject' not in p:
                    previous=report.items.filter(pk=integer('id')).first()
                    sub=getattr(previous,'class_sub_subject_id',None)
                    if sub and (kind=='homeroom' or (cs,sub) not in allowed):raise ValidationError('Select a valid sub-subject or clear it explicitly.')
                # ASYV_MULTICLASS_ASSESSMENTS_V1
                previous_item = report.items.filter(pk=integer('id')).first() if p.get('id') else None
                if p.get('id') and not previous_item:raise PermissionDenied()
                selected = None
                if 'assessment_class_subjects' in p:
                    raw = p.get('assessment_class_subjects')
                    if not isinstance(raw, list) or len(raw) > 100:raise ValidationError('Invalid assessment class list.')
                    selected = set()
                    for value in raw:
                        if not str(value).isdigit() or int(value) <= 0:raise ValidationError('Invalid assessment class subject.')
                        selected.add(int(value))
                    if kind != 'assessment' and selected:raise ValidationError('Multiple classes are only allowed for assessments.')
                elif previous_item:
                    selected = set(previous_item.assessment_class_subjects.values_list('pk', flat=True))
                if selected is not None:
                    if kind != 'assessment' and selected:raise ValidationError('Clear assessment classes before changing report type.')
                    if kind == 'assessment' and cs:selected.add(cs)
                    if not selected.issubset({a[0] for a in allowed}):raise PermissionDenied('One or more classes are not your teaching assignments.')
                # ASYV_ASSESSMENT_VALIDATION_V1
                from .assessment_types import validate_assessment_type
                old_type_item = report.items.filter(pk=integer('id')).first() if p.get('id') else None
                if p.get('id') and old_type_item is None:raise PermissionDenied()
                validate_assessment_type(kind, text('title',250), old_type_item)
                values=dict(kind=kind,description=desc,title=text('title',250),count=integer('count'),class_subject_id=cs,homeroom_class_id=hc,class_sub_subject_id=sub)
                if p.get('id'):
                    item=report.items.filter(pk=integer('id')).first()
                    if not item:raise PermissionDenied()
                    if item.kind=='homeroom' and kind!='homeroom':raise PermissionDenied('Homeroom items cannot be converted to another type.')
                    for k,v in values.items():setattr(item,k,v)
                    item.save()
                else:item=report.items.create(**values)
                if selected is not None:
                    item.assessment_class_subjects.set(sorted(selected))
        elif action=='hod_notes':
            if mode!='hod' or not dep or not leaders.filter(department_id=dep).exists():raise PermissionDenied()
            field=p.get('field')
            if field not in ('collaboration_teamwork','hod_notes_reflections'):raise ValidationError('Invalid field.')
            obj,_=m.WeeklyHoDReport.objects.get_or_create(academic_year=year,department_id=dep,week_start=start,defaults={'week_end':end,'submitted_by':u})
            setattr(obj,field,text('description'));obj.save(update_fields=[field])
        elif action=='project':
            if mode!='teacher':raise PermissionDenied()
            cs=integer('class_subject');sub=integer('class_sub_subject') or None
            if (cs,sub) not in allowed:raise PermissionDenied()
            title=text('title',500)
            if not title:raise ValidationError('Project title required.')
            if not teacher_ok or not term:raise PermissionDenied('A current teacher and valid reporting term are required.')
            try:due=parse_date(text('due_on',10)) if text('due_on',10) else None
            except ValueError:raise ValidationError('Invalid completion date.')
            if not due or not day<=due<=year.end_date:raise ValidationError('Select a completion date within the academic year, on or after assignment.')
            expected=integer('expected_count')
            unit=text('count_unit',10)
            if expected<1 or unit not in ('students','groups'):raise ValidationError('Enter a positive expected count and choose students or groups.')
            m.ProjectList.objects.create(academic_year=year,class_subject_id=cs,class_sub_subject_id=sub,title=title,description=text('description'),term=str(term.number),class_mapping_status='mapped',assigned_on=day,due_on=due,expected_count=expected,count_unit=unit,registered_by=u)
        elif action=='progress':
            if mode!='teacher':raise PermissionDenied()
            obj=projects(allowed).filter(pk=integer('id')).first()
            if not obj:raise PermissionDenied()
            status=text('status',50);desc=text('description')
            if status not in ('assigned','in_progress','completed') or not desc:raise ValidationError('Progress status and details required.')
            if not teacher_ok or not term:raise PermissionDenied('A current teacher and valid reporting term are required.')
            if obj.assigned_on and day<obj.assigned_on:raise ValidationError('Reporting date precedes project assignment.')
            expected=integer('expected_count'); completed=integer('completed_count')
            if expected<1 or completed>expected:raise ValidationError('Completed count must be between zero and expected count.')
            if status=='completed' and completed!=expected:raise ValidationError('Completed projects require full completion.')
            if status=='assigned' and completed:raise ValidationError('Assigned projects cannot have completed students or groups.')
            report,_=m.WeeklyTeacherReport.objects.get_or_create(teacher=u,academic_year=year,week_start=start,defaults={'week_end':end,'week_number':(start-(term.start_date-timedelta(days=term.start_date.weekday()))).days//7+1})
            report=m.WeeklyTeacherReport.objects.select_for_update().get(pk=report.pk)
            if report.status=='submitted':raise ValidationError('This weekly report has already been submitted.')
            obj.reports.update_or_create(weekly_report=report,defaults=dict(status=status,description=desc,expected_count=expected,completed_count=completed,challenges=text('challenges'),next_steps=text('next_steps'),updated_at=timezone.now()))
        else:raise ValidationError('Unknown action.')
        return Response({'saved':True})
    reports=m.WeeklyTeacherReport.objects.filter(teacher_id__in=ids,academic_year=year,week_start=start).prefetch_related('items__assessment_class_subjects__academic_class__level_combination__level','items__assessment_class_subjects__academic_class__level_combination__combination','items__assessment_class_subjects__subject')
    hod=m.WeeklyHoDReport.objects.filter(academic_year=year,department_id=dep,week_start=start).first() if dep and mode=='hod' else None
    report_data=s.TeacherReportSerializer(reports,many=True).data
    for r in report_data:r['reported']=bool(r['items'] or r['other_notes'].strip() or r.get('project_updates'))
    from django.contrib.auth import get_user_model
    people=list(get_user_model().objects.filter(pk__in=ids).values('id','names'))
    result=[]
    for obj in projects(readable).filter(Q(assigned_on__isnull=True)|Q(assigned_on__lte=day)).prefetch_related('reports'):
        from .project_weekly_data import project_update_data
        updates=obj.reports.select_related('weekly_report__teacher').filter(Q(weekly_report__week_start__lte=start)|Q(weekly_report__isnull=True))
        result.append(dict(id=obj.pk,title=obj.title,description=obj.description,class_subject=obj.class_subject_id,class_sub_subject=obj.class_sub_subject_id,assigned_on=obj.assigned_on,due_on=obj.due_on,expected_count=obj.expected_count,count_unit=obj.count_unit,reports=[project_update_data(r) for r in updates],my_update=next((project_update_data(r) for r in updates if r.weekly_report_id and r.weekly_report.teacher_id==u.pk and r.weekly_report.week_start==start),None)))
    loans=m.Issue_Book.objects.filter(borrower=u,actual_return_date__isnull=True).select_related('book') if mode=='teacher' else []
    return Response(dict(homerooms=homeroom_choices,assignments=rows,people=people,reports=report_data,departments=list(m.LFHSSubDepartment.objects.filter(pk__in=dep_ids).values('id','name')),hod_report=s.HoDReportSerializer(hod).data if hod else None,can_write_hod=bool(dep and leaders.filter(department_id=dep).exists()),can_write_teacher=teacher_ok,projects=result,week_start=start,week_end=end,term=term.number if term else None,loans=[dict(id=l.pk,book=l.book.book_name,issued=l.issuedate,due=l.issuedate+timedelta(days=30),overdue=max(0,(today-l.issuedate).days-30)) for l in loans]))
