"""Unified residential reporting; attendance stays in family_attendance.AttendanceEntry."""
from datetime import date
from django.db import transaction
from django.db.models import Count, Q
from django.utils.dateparse import parse_date
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from registry.models import Family, StudentProfile
from registry.position_dashboards import has_dashboard_role, has_program_oversight
from family_attendance.models import AttendanceEntry
from .models import ResidentialActivity, ResidentialAreaTarget

AREAS = dict(ResidentialActivity.Area.choices)
ACTIVITY_TYPES = {
    'wellbeing': ('Wellbeing check-in', 'Individual support', 'Psychosocial referral', 'Prolonged absence follow-up', 'Additional support'),
    'engagement': ('Quality Time Dialogue', 'Family Mother meeting', 'Guardian contact', 'Family follow-up'),
    'dna': ('Behavioural intervention', 'DNA meeting', 'Agreement review', 'Agreement follow-up'),
    'home': ('Home routine inspection', 'Hygiene inspection', 'Student care review', 'Corrective action follow-up'),
    'tbri': ('TBRI coaching', 'TBRI training', 'Practice observation', 'Implementation review'),
}


def can_read(user):
    return has_program_oversight(user) or has_dashboard_role(user, 'student_support', 'student_life_director')


def can_write(user):
    # Authorized Student Life staff record activities; executives receive aggregate reporting.
    return has_dashboard_role(user, 'student_support', 'student_life_director')


def period(request):
    start = parse_date(str(request.query_params.get('start', '')))
    end = parse_date(str(request.query_params.get('end', '')))
    if not start or not end or start > end or (end - start).days > 366:
        return None
    return start, end


def serialize(item):
    return {
        'id': item.pk, 'date': item.activity_date.isoformat(), 'area': item.area,
        'activity_type': item.activity_type,
        'family': item.family.name if item.family_id else '',
        'student': item.student.user.names if item.student_id else '',
        'students': [{'value': s.pk, 'label': s.user.names} for s in item.students.all()],
        'identified_students_count': len(item.students.all()) or (1 if item.student_id else 0),
        # ASYV_RC_MULTI_PARTICIPANTS_V2
        'description': item.description, 'participants': item.participants,
        'status': item.status, 'follow_up_date': item.follow_up_date.isoformat() if item.follow_up_date else None,
        'recorded_by': item.recorded_by.names,
    }


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def options(request):
    if not can_read(request.user):
        return Response({'detail': 'Residential reporting access denied.'}, status=403)
    # Dropdown labels are people/family names; internal IDs are never printed in the form.
    families = (Family.objects.filter(is_active=True).annotate(eligible_students=Count('students', filter=Q(students__status='ongoing') & ~Q(students__user__life_status__iexact='died'))).order_by('name') if can_write(request.user) else Family.objects.none())
    family_id = request.query_params.get('family')
    students = StudentProfile.objects.none()
    if family_id and str(family_id).isdigit() and families.filter(pk=int(family_id)).exists():
        students = StudentProfile.objects.filter(family_id=int(family_id), status='ongoing').exclude(
            user__life_status__iexact='died').select_related('user').order_by('user__names')
    return Response({
        'can_record': can_write(request.user),
        'families': [{'value': f.pk, 'label': f.name, 'student_count': f.eligible_students} for f in families],
        'students': [{'value': s.pk, 'label': s.user.names} for s in students],
        'all_students': ([{'value': s.pk, 'label': s.user.names, 'family': s.family_id, 'family_label': s.family.name} for s in StudentProfile.objects.filter(status='ongoing', family__is_active=True).exclude(user__life_status__iexact='died').select_related('user', 'family').order_by('user__names')] if can_write(request.user) else []),
        'types': ACTIVITY_TYPES,
    })


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def activities(request):
    if request.method == 'GET':
        if not can_read(request.user):
            return Response({'detail': 'Residential reporting access denied.'}, status=403)
        if not can_write(request.user):
            return Response({'detail': 'Detailed records are restricted; use the aggregate summary.'}, status=403)
        dates = period(request)
        if not dates:
            return Response({'detail': 'Valid start and end dates are required.'}, status=400)
        records = ResidentialActivity.objects.filter(activity_date__range=dates).select_related(
            'family', 'student__user', 'recorded_by').prefetch_related('students__user').order_by('-activity_date', '-pk')[:300]
        return Response({'results': [serialize(r) for r in records]})

    if not can_write(request.user):
        return Response({'detail': 'Not authorized to record residential activities.'}, status=403)
    data = request.data
    day = parse_date(str(data.get('date', '')))
    area = str(data.get('area', ''))
    activity_type = str(data.get('activity_type', '')).strip()
    description = str(data.get('description', '')).strip()
    status_value = str(data.get('status', 'completed'))
    due = parse_date(str(data.get('follow_up_date'))) if data.get('follow_up_date') else None
    if (not day or day > date.today() or area not in AREAS or activity_type not in ACTIVITY_TYPES[area]
            or not description or len(description) > 2000 or status_value not in ResidentialActivity.Status.values):
        return Response({'detail': 'Check the date, area, activity type, outcome, and status.'}, status=400)
    if data.get('follow_up_date') and not due:
        return Response({'detail': 'Invalid follow-up date.'}, status=400)
    try:
        participants = int(data.get('participants', 1))
    except (TypeError, ValueError):
        return Response({'detail': 'Enter a valid participant count.'}, status=400)
    if not 1 <= participants <= 5000:
        return Response({'detail': 'Participants must be between 1 and 5000.'}, status=400)
    family_id = data.get('family')
    family = Family.objects.filter(pk=family_id, is_active=True).first() if str(family_id or '').isdigit() else None
    # Zero, one or multiple named students are OPTIONAL; total includes staff/guardians.
    raw = data.get('students', [])
    if raw is None: raw = []
    if not isinstance(raw, list) or len(raw) > 500:
        return Response({'detail': 'Select at most 500 students.'}, status=400)
    if any(not str(value).isdigit() for value in raw):
        return Response({'detail': 'Select registered students by name.'}, status=400)
    ids = [int(value) for value in raw]
    if len(set(ids)) != len(ids):
        return Response({'detail': 'A student was selected more than once.'}, status=400)
    legacy = data.get('student')
    if legacy and not ids:  # Support old forms during rollout.
        if not str(legacy).isdigit():
            return Response({'detail': 'Invalid student selection.'}, status=400)
        ids = [int(legacy)]
    chosen = list(StudentProfile.objects.filter(pk__in=ids, status='ongoing', family__is_active=True)
                  .exclude(user__life_status__iexact='died')) if ids else []
    if len(chosen) != len(ids):
        return Response({'detail': 'One or more students are not current students.'}, status=400)
    if family and any(student.family_id != family.pk for student in chosen):
        return Response({'detail': 'Selected students must belong to the chosen family; clear Family to select students across families.'}, status=400)
    if participants < len(ids):
        return Response({'detail': 'Total participants (including staff) cannot be smaller than selected students.'}, status=400)
    student = chosen[0] if len(chosen) == 1 else None
    # Never store detailed clinical/trauma/safeguarding case notes in this general activity register.
    with transaction.atomic():
        item = ResidentialActivity.objects.create(
            activity_date=day, area=area, activity_type=activity_type, family=family, student=student,
            description=description, participants=participants, status=status_value,
            follow_up_date=due, recorded_by=request.user)
        item.students.set(chosen)
    return Response(serialize(item), status=201)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def summary(request):
    if not can_read(request.user):
        return Response({'detail': 'Residential summary access denied.'}, status=403)
    dates = period(request)
    if not dates:
        return Response({'detail': 'Valid start and end dates are required.'}, status=400)
    qs = ResidentialActivity.objects.filter(activity_date__range=dates)
    grouped = {r['area']: r['total'] for r in qs.values('area').annotate(total=Count('id'))}
    completed = qs.filter(status='completed').count()
    due = qs.filter(follow_up_date__isnull=False, follow_up_date__lte=dates[1])
    # Without a dedicated completion timestamp we must not claim on-time closure.
    completed_due = due.filter(status='completed').count()
    # Attendance source of truth: existing family entries only. Absence-only semantics
    # mean records are absences, not a denominator for an attendance percentage.
    attendance = AttendanceEntry.objects.filter(mode='family', attendance_date__range=dates)
    # Aggregate target progress; no private student narratives in the shared API.
    # Completion status is not the same as proof that an action was closed on time.
    from math import ceil
    days = (dates[1] - dates[0]).days + 1
    weeks = max(1, ceil(days / 7))
    active_families = Family.objects.filter(is_active=True).count()
    # ASYV_RESIDENTIAL_EDITABLE_TARGETS_V1
    configured_targets = {r.area: float(r.target) for r in ResidentialAreaTarget.objects.all()}
    area_details = []
    for key, label in AREAS.items():
        aq = qs.filter(area=key)
        count = aq.count()
        due_q = aq.filter(follow_up_date__range=dates)
        due_count = due_q.count()
        due_done = due_q.filter(status='completed').count()
        types = list(aq.values('activity_type').annotate(n=Count('pk')).order_by('activity_type'))
        target = None
        unit = ''
        progress = None
        metric = 'Activities recorded'
        note = 'Monitoring count only; no volume target for sensitive cases.'
        if key in ('wellbeing', 'dna'):
            metric = 'Follow-ups completed (due in period)'
            if due_count:
                target = configured_targets.get(key, 90)
                unit = '%'
                progress = round(100 * (100 * due_done / due_count) / target, 1)
                note = f'{due_done} of {due_count} due follow-ups completed. Completion timestamp is not stored, so on-time completion is not claimed.'
            else:
                note = 'No follow-ups due within the period; completion-rate target is not measurable.'
        elif key == 'engagement':
            # Weekly family coverage: a family counts once for each reporting week.
            seen = {(i.family_id, (i.activity_date - dates[0]).days // 7)
                    for i in aq.filter(family__isnull=False).only('family_id', 'activity_date')}
            target = active_families * weeks * configured_targets.get(key, 1) if active_families else None
            metric = 'Family-week engagements'
            progress = round(100 * len(seen) / target, 1) if target else None
            note = f'{len(seen)} family-week engagements toward one per active family each reporting week.'
        elif key == 'home':
            # Coverage measures unique family homes inspected per reporting week.
            inspections = aq.filter(activity_type__in=['Home routine inspection', 'Hygiene inspection'], family__isnull=False)
            seen = {(i.family_id, (i.activity_date - dates[0]).days // 7)
                    for i in inspections.only('family_id', 'activity_date')}
            target = active_families * weeks * configured_targets.get(key, 1) if active_families else None
            metric = 'Family-week home inspections'
            progress = round(100 * len(seen) / target, 1) if target else None
            note = f'{len(seen)} unique family-week inspections toward one per active family each reporting week.'
        elif key == 'tbri':
            # Proposed target: two activities per ~30 days; prorated for shorter reporting periods.
            target = max(1, ceil(configured_targets.get(key, 2) * days / 30))
            metric = 'TBRI learning activities'
            progress = round(100 * count / target, 1)
            note = 'Suggested two learning activities per month, prorated to this period.'
        area_details.append({
            'key': key, 'label': label, 'count': count,
            'completed': aq.filter(status='completed').count(),
            'pending': aq.exclude(status='completed').count(),
            'follow_ups_due': due_count, 'follow_ups_completed': due_done,
            'by_type': [{'type': r['activity_type'], 'count': r['n']} for r in types],
            'target': target, 'target_unit': unit, 'progress': min(100, progress) if progress is not None else None,
            'metric': metric, 'target_note': note,
        })
    return Response({
        'start': dates[0].isoformat(), 'end': dates[1].isoformat(),
        'area_details': area_details,
        'activities': qs.count(), 'completed': completed,
        'pending': qs.exclude(status='completed').count(),
        'by_area': [{'key': key, 'label': name, 'count': grouped.get(key, 0)} for key, name in AREAS.items()],
        'families_engaged': qs.filter(area='engagement', family__isnull=False).values('family_id').distinct().count(),
        'students_supported': len(set(qs.filter(area='wellbeing',students__isnull=False).values_list('students__id',flat=True)) | set(qs.filter(area='wellbeing',student__isnull=False).values_list('student_id',flat=True))),
        'participation_instances': sum(qs.values_list('participants', flat=True)),
        'students_supported_note': 'Unique named students only; unnamed attendees and staff are included in total participation.',
        'follow_ups_due': due.count(), 'follow_ups_completed': completed_due,
        'family_absences': attendance.filter(status='absent').count(),
        'students_absent': attendance.filter(status='absent').values('student_id').distinct().count(),
        'families_with_absences': attendance.filter(status='absent').values('family_id').distinct().count(),
        'family_attendance_note': 'Attendance registration and percentage use the existing Family Attendance module; these are recorded absence counts.',
    })


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def residential_targets(request):
    """Editable goals, but no access to confidential individual activity records."""
    if not can_read(request.user):
        return Response({'detail': 'Residential targets access denied.'}, status=403)
    can_edit = (has_program_oversight(request.user) or
                has_dashboard_role(request.user, 'student_life_director'))
    definitions = {
        'wellbeing': ('Due follow-up completion', '%', 90, 100),
        'engagement': ('Engagements per active family per week', 'per family/week', 1, 20),
        'dna': ('Due DNA follow-up completion', '%', 90, 100),
        'home': ('Home inspections per active family per week', 'per family/week', 1, 20),
        'tbri': ('TBRI learning activities per month', 'per month', 2, 100),
    }
    if request.method == 'POST':
        if not can_edit:
            return Response({'detail': 'Only authorized directors and executives can edit residential targets.'}, status=403)
        from decimal import Decimal, InvalidOperation
        area = str(request.data.get('area', '')).strip()
        if area not in definitions:
            return Response({'detail': 'Unknown residential reporting area.'}, status=400)
        try:
            target = Decimal(str(request.data.get('target', '')))
        except (ValueError, TypeError, InvalidOperation):
            return Response({'detail': 'Enter a valid numeric target.'}, status=400)
        maximum = definitions[area][3]
        if not target.is_finite() or target <= 0 or target > maximum or target.as_tuple().exponent < -2:
            return Response({'detail': f'Target must be greater than 0 and at most {maximum}, with up to two decimal places.'}, status=400)
        ResidentialAreaTarget.objects.update_or_create(
            area=area, defaults={'target': target, 'updated_by': request.user})
    current = {row.area: float(row.target) for row in ResidentialAreaTarget.objects.all()}
    return Response({
        'can_edit': can_edit,
        'results': [
            {'area': key, 'label': AREAS[key], 'metric': metric, 'unit': unit,
             'target': current.get(key, default), 'default': default, 'maximum': maximum}
            for key, (metric, unit, default, maximum) in definitions.items()
        ],
    })
