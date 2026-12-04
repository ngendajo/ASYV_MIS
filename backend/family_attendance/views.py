"""Family-vs-class daily attendance with separate permissions and aggregate program oversight."""
from datetime import date
from django.db import transaction
from django.db.models import Count, Q
from django.utils.dateparse import parse_date
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from registry.models import AcademicYear, Family, StudentProfile
from academics.models import AcademicClass, ClassEnrollment
from registry.position_dashboards import has_dashboard_role, active_dashboard_roles
from .models import AttendanceEntry


def access(user, mode):
    if mode == 'family':
        return has_dashboard_role(user, 'student_support', 'student_life_director')
    if mode == 'class':
        return has_dashboard_role(user, 'school_leadership')
    return False


def day_or_error(raw):
    value = parse_date(str(raw or ''))
    return value if value and value <= date.today() else None


def academic_year_from_request(request):
    """Do not silently mix students from different academic years."""
    raw = request.query_params.get('academic_year') if request.method == 'GET' else request.data.get('academic_year')
    if not raw or not str(raw).isdigit():
        return None
    return AcademicYear.objects.filter(pk=int(raw)).first()


def current_enrollments(year, day):
    """Only current students in active classes and active placements for the selected year."""
    return ClassEnrollment.objects.filter(
        academic_class__academic_year=year,
        academic_class__is_active=True,
        status=ClassEnrollment.Status.ACTIVE,
        exited_on__isnull=True,
        enrolled_on__lte=day,
        student__status=StudentProfile.Status.ONGOING,
        student__family__is_active=True,
    ).exclude(student__user__life_status__iexact='died')


def roster(mode, obj, day, year):
    placements = current_enrollments(year, day)
    if mode == 'class':
        placements = placements.filter(academic_class=obj)
    else:
        placements = placements.filter(student__family=obj)
    return list(StudentProfile.objects.filter(
        pk__in=placements.values('student_id')
    ).select_related('user').order_by('user__names', 'pk'))


def year_day_is_valid(year, day):
    return year and year.start_date <= day <= year.end_date


def scope_queryset(mode, day):
    if mode == 'family':
        return AttendanceEntry.objects.filter(mode='family', attendance_date=day)
    return AttendanceEntry.objects.filter(mode='class', attendance_date=day)


def stats(entries):
    counts = {x['status']: x['total'] for x in entries.values('status').annotate(total=Count('pk'))}
    return {'present': counts.get('present', 0), 'absent': counts.get('absent', 0),
            'excused': counts.get('excused', 0), 'recorded': sum(counts.values())}


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def scopes(request):
    mode = request.query_params.get('mode')
    if not access(request.user, mode):
        return Response({'detail': 'Not authorized to record attendance in this context.'}, status=403)
    year = academic_year_from_request(request)
    if year is None:
        return Response({'detail': 'Select an academic year before loading current families or classes.'}, status=400)
    # Use the current roster as of today for the scope selector. Past attendance dates are
    # checked independently by the roster and save endpoints.
    check_day = min(date.today(), year.end_date)
    if check_day < year.start_date:
        return Response({'results': [], 'academic_year': year.name})
    active = current_enrollments(year, check_day)
    if mode == 'family':
        ids = active.values('student__family_id')
        families = Family.objects.filter(is_active=True, pk__in=ids).select_related('grade').order_by('grade__name', 'name')
        data = [{'id': x.id, 'name': x.name, 'grade': x.grade.name} for x in families]
    else:
        classes = AcademicClass.objects.filter(
            is_active=True, academic_year=year
        ).select_related('academic_year', 'level_combination__level', 'level_combination__combination', 'grade')
        # Show active classes for the selected year, even before students have been placed.
        data = [{'id': x.id, 'name': x.name, 'academic_year': x.academic_year.name,
                 'grade': x.grade.name if x.grade_id else ''}
                for x in classes.order_by('level_combination__level__name',
                                          'level_combination__combination__name', 'section')]
    return Response({'results': data, 'academic_year': year.name})


def _asyv_normalize_roster_periods(values):
    """Convert stored [3], ['3'], or ['P3'] into the UI format ['P3']."""
    if not isinstance(values, (list, tuple)):
        return []
    result = []
    for value in values:
        token = str(value).strip().upper()
        if token.startswith('P'):
            token = token[1:]
        if token in ('1', '2', '3', '4', '5', '6'):
            normalized = 'P' + token
            if normalized not in result:
                result.append(normalized)
    return sorted(result, key=lambda p: int(p[1:]))

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def daily_roster(request):
    mode = request.query_params.get('mode')
    if not access(request.user, mode):
        return Response({'detail': 'Not authorized for this attendance context.'}, status=403)
    day = day_or_error(request.query_params.get('date'))
    year = academic_year_from_request(request)
    scope_id = request.query_params.get('scope')
    if not year_day_is_valid(year, day) or not str(scope_id or '').isdigit():
        return Response({'detail': 'Select a valid academic year, date within that year, and family/class.'}, status=400)
    if mode == 'family':
        obj = Family.objects.filter(pk=scope_id, is_active=True).first()
    else:
        obj = AcademicClass.objects.filter(pk=scope_id, is_active=True, academic_year=year).first()
    if not obj:
        return Response({'detail': 'Selected family or current class not found.'}, status=404)
    students = roster(mode, obj, day, year)
    recorded = {entry.student_id: entry for entry in scope_queryset(mode, day).filter(
        **{'family' if mode == 'family' else 'academic_class': obj}
    )}
    output = []
    for student in students:
        item = recorded.get(student.pk)
        if mode == 'family':
            # Only a previously reported absence should be ticked.
            absence = item if item and item.status == 'absent' else None
            status_value = 'absent' if absence else ''
            reason = (getattr(absence, 'reason', '') or '') if absence else ''
        else:
            status_value = item.status if item else ''
            reason = ''
        output.append({'id': student.pk, 'name': student.user.names,
                       'reg_number': student.user.reg_number or '',
                       'status': status_value, 'reason': reason, 'periods': _asyv_normalize_roster_periods(item.absent_periods) if item and mode=='class' else []})
    return Response({'mode': mode, 'date': day.isoformat(), 'academic_year': year.name,
                     'scope': obj.pk, 'scope_name': str(obj), 'total_students': len(students),
                     'students': output})



@api_view(['POST'])
@permission_classes([IsAuthenticated])
def save_attendance(request):
    mode = request.data.get('mode')
    if not access(request.user, mode):
        return Response({'detail': 'Not authorized to record this attendance.'}, status=403)
    day = day_or_error(request.data.get('date'))
    year = academic_year_from_request(request)
    scope_id = request.data.get('scope')
    submitted = request.data.get('entries')
    if not year_day_is_valid(year, day) or not str(scope_id or '').isdigit() or not isinstance(submitted, list):
        return Response({'detail': 'A valid year, date within that year, family/class and attendance entries are required.'}, status=400)
    if not submitted:
        return Response({'detail': 'Select at least one student to save or clear.'}, status=400)
    if len(submitted) > 500:
        return Response({'detail': 'Batch too large.'}, status=400)
    if mode == 'family':
        obj = Family.objects.filter(pk=scope_id, is_active=True).first()
    else:
        obj = AcademicClass.objects.filter(pk=scope_id, is_active=True, academic_year=year).first()
    if not obj:
        return Response({'detail': 'Selected family or current class not found.'}, status=404)
    clean = {}
    for item in submitted:
        try:
            sid = int(item['student'])
            status_value = str(item['status'])
            reason = str(item.get('reason') or '').strip()
        except (TypeError, ValueError, KeyError, AttributeError):
            return Response({'detail': 'Invalid student or status.'}, status=400)
        if sid in clean or len(reason) > 2000:
            return Response({'detail': 'Duplicate student or reason too long.'}, status=400)
        if mode == 'family':
            if status_value not in ('absent', 'clear'):
                return Response({'detail': 'Student Life records only absent students.'}, status=400)
            if status_value == 'absent' and not reason:
                return Response({'detail': 'An absence reason is required.'}, status=400)
        elif status_value not in (*AttendanceEntry.Status.values, 'clear'):
            return Response({'detail': 'Invalid attendance status.'}, status=400)
        periods = item.get('periods', []) if mode == 'class' else []
        if not isinstance(periods, list) or any(p not in ('P1','P2','P3','P4','P5','P6') for p in periods):
            return Response({'detail': 'Academic periods must be P1 to P6.'}, status=400)
        periods = sorted(set(periods), key=lambda p: int(p[1:]))
        if mode == 'class' and status_value not in ('absent', 'clear', 'present', 'excused'):
            return Response({'detail': 'Invalid academic attendance status.'}, status=400)
        clean[sid] = (status_value, reason, periods)
    scope_fields = {'family': obj, 'academic_class': None} if mode == 'family' else {'academic_class': obj, 'family': None}
    saved, cleared = 0, 0
    with transaction.atomic():
        (Family if mode == 'family' else AcademicClass).objects.select_for_update().get(pk=obj.pk)
        allowed_ids = {student.pk for student in roster(mode, obj, day, year)}
        if any(sid not in allowed_ids for sid in clean):
            return Response({'detail': 'A selected student is not currently enrolled in this family/class.'}, status=400)
        for sid, (status_value, reason, periods) in clean.items():
            if status_value == 'clear':
                # Clear only family absence entries, leaving school records untouched.
                previous = AttendanceEntry.objects.select_for_update().filter(
                    mode=mode, attendance_date=day, student_id=sid,
                    **({'family':obj} if mode=='family' else {'academic_class':obj})
                ).first()
                if previous:
                    previous.delete()
                    cleared += 1
                continue
            entry, created = AttendanceEntry.objects.select_for_update().get_or_create(
                mode=mode, attendance_date=day, student_id=sid,
                defaults={'status': status_value,
                          'reason': reason if mode == 'family' else '',
                          'absent_periods': periods if mode == 'class' and status_value == 'absent' else [],
                          'recorded_by': request.user, **scope_fields},
            )
            if not created:
                entry.status = status_value
                if mode == 'family':
                    entry.reason = reason
                entry.absent_periods = periods if mode == 'class' and status_value == 'absent' else []
                entry.updated_by = request.user
                for field, value in scope_fields.items():
                    setattr(entry, field, value)
                update_fields = ['status', 'updated_by', 'family', 'academic_class', 'absent_periods', 'updated_at']
                if mode == 'family':
                    update_fields.append('reason')
                entry.save(update_fields=update_fields)
            saved += 1
    return Response({'saved': saved, 'cleared': cleared,
                     'date': day.isoformat(), 'mode': mode})



@api_view(['GET'])
@permission_classes([IsAuthenticated])
def daily_summary(request):
    if not (
        request.user.is_superuser
        or has_dashboard_role(
            request.user,
            'student_support',
            'school_leadership',
            'program_director',
            'ceo'
        )
    ):
        return Response(
            {'detail': 'Not authorized to view aggregate attendance.'},
            status=403
        )
    day = day_or_error(request.query_params.get('date'))
    if not day:
        return Response({'detail':'Valid date (today or earlier) required.'},status=400)
    roles = {r['key'] for r in active_dashboard_roles(request.user)}
    both = 'program_director' in roles or request.user.is_superuser
    modes = ['family','class'] if both or {'student_support','school_leadership'}.issubset(roles) else (['family'] if 'student_support' in roles else ['class'])
    output = {}
    for mode in modes:
        q = scope_queryset(mode,day)
        grouped = q.values('family_id','academic_class_id').annotate(
            present=Count('pk',filter=Q(status='present')),
            absent=Count('pk',filter=Q(status='absent')),
            excused=Count('pk',filter=Q(status='excused')),
        ).order_by('family_id','academic_class_id')
        groups=[]
        family_names={f.id: f'{f.name} ({f.grade.name})' for f in Family.objects.select_related('grade')} if mode=='family' else {}
        class_names={c.id: c.name for c in AcademicClass.objects.select_related('level_combination__level','level_combination__combination')} if mode=='class' else {}
        for item in grouped:
            scope_id=item['family_id'] if mode=='family' else item['academic_class_id']
            groups.append({'scope':scope_id,'name':(family_names if mode=='family' else class_names).get(scope_id,'Unknown'),
                           'present':item['present'],'absent':item['absent'],'excused':item['excused'],
                           'recorded':item['present']+item['absent']+item['excused']})
        output[mode]={'totals':stats(q),'groups':groups}
    return Response({'date':day.isoformat(),'contexts':output})
