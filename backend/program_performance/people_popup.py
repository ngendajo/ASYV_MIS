"""Read-only, permission-checked student/alumni and LEAP attendance popup API.
Returns 30 records per page; name search works with words in any order.
"""
from datetime import timedelta
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from academics.models import ClassEnrollment
from registry.models import StudentProfile, StudentEPEnrollment, Term
from .models import LEAPAttendance
from .views import roles
from registry.position_dashboards import has_program_oversight, active_dashboard_roles


def _authorized(user, scope):
    if not user.is_authenticated or not user.is_active or getattr(user, 'life_status', '') == 'died':
        return False
    if user.is_superuser:
        return True
    if scope in ('alumni', 'dropped', 'deceased', 'admitted'):
        # ASYV_DIRECTOR_POPULATION_CARDS_V2: read-only access for approved directors with active assignments.
        director_roles = {'school_leadership', 'student_life_director', 'health_living_director', 'crc_lead'}
        active_keys = {r['key'] for r in active_dashboard_roles(user)}
        return bool(has_program_oversight(user) or 'program_director' in roles(user) or (active_keys & director_roles))
    return bool(roles(user) or has_program_oversight(user))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def people_popup(request):
    scope = request.query_params.get('scope', 'students')
    allowed = ('students', 'alumni', 'leap_registered', 'leap_attending', 'leap_absent', 'leap_attendance', 'dropped', 'deceased', 'admitted')
    if scope not in allowed:
        return Response({'detail': 'Unknown roster scope.'}, status=400)
    if not _authorized(request.user, scope):
        return Response({'detail': 'Access denied.'}, status=403)
    raw_start = request.query_params.get('start', '')
    raw_end = request.query_params.get('end', '')
    start, end = parse_date(raw_start), parse_date(raw_end)
    if scope.startswith('leap_') and (not start or not end or start > end or (end-start).days > 370):
        return Response({'detail': 'Select a valid LEAP reporting period.'}, status=400)
    if end:
        end = min(end, timezone.localdate())
    term_raw = request.query_params.get('term', '')
    term = Term.objects.select_related('academic_year').filter(pk=int(term_raw)).first() if term_raw.isdigit() else None
    search = (request.query_params.get('q', '') or '').strip()[:160]
    try:
        offset = max(0, min(int(request.query_params.get('offset', 0)), 100000))
    except (ValueError, TypeError):
        offset = 0
    LIMIT = 30

    # ASYV_EXEC_DROPPED_DECEASED_V1: preserve graduates who later died in both alumni and deceased views.
    # ASYV_ADMISSIONS_AND_PHOTOS_V1: disjoint population buckets.
    # Deceased alumni appear under Deceased, not also under Alumni.
    dead = Q(user__life_status__iexact='died') | Q(status='died')
    active_statuses = ('ongoing', 'graduated', 'dropped')
    if scope == 'deceased':
        base = StudentProfile.objects.filter(dead)
    elif scope == 'admitted':
        base = StudentProfile.objects.filter(dead | Q(status__in=active_statuses))
    elif scope == 'alumni':
        base = StudentProfile.objects.filter(status='graduated').exclude(dead)
    elif scope == 'dropped':
        base = StudentProfile.objects.filter(status='dropped').exclude(dead)
    else:
        base = StudentProfile.objects.filter(status='ongoing').exclude(dead)
    enrolled_ids = set()
    absent_ids = set()
    programs_by_student = {}
    absent_by_student = {}
    if scope.startswith('leap_'):
        enrollment_qs = StudentEPEnrollment.objects.filter(student__status='ongoing').exclude(
            student__user__life_status__iexact='died').select_related('program')
        valid_pairs = set()
        for ep in enrollment_qs.iterator():
            enrolled_ids.add(ep.student_id)
            valid_pairs.add((ep.student_id, ep.program_id))
            programs_by_student.setdefault(ep.student_id, set()).add(ep.program.name)
        base = base.filter(id__in=enrolled_ids)
        if start and end and end >= start:
            weekdays = [start+timedelta(days=i) for i in range((end-start).days+1)
                        if (start+timedelta(days=i)).weekday()<5]
            abs_qs = LEAPAttendance.objects.filter(day__in=weekdays, status='absent',
                                                   student_id__in=enrolled_ids).select_related('program')
            for entry in abs_qs.iterator():
                if (entry.student_id, entry.program_id) in valid_pairs:
                    absent_ids.add(entry.student_id)
                    absent_by_student.setdefault(entry.student_id, []).append({
                        'day': entry.day.isoformat(), 'program': entry.program.name,
                        'reason': getattr(entry, 'reason', '') or ''})
        if scope == 'leap_absent':
            base = base.filter(id__in=absent_ids)
        elif scope == 'leap_attending':
            base = base.exclude(id__in=absent_ids)

    people = list(base.select_related('user', 'family__grade').order_by('user__names', 'id'))
    person_ids = [p.pk for p in people]
    placements = ClassEnrollment.objects.filter(student_id__in=person_ids)
    if term:
        placements = placements.filter(academic_class__academic_year_id=term.academic_year_id)
    placements = placements.select_related('academic_class__level_combination__level',
        'academic_class__level_combination__combination').order_by('-enrolled_on', '-id')
    class_map = {}
    today = timezone.localdate()
    for row in placements.iterator():
        if scope not in ('alumni', 'dropped', 'deceased', 'admitted') and (row.enrolled_on > today or (row.exited_on and row.exited_on < today)):
            continue
        class_map.setdefault(row.student_id, row.academic_class.name)

    rows = []
    tokens = search.casefold().split()
    for student in people:
        family = student.family.name if student.family_id else '—'
        grade = student.family.grade.name if student.family_id and student.family.grade_id else '—'
        class_name = class_map.get(student.pk, '—')
        gender_raw = (student.user.gender or '').lower()
        gender = 'Female' if gender_raw in ('female', 'f') else 'Male' if gender_raw in ('male', 'm') else '—'
        name = student.user.names
        reg = student.user.reg_number or ''
        programs = ', '.join(sorted(programs_by_student.get(student.pk, set())))
        haystack = ' '.join((name, reg, grade, family, class_name, gender, programs)).casefold()
        if scope == 'deceased':
            haystack += ' ' + student.status.casefold() + (' deceased alumni' if student.status == 'graduated' else ' deceased student')
        if tokens and not all(t in haystack for t in tokens):
            continue
        row = {'id': student.pk, 'registration': reg, 'name': name,
               'gender': gender, 'grade': grade, 'family': family, 'class_name': class_name}
        photo = student.user.profile_photo
        try:
            # Absolute URL ensures photos work from a separately hosted React frontend.
            row['profile_image'] = request.build_absolute_uri(photo.url) if photo else None
        except (ValueError, AttributeError):
            row['profile_image'] = None
        if scope == 'deceased':
            # No date of death here: do not infer death timing from graduation status alone.
            row['student_status'] = student.status
            row['death_category'] = ('Deceased alumnus/alumna' if student.status == 'graduated'
                                     else 'Student/former student — death timing unverified')
        elif scope == 'dropped':
            row['student_status'] = student.status
        if scope.startswith('leap_'):
            row.update({'programs': programs, 'absent': student.pk in absent_ids,
                        'absence_details': absent_by_student.get(student.pk, [])})
        rows.append(row)

    rows.sort(key=lambda r: (' '.join(sorted(r['name'].casefold().split())), r['name'].casefold(), r['id']))
    summary = {'students':len(people)}
    if scope.startswith('leap_'):
        registered = len(enrolled_ids)
        absent = len(absent_ids)
        summary = {'registered': registered, 'absent': absent,
                   'attending': max(0, registered-absent),
                   'attendance': round(100*(registered-absent)/registered, 1) if registered else None}
    return Response({'scope': scope, 'total':len(rows), 'offset':offset, 'page_size':LIMIT,
                     'results': rows[offset:offset+LIMIT], 'has_more': offset+LIMIT<len(rows),
                     'summary':summary})
