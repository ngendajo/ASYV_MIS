"""Case drill-down for authorized clinical staff and executive oversight."""
from collections import defaultdict
from django.db import models
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import OperationalEvent
from .views import may, err, roles, ROLE_ACCESS
from academics.models import ClassEnrollment
from registry.position_dashboards import has_program_oversight

KIND_BY_INDICATOR = {
    'clinic_visits': 'clinic_visit',
    'hospital_referrals': 'hospital_referral',
    'emergency_cases': 'emergency',
    'referral_followups': 'referral_followup',
    'public_health_activities': 'public_health_activity',
    'life_skills_sessions': 'life_skills',
    'students_missing_meals': 'missed_meal',
    'family_hygiene_inspections': 'hygiene_inspection',
}

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def kpi_detail(request):
    indicator = request.query_params.get('indicator', '')
    # ASYV_ACTIVE_LEAP_PROGRAMS_POPUP_V1: programs with CURRENT enrolled students.
    if indicator == 'leap_programs':
        from django.db.models import Count
        from registry.models import StudentEPEnrollment
        if not (request.user.is_superuser or may(request.user, 'leap', write=False)
                or has_program_oversight(request.user)):
            return err('Not authorized to view LEAP programs.', 403)
        enrollments = StudentEPEnrollment.objects.filter(
            student__status='ongoing'
        ).exclude(student__user__life_status__iexact='died')
        # Do not rely on EPProgram.is_active: a program is active if it has a
        # current student enrollment. Count every student only once per program.
        program_rows = list(enrollments.values(
            'program_id', 'program__name', 'program__program_type'
        ).annotate(students=Count('student_id', distinct=True)).order_by(
            'program__program_type', 'program__name', 'program_id'))
        grade_rows = enrollments.values(
            'program_id', 'student__family__grade__name'
        ).annotate(students=Count('student_id', distinct=True))
        by_grade = {}
        for row in grade_rows:
            by_grade.setdefault(row['program_id'], []).append({
                'grade': row['student__family__grade__name'] or 'Unassigned grade',
                'students': row['students'],
            })
        category_names = {
            'club': 'Club', 'sport': 'EP — Sport',
            'ep_art': 'EP — Art', 'ep_science': 'EP — Science',
            'professional_skills': 'Professional',
        }
        programs = [{
            'id': row['program_id'],
            'name': row['program__name'],
            'type': row['program__program_type'],
            'category': category_names.get(row['program__program_type'], row['program__program_type']),
            'current_students': row['students'],
            'grades': sorted(by_grade.get(row['program_id'], []), key=lambda item: item['grade']),
        } for row in program_rows if row['students'] > 0]
        return Response({
            'supported': True, 'detail_type': 'leap_programs',
            'indicator': indicator,
            'total_programs': len(programs),
            'registered_students': enrollments.values('student_id').distinct().count(),
            'programs': programs,
        })
    # ASYV_CRC_KPI_DETAILS_V1
    if indicator == 'crc_sessions':
        # This detail endpoint uses the exact same categories as kpi_value().
        from lfhs_reports.models import WeeklyCRCItem
        user = request.user
        if not (may(user, 'crc', write=False) or has_program_oversight(user) or user.is_superuser):
            return err('Not authorized to view CRC reports.', 403)
        start = parse_date(request.query_params.get('start', ''))
        end = parse_date(request.query_params.get('end', ''))
        if not start or not end or start > end or start > timezone.localdate():
            return err('Valid reporting period required.')
        # Overlap is intentional: CRC reports run Monday-Sunday, including terms
        # starting/ending mid-week. Matches the CRC summary KPI calculation.
        items = (WeeklyCRCItem.objects
                 .filter(report__week_start__lte=end,
                         report__week_end__gte=start,
                         is_deleted=False,
                         section__in=['ALUMNI', 'PARTNERSHIP', 'CRC_SUCCESS', 'CRC_CHALLENGE', 'CRC_RECOMMENDATION'])
                 .exclude(description__isnull=True)
                 .exclude(description__regex=r'^\s*$')
                 .select_related('report', 'report__created_by')
                 .order_by('report__week_start', 'section', 'order', 'id'))
        rows = [{
            'id': x.id,
            'week_start': x.report.week_start.isoformat(),
            'week_end': x.report.week_end.isoformat(),
            'reference_date': x.report.reference_date.isoformat(),
            'section': x.section,
            'section_label': x.get_section_display(),
            'description': x.description,
            'prepared_by': x.report.created_by.names if x.report.created_by_id else '',
        } for x in items]
        return Response({
            'supported': True, 'detail_type': 'crc_activities',
            'indicator': indicator, 'department': 'crc',
            'start': start.isoformat(), 'end': end.isoformat(),
            'total_activities': sum(x['section'] in ('ALUMNI','PARTNERSHIP','CRC_SUCCESS') for x in rows),
            'success_activities': sum(x['section']=='CRC_SUCCESS' for x in rows),
            'challenges': sum(x['section']=='CRC_CHALLENGE' for x in rows),
            'recommendations': sum(x['section']=='CRC_RECOMMENDATION' for x in rows),
            'alumni_activities': sum(x['section']=='ALUMNI' for x in rows),
            'partnership_activities': sum(x['section']=='PARTNERSHIP' for x in rows),
            'records': rows,
        })
    kind = KIND_BY_INDICATOR.get(indicator)
    if kind is None:
        return Response({'supported': False, 'message': 'This KPI is calculated from another data source. Its detailed report is not connected yet.'})
    department = 'clinic' if kind in {'clinic_visit','hospital_referral','emergency','referral_followup'} else 'public_health'
    user = request.user
    if not (may(user, department, write=False) or has_program_oversight(user) or user.is_superuser):
        return err('Not authorized to view this department.',403)
    start, end = parse_date(request.query_params.get('start','')), parse_date(request.query_params.get('end',''))
    if not start or not end or start > end or start > timezone.localdate():
        return err('Valid reporting period required.')
    end = min(end, timezone.localdate())
    qs = OperationalEvent.objects.filter(kind=kind,day__range=(start,end)).select_related('student__user','student__family__grade','family__grade').order_by('-day','-id')
    if department == 'public_health':
        # Public Health reports are activity records, not student consultation cases.
        # Do not return student identifiers, class/family, or grade breakdowns.
        by_type = defaultdict(int)
        total = completed = 0
        activity_rows = []
        for event in qs.iterator():
            total += 1
            activity_type = event.get_kind_display()
            by_type[activity_type] += 1
            if (event.status or '').lower() in ('completed', 'complete', 'closed', 'done'):
                completed += 1
            if len(activity_rows) < 200:
                activity_rows.append({
                    'id': event.id,
                    'day': event.day.isoformat(),
                    'type': activity_type,
                    'activity': (event.title or 'Not specified').strip(),
                    'status': event.status,
                })
        return Response({
            'supported': True,
            'indicator': indicator,
            'department': department,
            'start': start.isoformat(),
            'end': end.isoformat(),
            'total_activities': total,
            'completed_activities': completed,
            'activity_summary': [
                {'type': name, 'total': count}
                for name, count in sorted(by_type.items(), key=lambda row: (-row[1], row[0]))
            ],
            'records': activity_rows,
            'records_limited': total > 200,
        })
    # The CEO and Program Director share program-oversight access.
    # Other roles retain the existing department-scoped permissions.
    can_see_records = bool(user.is_superuser or has_program_oversight(user) or (roles(user) & ROLE_ACCESS.get(department,set())))
    severities = defaultdict(int)
    grades = defaultdict(lambda: {'cases': 0, 'students': set()})
    events_by_student = defaultdict(list)
    items = []
    case_count = 0
    distinct_students = set()
    # The reporting period determines a student's class; a current enrollment alone
    # must not be used to describe a historical visit.
    for x in qs.iterator():
        case_count += 1
        severity = (x.severity or 'pending').strip().lower()
        severity_label = {'mild':'Mild','moderate':'Moderate','severe':'Severe','critical':'Critical','pending':'Pending clinical review'}.get(severity,'Pending clinical review')
        if severity == 'mild' and x.severity_source == 'provisional_default':
            severity_label = 'Mild (provisional)'
        severities[severity_label] += 1
        family = x.family if x.family_id else (x.student.family if x.student_id else None)
        grade = family.grade.name if family else 'Unassigned'
        grades[grade]['cases'] += 1
        if x.student_id:
            distinct_students.add(x.student_id)
            grades[grade]['students'].add(x.student_id)
            if can_see_records:
                events_by_student[x.student_id].append(x)
        if can_see_records and len(items) < 200:
            items.append({
                'id': x.id, 'student_id': x.student_id,
                'day': x.day.isoformat(), 'type': x.get_kind_display(),
                'severity': severity_label,
                'student': x.student.user.names if x.student_id else '',
                'grade': grade, 'status': x.status,
            })

    student_rows = []
    if can_see_records and events_by_student:
        # Retrieve placements in one query. The academic class applicable on the
        # student's most recent recorded visit is used, including closed transfers.
        enrollments = defaultdict(list)
        for enrollment in ClassEnrollment.objects.filter(
            student_id__in=events_by_student.keys(),
            enrolled_on__lte=end,
        ).filter(
            models.Q(exited_on__isnull=True) | models.Q(exited_on__gte=start)
        ).select_related(
            'academic_class__level_combination__level',
            'academic_class__level_combination__combination',
        ).order_by('-enrolled_on', '-id'):
            enrollments[enrollment.student_id].append(enrollment)

        for student_id, student_events in events_by_student.items():
            latest = max(student_events, key=lambda event: (event.day, event.id))
            family = latest.family if latest.family_id else latest.student.family
            grade = family.grade.name if family else 'Unassigned'
            family_name = family.name if family else 'Unassigned'
            placement = next((entry for entry in enrollments[student_id]
                if entry.enrolled_on <= latest.day and
                (entry.exited_on is None or entry.exited_on >= latest.day)), None)
            class_name = placement.academic_class.name if placement else 'Not recorded'
            student_rows.append({
                'id': student_id, 'name': latest.student.user.names,
                'registration': latest.student.user.reg_number or '',
                'grade': grade, 'class_name': class_name,
                'family': family_name, 'cases': len(student_events),
                'last_visit': latest.day.isoformat(), 'status': latest.status,
            })
        student_rows.sort(key=lambda row: (row['name'].casefold(), row['id']))

    # Enrich the case table with each student's registered identity and the
    # historical placement resolved above (latest visit within the period).
    students_by_id = {row['id']: row for row in student_rows}
    for item in items:
        person = students_by_id.get(item.pop('student_id', None))
        item['registration'] = person['registration'] if person else ''
        item['class_name'] = person['class_name'] if person else 'Not recorded'
        item['family'] = person['family'] if person else 'Not recorded'

    return Response({
        'supported': True, 'indicator': indicator, 'department': department,
        'start': start.isoformat(), 'end': end.isoformat(),
        'total_cases': case_count, 'unique_students': len(distinct_students),
        'restricted': not can_see_records,
        'severity_summary': (
            sorted([{'severity': label, 'total': count} for label, count in severities.items()],
                   key=lambda row: (-row['total'], row['severity']))
            if can_see_records else []
        ),
        'grade_summary': sorted([
            {'grade': grade, 'cases': row['cases'], 'individuals': len(row['students'])}
            for grade, row in grades.items()
        ], key=lambda row: row['grade']),
        'student_list': student_rows,
        'records': items, 'records_limited': can_see_records and case_count > 200,
    })
