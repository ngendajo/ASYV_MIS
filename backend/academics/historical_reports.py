from decimal import Decimal, ROUND_HALF_UP
from django.db.models import Q
from django.utils import timezone
from django.shortcuts import get_object_or_404
from django.http import HttpResponse
from django.utils.cache import add_never_cache_headers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied, NotFound
from rest_framework.response import Response
from registry.models import StudentProfile, StaffAssignment, eligible_family_mama
from registry.position_dashboards import canonical, has_program_oversight, active_dashboard_roles
from .models import ClassEnrollment, HistoricalSubjectMark


def authorized(user, student):
    if not user.is_authenticated or not user.is_active or canonical(getattr(user,'life_status','')) == 'died':
        return False
    if user.is_superuser or has_program_oversight(user):
        return True
    if any(r['key']=='school_leadership' for r in active_dashboard_roles(user)):
        return True
    today=timezone.localdate()
    assignments=StaffAssignment.objects.filter(user=user).filter(Q(start_date__isnull=True)|Q(start_date__lte=today)).filter(Q(end_date__isnull=True)|Q(end_date__gte=today)).select_related('position','department')
    if any(canonical(a.position.name) in {'dos','director of studies','dean of studies'} for a in assignments):
        return True
    if user.groups.filter(name__in=['School Administrators','System Administrators','Historical Academic Records']).exists():
        return True
    mama=student.family.mama
    return bool(mama and mama.user_id==user.pk and eligible_family_mama(mama))


def student_for(request, student_id=None, user_id=None):
    lookup={'pk':student_id} if student_id is not None else {'user_id':user_id}
    student=get_object_or_404(StudentProfile.objects.select_related('user','family__grade','family__mama__position','family__mama__department','family__mama__user'),**lookup)
    if not authorized(request.user,student):
        raise PermissionDenied('Academic record access is restricted.')
    return student


def enrollments(student):
    return ClassEnrollment.objects.filter(student=student,pk__in=HistoricalSubjectMark.objects.values('enrollment_id')).select_related('academic_class__academic_year','academic_class__level_combination__level','academic_class__level_combination__combination').order_by('academic_class__academic_year__start_date','enrolled_on','pk')


def rounded(value):
    return value.quantize(Decimal('0.01'),rounding=ROUND_HALF_UP) if value is not None else None


def weighted(rows,key):
    # Incomplete columns are deliberately not represented as complete averages.
    if not rows or any(r[key] is None or r['credits'] is None for r in rows):
        return None
    total=sum((r['credits'] for r in rows),Decimal(0))
    return rounded(sum((r[key]*r['credits'] for r in rows),Decimal(0))/total) if total else None


def _report_before_imbuto(enrollment):
    ac=enrollment.academic_class
    marks=HistoricalSubjectMark.objects.filter(enrollment=enrollment).select_related('class_subject__subject','class_sub_subject__sub_subject').order_by('class_subject__subject__name','class_sub_subject__sub_subject__name','pk')
    rows=[]; dates=set(); parents=set(); leaves=set()
    for m in marks:
        cs=m.class_subject; css=m.class_sub_subject
        if cs.academic_class_id!=ac.pk or (css and css.class_subject_id!=cs.pk):
            raise PermissionDenied('Inconsistent historical academic record; contact administration.')
        if css: leaves.add(cs.pk)
        else: parents.add(cs.pk)
        terms=[m.term1,m.term2,m.term3]
        rows.append({'subject':cs.subject.name,'subsubject':css.sub_subject.name if css else '', 'credits':css.credits if css else cs.credits,'term1':m.term1,'term2':m.term2,'term3':m.term3,'final':sum(terms,Decimal(0))/3 if all(x is not None for x in terms) else None,'teacher':m.teacher,'comment':m.comment})
        if m.release_date: dates.add(m.release_date.isoformat())
    if parents & leaves: raise PermissionDenied('Duplicate parent/component results; contact administration.')
    total=sum((r['credits'] for r in rows),Decimal(0)) if all(r['credits'] is not None for r in rows) else None
    averages={k:weighted(rows,k) for k in ('term1','term2','term3','final')}
    for r in rows: r['final']=rounded(r['final'])
    return {'id':enrollment.pk,'year':ac.academic_year.name,'level':ac.level_combination.level.name,'class_name':ac.name,'release_dates':sorted(dates),'rows':rows,'credits':total,'averages':averages,'incomplete':any(v is None for v in averages.values())}


def profile(student):
    return {'name':str(student.user.names),'registration':str(student.user.reg_number or ''),'cohort':student.family.grade.name}


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def academic_records(request,student_id=None,user_id=None):
    student=student_for(request,student_id,user_id)
    response=Response({'student_id':student.pk,'student':profile(student),'national_exams':national_exams(student),'reports':[{'id':e.pk,'year':e.academic_class.academic_year.name,'class_name':e.academic_class.name} for e in report_enrollments(student)]})
    add_never_cache_headers(response)
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def academic_pdf(request,student_id,enrollment_id=None):
    student=student_for(request,student_id)
    reports=selected_reports(student, enrollment_id)
    if not reports: raise NotFound('No historical report cards available.')
    from .historical_pdf import make_pdf
    content=make_pdf(profile(student),reports,transcript=enrollment_id is None)
    name=f'academic-{student.pk}-'+('transcript' if enrollment_id is None else str(enrollment_id))+'.pdf'
    response=HttpResponse(content,content_type='application/pdf')
    response['Content-Disposition']=f'inline; filename="{name}"'
    response['X-Content-Type-Options']='nosniff'
    add_never_cache_headers(response)
    return response

# ASYV_PHASE8_NATIONAL_EXAMS_V1
def national_exams(student):
    from .models import NationalExamResult
    qs=NationalExamResult.objects.filter(enrollment__student=student).select_related('enrollment__academic_class__level_combination__combination').prefetch_related('subject_results__subject').order_by('exam_year','pk')
    return [{'id':e.pk,'year':e.exam_year,'combination':str(e.enrollment.academic_class.level_combination.combination or ''),'candidate_number':e.candidate_number,'weighted_aggregate':str(e.weighted_aggregate) if e.weighted_aggregate is not None else None,'result':e.result,'release_date':e.release_date,'subjects':[{'subject':g.subject.name,'grade':g.grade} for g in e.subject_results.all().order_by('pk')]} for e in qs]

# ASYV_IMBUTO_PRINTED_RESULTS_V1
from .imbuto_printed_results import apply_printed

def _report_before_indatwa(enrollment):
    return apply_printed(enrollment, _report_before_imbuto(enrollment))

# ASYV_INDATWA_PRINTED_RESULTS_V1
from .indatwa_printed_results import apply_printed as apply_indatwa_printed

def report(enrollment):
    return apply_indatwa_printed(enrollment, _report_before_indatwa(enrollment))

# ASYV_MISSING_MARKS_POLICY_V1
from .historical_missing_marks_policy import apply_policy

def report(enrollment):
    return apply_policy(enrollment, _report_before_imbuto(enrollment))

# ASYV_PROGRESSIVE_V1
from .progressive_historical_data import enrich as _enrich_progressive
_report_before_progressive = report
def report(enrollment):
    return _enrich_progressive(enrollment, _report_before_progressive(enrollment))

from .historical_report_display import calculate, combine_ey

def is_ingabo_ey(e):
    ac = e.academic_class
    return ac.grade_id == 50 and ac.academic_year_id == 17 and ac.level_combination.level.name.strip().upper() == 'EY'

def report_enrollments(student):
    es = list(enrollments(student))
    ey = [e for e in es if is_ingabo_ey(e)]
    return [e for e in es if not is_ingabo_ey(e) or e.pk == ey[-1].pk]

def selected_reports(student, enrollment_id=None):
    es = list(enrollments(student))
    ey = [e for e in es if is_ingabo_ey(e)]
    selected = [e for e in es if enrollment_id is None or str(e.pk)==str(enrollment_id)]
    results = []
    for e in selected:
        if is_ingabo_ey(e):
            if enrollment_id is None and e.pk != ey[-1].pk: continue
            results.append(combine_ey([report(x) for x in ey]))
        else:
            results.append(calculate(report(e)))
    return results
