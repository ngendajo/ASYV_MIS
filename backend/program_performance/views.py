"""ASYV MIS operational reporting, with strict server-side position permissions.

The dashboard prototype is a design reference; example numbers never become records.
Client-supplied user IDs, department names and metrics never authorize access.
"""
from registry.position_dashboards import has_program_oversight as _exec_population_access
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from registry.models import StudentProfile, EPProgram, StudentEPEnrollment, AcademicYear, Term, StaffAssignment
from registry.position_dashboards import active_dashboard_roles, has_program_oversight
from .models import DepartmentTarget, OperationalEvent, LEAPAttendance, DepartmentAction, CRCAlumniEvent
from health_catalog.models import HealthProblem
from django.db import IntegrityError
from registry.position_dashboards import canonical

DEPTS = {
    'clinic': 'Clinic', 'public_health': 'Public Health', 'academics': 'Academics (LFHS)',
    'crc': 'Career Resources Centre', 'student_support': 'Parental Wholeness', 'leap': 'LEAP',
}
SUPERVISOR_GROUPS = {
    'healthy_living': ('Healthy Living', ('clinic', 'public_health')),
    'school_supervision': ('School', ('academics', 'crc')),
    'student_life_supervision': ('Student Life', ('student_support', 'leap')),
}
ROLE_ACCESS = {
    'clinic': {'health_nurse', 'health_living_director'},
    'public_health': {'public_health_officer', 'health_living_director'},
    'academics': {'school_leadership'},
    'crc': {'crc_lead', 'school_leadership'},
    'student_support': {'student_support', 'student_life_director'},
    'leap': {'leap_coordinator', 'student_life_director'},
}
KPI = [
    ('clinic_visits', 'clinic', 'Clinic visits', 120, 'max', ''),
    ('hospital_referrals', 'clinic', 'Hospital referrals', 10, 'max', ''),
    ('emergency_cases', 'clinic', 'Emergency cases', 3, 'max', ''),
    ('referral_followups', 'clinic', 'Referral follow-ups completed', 90, 'min', '%'),
    ('public_health_activities', 'public_health', 'Public health activities', 8, 'min', ''),
    ('life_skills_sessions', 'public_health', 'Life Skills sessions', 10, 'min', ''),
    ('students_missing_meals', 'public_health', 'Students missing meals', 15, 'max', ''),
    ('family_hygiene_inspections', 'public_health', 'Hygiene inspections', 10, 'min', ''),
    ('school_attendance', 'academics', 'Academic class attendance', 95, 'min', '%'),
    ('family_attendance', 'student_support', 'Family attendance', 95, 'min', '%'),
    ('leap_attendance', 'leap', 'LEAP attendance', 85, 'min', '%'),
    ('leap_students', 'leap', 'Students attending LEAP', 420, 'min', ''),
    ('leap_programs', 'leap', 'Active LEAP programs', 14, 'min', ''),
    ('crc_sessions', 'crc', 'CRC activities recorded', 6, 'min', ''),
]
SPEC = {x[0]: x for x in KPI}
EVENT_DEPT = {
    'clinic_visit':'clinic', 'hospital_referral':'clinic', 'emergency':'clinic',
    'referral_followup':'clinic', 'public_health_activity':'public_health',
    'life_skills':'public_health', 'missed_meal':'public_health',
    'hygiene_inspection':'public_health',
}

def roles(user):
    if not user.is_authenticated or not user.is_active or getattr(user,'life_status','') == 'died':
        return set()
    return {r['key'] for r in active_dashboard_roles(user)}

def may(user, department, write=False):
    if not user.is_authenticated or not user.is_active: return False
    if getattr(user,'life_status','') == 'died': return False
    if user.is_superuser: return True
    r=roles(user)
    if not write and has_program_oversight(user): return True
    return bool(r & ROLE_ACCESS.get(department,set()))

def can_target(user, department):
    return may(user,department,write=True) or has_program_oversight(user)

def err(msg,code=400): return Response({'detail':msg},status=code)

def day_arg(raw, default=None):
    if raw is None: return default
    day=parse_date(str(raw))
    return day if day and day<=timezone.localdate() else None

def term_weeks(term):
    """Term Week 1 starts on term.start_date, ending on Sunday; final week is clipped to term end."""
    weeks = []
    start = term.start_date
    n = 1
    while start <= term.end_date:
        last = min(start + timedelta(days=6-start.weekday()), term.end_date)
        weeks.append({'number': n, 'start': start, 'end': last,
                      'label': f'Week {n}: {start:%d %b} – {last:%d %b}'})
        start = last + timedelta(days=1)
        n += 1
    return weeks

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def terms(request):
    """Expose academic-year / term calendar without internal database IDs in display labels."""
    if not (request.user.is_superuser or roles(request.user)):
        return err('No active staff dashboard position.', 403)
    years = AcademicYear.objects.order_by('-start_date')
    data = []
    for year in years:
        term_rows = []
        for term in Term.objects.filter(academic_year=year).order_by('number'):
            weeks = term_weeks(term)
            term_rows.append({'id': term.pk, 'number': term.number, 'name': f'Term {term.number}',
                              'start_date': term.start_date.isoformat(), 'end_date': term.end_date.isoformat(),
                              'weeks': [{'number': w['number'], 'start': w['start'].isoformat(),
                                         'end': w['end'].isoformat(), 'label': w['label']} for w in weeks]})
        data.append({'id':year.pk,'name':year.name,'start_date':year.start_date.isoformat(),
                     'end_date':year.end_date.isoformat(),'terms':term_rows})
    return Response({'years':data,'today':timezone.localdate().isoformat()})


def attendance_percent(mode, begin, end):
    """Unique absent current students / unique current students in the period."""
    from registry.models import StudentProfile
    from family_attendance.models import AttendanceEntry
    if mode not in ('family', 'class'):
        return None
    last = min(end, timezone.localdate())
    if last < begin:
        return None
    students = StudentProfile.objects.filter(status='ongoing')
    total = students.values('id').distinct().count()
    if total == 0:
        return None
    from datetime import timedelta
    weekdays = [begin + timedelta(days=i) for i in range((last - begin).days + 1)
                if (begin + timedelta(days=i)).weekday() < 5]
    absent = (AttendanceEntry.objects.filter(
        mode=mode, status='absent',
        attendance_date__in=weekdays,
        student_id__in=students.values('id'),
    ).values('student_id').distinct().count())
    return round(100 * max(0, total - absent) / total, 1)



# ASYV_LEAP_CURRENT_REGISTRATION_KPIS_V1

def _current_leap_enrollments():
    """A program is report-active if it has >=1 CURRENT enrolled student.

    Enrollment.status holds program TYPE, not activity state.  Do not rely on
    EPProgram.is_active for this specific business definition.
    """
    return (StudentEPEnrollment.objects.filter(student__status='ongoing')
            .exclude(student__user__life_status__iexact='died'))


def _leap_week_figures(begin, end):
    """Deduplicate current students across every registered LEAP program.

    One student absent multiple days or programs counts ONCE in numerator.
    Historic absence records for students no longer enrolled are excluded.
    """
    from datetime import timedelta

    last = min(end, timezone.localdate())
    if last < begin:
        return {'registered': 0, 'absent': 0, 'attending': 0, 'rate': None}

    enrolled = _current_leap_enrollments()
    ids = enrolled.values_list('student_id', flat=True).distinct()
    total = ids.count()
    if total == 0:
        return {'registered': 0, 'absent': 0, 'attending': 0, 'rate': None}

    weekdays = [begin + timedelta(days=i) for i in range((last - begin).days + 1)
                if (begin + timedelta(days=i)).weekday() < 5]

    # Only count absences at a program the student is CURRENTLY registered in.
    # Pair validation avoids counting a historical program that they left.
    absent_pairs = (LEAPAttendance.objects.filter(
        day__in=weekdays, status='absent', student_id__in=ids)
        .values_list('student_id', 'program_id').distinct())
    valid_pairs = set(enrolled.values_list('student_id', 'program_id').distinct())
    absent_ids = {sid for sid, program_id in absent_pairs
                  if (sid, program_id) in valid_pairs}

    absent = len(absent_ids)
    attending = max(0, total - absent)
    return {'registered': total, 'absent': absent,
            'attending': attending, 'rate': round(100 * attending / total, 1)}


def leap_percent(begin, end):
    """Weekly LEAP attendance (%) based on unique current registrations."""
    return _leap_week_figures(begin, end)['rate']


def kpi_value(key,begin,end):
    # CRC weekly reports were migrated into lfhs_reports, not OperationalEvent.
    # Handle CRC before the generic operational-event no-data guard.
    if key == 'crc_sessions':
        from lfhs_reports.models import WeeklyCRCItem
        return (WeeklyCRCItem.objects
                .filter(report__week_start__lte=end,
                        report__week_end__gte=begin,
                        is_deleted=False,
                        section__in=['ALUMNI', 'PARTNERSHIP', 'CRC_SUCCESS'])
                .exclude(description__isnull=True)
                .exclude(description__regex=r'^\s*$')
                .count())
    event=OperationalEvent.objects.filter(day__gte=begin,day__lte=end)
    event_department=SPEC[key][1]
    kinds=[name for name, dept in EVENT_DEPT.items() if dept==event_department]
    # A week without ANY event submissions in this department is unknown, not zero.
    if kinds and not event.filter(kind__in=kinds).exists():
        return None
    if key=='clinic_visits': return event.filter(kind='clinic_visit').count()
    if key=='hospital_referrals': return event.filter(kind='hospital_referral').count()
    if key=='emergency_cases': return event.filter(kind='emergency').count()
    if key=='referral_followups':
        q=event.filter(kind='hospital_referral'); total=q.count()
        return round(100*q.filter(status='completed').count()/total,1) if total else None
    if key=='public_health_activities': return event.filter(kind='public_health_activity').count()
    if key=='life_skills_sessions': return event.filter(kind='life_skills').count()
    if key=='students_missing_meals': return event.filter(kind='missed_meal').values('student_id').distinct().count()
    if key=='family_hygiene_inspections': return event.filter(kind='hygiene_inspection').count()
    if key=='school_attendance': return attendance_percent('class',begin,end)
    if key=='family_attendance': return attendance_percent('family',begin,end)
    if key=='leap_attendance': return leap_percent(begin,end)
    if key=='leap_students': return _leap_week_figures(begin,end)['attending']
    if key=='leap_programs': return _current_leap_enrollments().values('program_id').distinct().count()

    return None

def indicator(definition, overrides,begin,end):
    key,dept,label,default,direction,unit=definition
    override=overrides.get(key)
    target=float(override.target) if override else default
    direction=override.direction if override else direction
    value=kpi_value(key,begin,end)
    if value is None: status='no_data'; achieved=None
    else:
        achieved = (value >= target if direction=='min' else value <= target)
        ratio=(value/target) if direction=='min' and target else (target/value if value else 1.0)
        status='on_target' if achieved else ('near_target' if ratio>=0.85 else 'below_target')
    return {'key':key,'department':dept,'label':override.label if override else label,
            'value':value,'target':target,'direction':direction,'unit':override.unit if override else unit,
            'status':status,'achieved':achieved}

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dashboard(request):
    term_id=request.query_params.get('term')
    if not str(term_id or '').isdigit():return err('Select an academic term.')
    term=Term.objects.select_related('academic_year').filter(pk=int(term_id)).first()
    if not term:return err('Academic term not found.',404)
    weeks=term_weeks(term)
    week_raw=request.query_params.get('week','1')
    if week_raw=='term':
        start,end=term.start_date,term.end_date
        selection='term'
        week_number=None
    else:
        if not str(week_raw).isdigit():return err('Invalid reporting week.')
        number=int(week_raw)
        if number<1 or number>len(weeks):return err('Reporting week is outside this term.')
        chosen=weeks[number-1]
        start,end=chosen['start'],chosen['end']
        selection='week'
        week_number=number
    department=request.query_params.get('department','overview')
    group = SUPERVISOR_GROUPS.get(department)
    if department != 'overview' and department not in DEPTS and not group:
        return err('Unknown department.')
    if department == 'overview' and not has_program_oversight(request.user):
        return err('Executive permission required.',403)
    if group:
        group_keys = group[1]
        if not all(may(request.user, dept) for dept in group_keys):
            return err('Supervisor department access denied.',403)
    elif department != 'overview' and not may(request.user,department):
        return err('Department access denied.',403)
    overrides={o.key:o for o in DepartmentTarget.objects.all()}
    selected = KPI if department == 'overview' else [x for x in KPI if x[1] in group[1]] if group else [x for x in KPI if x[1] == department]
    latest=[indicator(x,overrides,start,end) for x in selected]
    # Targets configured in this version are WEEKLY. Scale additive event and
    # attendance-count targets for the full-term rollup; never scale percentages
    # or the active program inventory indicator.
    if selection=='term':
        count_keys={'clinic_visits','hospital_referrals','emergency_cases',
                    'public_health_activities','life_skills_sessions',
                    'students_missing_meals','family_hygiene_inspections',
                    'leap_students','crc_sessions'}
        for entry in latest:
            if entry['key'] not in count_keys:continue
            entry['target']=round(float(entry['target'])*len(weeks),2)
            if entry['value'] is None:
                entry['status']='no_data';entry['achieved']=None
            else:
                achieved=(entry['value']>=entry['target'] if entry['direction']=='min'
                          else entry['value']<=entry['target'])
                if entry['direction']=='min':ratio=(entry['value']/entry['target']) if entry['target'] else 1
                else:ratio=(entry['target']/entry['value']) if entry['value'] else 1
                entry['achieved']=achieved
                entry['status']='on_target' if achieved else ('near_target' if ratio>=0.85 else 'below_target')
    trends=[]
    # Every reporting week belongs to this selected term, never the previous or next term.
    for w in weeks:
        trends.append({'week':w['start'].isoformat(),'week_number':w['number'],
                       'label':w['label'],'values':{x[0]:kpi_value(x[0],w['start'],w['end']) for x in selected}})
    permitted=DEPTS.keys() if department=='overview' else group[1] if group else [department]
    actions=list(DepartmentAction.objects.filter(department__in=permitted).order_by('-created_at')[:100].values('id','department','title','owner','owner_user_id','priority','due_date','status','support_needed','reflection'))
    return Response({'registered_students_total': StudentProfile.objects.filter(status='ongoing').exclude(user__life_status__iexact='died').count(),
                     'alumni_total': StudentProfile.objects.filter(status='graduated').count(),
                     # ASYV_EXEC_DROPPED_DECEASED_V1: executive population indicators
                     'dropped_students_total': (StudentProfile.objects.filter(status='dropped').exclude(user__life_status__iexact='died').count() if (request.user.is_superuser or _exec_population_access(request.user)) else None),
                     'deceased_total': (StudentProfile.objects.filter(user__life_status__iexact='died').count() if (request.user.is_superuser or _exec_population_access(request.user)) else None),'department':department,'department_name':group[0] if group else DEPTS.get(department,'Program Director · Overall'),
                     'week_start':start.isoformat(),'through_date':end.isoformat(),
                     'academic_year':term.academic_year.name,'term_id':term.pk,'term_number':term.number,
                     'reporting_period':selection,'week_number':week_number,'term_weeks':len(weeks),
                     'indicators':latest,'trends':trends,'actions':actions,
                     'departments':[{'key':k,'name':DEPTS[k]} for k in group[1]] if group else ([{'key':k,'name':name} for k,name in DEPTS.items() if may(request.user,k)] if department=='overview' else []),
                     'can_edit_targets':bool(has_program_oversight(request.user) or (all(may(request.user, d, write=True) for d in group[1]) if group else may(request.user, department, write=True))),
                     'can_record': department in EVENT_DEPT.values() and may(request.user,department,write=True),
                     'can_record_leap':department=='leap' and may(request.user,'leap',write=True),
                     'demo':False})

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def update_target(request):
    key=request.data.get('key'); definition=SPEC.get(key)
    if not definition:return err('Unknown indicator.')
    department=definition[1]
    if not can_target(request.user,department):return err('Target editing not authorized.',403)
    try:
        raw=Decimal(str(request.data.get('target')))
        if not raw.is_finite() or raw<0 or raw>100000000:raise ValueError()
    except (InvalidOperation,ValueError,TypeError):return err('Target must be a nonnegative finite number.')
    if definition[5]=='%' and raw>100:return err('Percentage target must not exceed 100.')
    direction=request.data.get('direction',definition[4])
    if direction not in ('min','max'): return err('Invalid direction.')
    defaults={'department':department,'label':definition[2],'unit':definition[5],
              'target':raw,'direction':direction,'updated_by':request.user}
    obj,_=DepartmentTarget.objects.update_or_create(key=key,defaults=defaults)
    return Response({'saved':True,'key':obj.key,'target':float(obj.target),'direction':obj.direction})

@api_view(['GET','POST','PATCH'])
@permission_classes([IsAuthenticated])
def events(request):
    if request.method == 'PATCH':
        if not may(request.user, 'clinic', write=True):
            return err('Not authorized to assess Clinic records.', 403)
        pk = request.data.get('id')
        if not str(pk or '').isdigit():
            return err('Valid record id required.')
        value = str(request.data.get('severity', '')).lower().strip()
        if value not in {'pending', 'mild', 'moderate', 'severe', 'critical'}:
            return err('Invalid severity.')
        with transaction.atomic():
            obj = OperationalEvent.objects.select_for_update().filter(
                pk=pk, kind__in={'clinic_visit', 'hospital_referral', 'emergency', 'referral_followup'}
            ).first()
            if obj is None:
                return err('Clinic record not found.', 404)
            obj.severity = value
            obj.severity_source = 'staff_entered' if value != 'pending' else ''
            obj.severity_assessed_by = request.user if value != 'pending' else None
            obj.severity_assessed_at = timezone.now() if value != 'pending' else None
            obj.save(update_fields=['severity', 'severity_source', 'severity_assessed_by', 'severity_assessed_at'])
        return Response({'saved': True, 'id': obj.pk, 'severity': obj.severity})

    clinic_kinds = {'clinic_visit', 'hospital_referral', 'emergency', 'referral_followup'}
    allowed_severity = {'pending', 'mild', 'moderate', 'severe', 'critical'}
    if request.method == 'PATCH':
        if not may(request.user, 'clinic', write=True): return err('Not authorized to assess Clinic records.', 403)
        pk = request.data.get('id')
        if not str(pk or '').isdigit(): return err('Valid record id required.')
        value = str(request.data.get('severity', '')).lower().strip()
        if value not in allowed_severity: return err('Invalid severity.')
        with transaction.atomic():
            obj = OperationalEvent.objects.select_for_update().filter(pk=pk, kind__in=clinic_kinds).first()
            if not obj: return err('Clinic record not found.', 404)
            obj.severity = value
            obj.severity_source = 'staff_entered' if value != 'pending' else ''
            obj.severity_assessed_by = request.user if value != 'pending' else None
            obj.severity_assessed_at = timezone.now() if value != 'pending' else None
            obj.save(update_fields=['severity','severity_source','severity_assessed_by','severity_assessed_at'])
        return Response({'saved': True, 'id': obj.id, 'severity': obj.severity})
    if request.method=='GET':
        kind=request.query_params.get('kind','')
        if kind not in EVENT_DEPT:return err('Specify a valid event type.')
        if not may(request.user,EVENT_DEPT[kind],write=True):return err('Restricted operational records.',403)
        q=list(OperationalEvent.objects.filter(kind=kind).select_related(
            'student__user', 'student__family__grade', 'family__grade'
        ).order_by('-day','-id')[:100])
        student_ids={x.student_id for x in q if x.student_id}
        placements={}
        if student_ids:
            from academics.models import ClassEnrollment
            for placement in ClassEnrollment.objects.filter(student_id__in=student_ids).select_related('academic_class').order_by('-enrolled_on','-id'):
                placements.setdefault(placement.student_id,[]).append(placement)
        results=[]
        for x in q:
            family=x.family if x.family_id else (x.student.family if x.student_id else None)
            placement=next((a for a in placements.get(x.student_id,[]) if a.enrolled_on<=x.day and (a.exited_on is None or a.exited_on>=x.day)),None)
            results.append({
                'id':x.id,'kind':x.kind,'day':x.day,
                'student_name':x.student.user.names if x.student_id else '',
                'registration':x.student.user.reg_number if x.student_id else '',
                'grade':family.grade.name if family else '',
                'class_name':placement.academic_class.name if placement else '',
                'family_name':family.name if family else '',
                'title':x.title,'details':x.details,'meal':x.meal,
                'status':x.status,'followup_due':x.followup_due,
                'severity':x.severity,'severity_source':x.severity_source,
            })
        return Response({'results':results})
    kind=request.data.get('kind')
    if kind not in EVENT_DEPT:return err('Invalid event type.')
    if not may(request.user,EVENT_DEPT[kind],write=True):return err('Not authorized to record this event.',403)
    day=day_arg(request.data.get('day'))
    if not day:return err('Valid past or current date required.')
    case_origin=request.data.get('case_origin','unknown')
    if case_origin not in {'new','existing','unknown'}:return err('Invalid case category.')
    title=str(request.data.get('title','')).strip()
    if len(title)>180 or (not title and kind not in clinic_kinds):return err('Title is required (up to 180 characters).')
    severity = str(request.data.get('severity', 'pending')).strip().lower()
    if kind in clinic_kinds and severity not in allowed_severity: return err('Invalid clinical severity.')
    if kind not in clinic_kinds: severity = 'pending'
    status=request.data.get('status','open')
    if status not in {'open','ongoing','completed'}:return err('Invalid status.')
    student_id=request.data.get('student') or None
    student=None
    if student_id:
        if not str(student_id).isdigit():return err('Invalid student.')
        student=StudentProfile.objects.select_related('user','family').filter(pk=student_id,status='ongoing').exclude(user__life_status__iexact='died').first()
        if not student:return err('Selected student is not currently eligible.')
    if kind in {'clinic_visit','hospital_referral','emergency','missed_meal'} and not student:
        return err('Select the student for this event.')
    meal=request.data.get('meal','') if kind=='missed_meal' else ''
    if kind=='missed_meal' and meal not in {'breakfast','lunch','dinner'}:return err('Select breakfast, lunch or dinner.')
    followup=day_arg(request.data.get('followup_due')) if request.data.get('followup_due') else None
    # Future follow-up due dates are legitimate; parse them independently of attendance dates.
    if request.data.get('followup_due'):
        followup=parse_date(str(request.data['followup_due']))
        if not followup:return err('Invalid follow-up date.')
    details=str(request.data.get('details','')).strip()
    if len(details)>3000:return err('Details too long.')
    # The existing title remains for backward compatibility and reporting.
    # Clinic-only records use a canonical HealthProblem entry; new names are saved once.
    health_problem = None
    if kind in clinic_kinds:
        # Clinical severity is now the primary Clinic form field.
        # Preserve any explicit legacy diagnosis when older API clients supply one,
        # but do not invent a diagnosis for new severity-only records.
        if title:
            label = ' '.join(title.split())
            key = label.casefold()
            try:
                health_problem, _ = HealthProblem.objects.get_or_create(
                    name_key=key, defaults={'name': label}
                )
            except IntegrityError:
                health_problem = HealthProblem.objects.get(name_key=key)
            if not health_problem.is_active:
                return err('This health problem is inactive. Contact the clinic administrator.')
            title = health_problem.name
        else:
            title = 'Clinic assessment'
    record=OperationalEvent.objects.create(kind=kind,day=day,student=student,
        family=student.family if student else None,title=title,health_problem=health_problem,details=details,status=status,case_origin=case_origin,
        meal=meal,followup_due=followup,recorded_by=request.user,
        severity=severity, severity_source='staff_entered' if severity!='pending' else '',
        severity_assessed_by=request.user if severity!='pending' else None,
        severity_assessed_at=timezone.now() if severity!='pending' else None)
    return Response({'saved':True,'id':record.id},status=201)

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def student_choices(request):
    if not (any(may(request.user,d,write=True) for d in ('clinic','public_health'))):return err('Not authorized.',403)
    q=str(request.query_params.get('q','')).strip()
    if len(q)<2:return Response({'results':[]})
    students=StudentProfile.objects.filter(status='ongoing').exclude(user__life_status__iexact='died').filter(
        Q(user__names__icontains=q)|Q(user__reg_number__icontains=q)).select_related('user')[:30]
    return Response({'results':[{'id':s.id,'name':s.user.names,'reg_number':s.user.reg_number} for s in students]})

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def leap_roster(request):
    """Show only active LEAP programs with currently enrolled ongoing students."""
    if not may(request.user, 'leap', write=True):
        return err('LEAP permission required.', 403)

    from registry.models import Grade

    # StudentEPEnrollment.status contains the PROGRAM TYPE, not an active flag.
    # Never interpret it as an active/inactive enrollment indicator.
    current_enrollments = StudentEPEnrollment.objects.filter(
        student__status='ongoing',
    ).exclude(student__user__life_status__iexact='died')

    # Hide programs with no currently enrolled ongoing students.
    current_program_ids = current_enrollments.values_list('program_id', flat=True).distinct()
    programs = EPProgram.objects.filter(
        pk__in=current_program_ids
    ).order_by('program_type', 'name')

    program_id = request.query_params.get('program')
    if not program_id:
        # Only show cohorts actually represented in current LEAP enrollments.
        grade_ids = current_enrollments.exclude(
            student__family__grade_id__isnull=True
        ).values_list('student__family__grade_id', flat=True).distinct()
        grades = Grade.objects.filter(pk__in=grade_ids).order_by('name')
        return Response({
            'programs': [
                {'id': p.id, 'name': p.name, 'type': p.program_type}
                for p in programs
            ],
            'grades': [{'id': g.id, 'name': g.name} for g in grades],
        })

    program = programs.filter(pk=program_id).first() if str(program_id).isdigit() else None
    day = day_arg(request.query_params.get('date'))
    if not program or not day:
        return err('Valid current program and attendance date required.')

    grade_id = request.query_params.get('grade')
    if grade_id and not str(grade_id).isdigit():
        return err('Invalid grade.')

    enrollments = current_enrollments.filter(program=program)
    if grade_id:
        enrollments = enrollments.filter(student__family__grade_id=int(grade_id))

    students = StudentProfile.objects.filter(
        pk__in=enrollments.values_list('student_id', flat=True),
        status='ongoing',
    ).exclude(user__life_status__iexact='died').select_related(
        'user', 'family__grade'
    ).order_by('user__names').distinct()

    marked = {
        x.student_id: x
        for x in LEAPAttendance.objects.filter(day=day, program=program)
    }
    return Response({
        'program': {'id': program.id, 'name': program.name, 'type': program.program_type},
        'date': day.isoformat(),
        'students': [
            {
                'id': s.id,
                'name': s.user.names,
                'registration': s.user.reg_number or '',
                'grade': s.family.grade.name if s.family_id and s.family.grade_id else '',
                'status': marked[s.id].status if s.id in marked else '',
                'reason': marked[s.id].reason if s.id in marked else '',
            }
            for s in students
        ],
    })

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def save_leap(request):
    """Absence-only saves. Clear removes one previously saved attendance mark."""
    if not may(request.user, 'leap', write=True):
        return err('LEAP permission required.', 403)
    day = day_arg(request.data.get('date'))
    program_id = request.data.get('program')
    program = EPProgram.objects.filter(pk=program_id).first() if str(program_id or '').isdigit() else None
    entries = request.data.get('entries')
    if not day or not program or not isinstance(entries, list) or not entries or len(entries)>500:
        return err('Provide date, program and up to 500 changed attendance records.')
    valid = set(StudentEPEnrollment.objects.filter(program=program, student__status='ongoing').exclude(
        student__user__life_status__iexact='died').values_list('student_id',flat=True))
    clean = {}
    for item in entries:
        try:
            sid=int(item['student']); status=item['status']
        except (TypeError,ValueError,KeyError):
            return err('Invalid student or attendance status.')
        if sid not in valid or status not in ('absent','clear') or sid in clean:
            return err('Invalid or duplicate program attendee.')
        reason = str(item.get('reason') or '').strip()
        if len(reason)>1000:
            return err('Reason must be at most 1000 characters.')
        clean[sid]=(status,reason if status=='absent' else '')
    with transaction.atomic():
        EPProgram.objects.select_for_update().get(pk=program.pk)
        for sid,(status,reason) in clean.items():
            if status=='clear':
                LEAPAttendance.objects.filter(day=day,program=program,student_id=sid).delete()
            else:
                LEAPAttendance.objects.update_or_create(day=day,program=program,student_id=sid,
                    defaults={'status':'absent','reason':reason,'recorded_by':request.user})
    return Response({'saved':len(clean),'program':program.name,'date':day.isoformat()})

# ASYV_ACTION_PARENT_STAFF_V1
# Action owners can work in the selected subdepartment OR its immediate parent.
# This affects eligibility for assignment, not access to other dashboards.
def action_owner_options_including_parent(dept):
    import re
    from registry.models import Department, StaffAssignment
    from django.db.models import Q
    from django.utils import timezone

    # The keys are the existing program_performance subdepartment identifiers.
    # Values are actual/legacy directory names, not permission grants.
    aliases = {
        'clinic': {'clinic'},
        'public_health': {'public health'},
        'academics': {'academics', 'academics lfhs', 'lfhs', 'liquidnet family high school'},
        'crc': {'crc', 'crc alumni', 'career resources centre', 'career resources center',
                'career resource center', 'career resource centre'},
        'student_support': {'parental wholeness', 'parental wellness',
                            'parental residential care', 'residential care',
                            'parental wholeness residential care'},
        'leap': {'leap', 'life enrichment activities program', 'life enrichment activities'},
    }

    def normalize(name):
        return re.sub(r'[^a-z0-9]+', ' ', str(name or '').casefold()).strip()

    wanted = aliases.get(dept, set())
    if not wanted:
        return []
    departments = list(Department.objects.select_related('parent').all())
    selected = [d for d in departments if normalize(d.name) in wanted]
    if not selected:
        # Fail closed if a subdepartment cannot be identified in People Directory.
        return []

    eligible_ids = {d.pk for d in selected}
    eligible_ids.update(d.parent_id for d in selected if d.parent_id)
    today = timezone.localdate()
    assignments = (StaffAssignment.objects.filter(
        department_id__in=eligible_ids, user__is_active=True
    ).filter(
        Q(start_date__isnull=True) | Q(start_date__lte=today)
    ).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=today)
    ).exclude(user__life_status__iexact='died').select_related(
        'user', 'department'
    ).order_by('user__names', 'user_id'))

    # A person holding two eligible positions must only appear once.
    people = {}
    selected_ids = {d.pk for d in selected}
    for assignment in assignments:
        u = assignment.user
        if u.pk not in people:
            people[u.pk] = {
                'id': u.pk,
                'name': u.names or u.email or str(u.pk),
                'email': u.email or '',
                'assignment_scope': 'subdepartment' if assignment.department_id in selected_ids else 'parent_department',
                'department_name': assignment.department.name,
            }
        elif assignment.department_id in selected_ids:
            people[u.pk]['assignment_scope'] = 'subdepartment'
            people[u.pk]['department_name'] = assignment.department.name
    return sorted(people.values(), key=lambda row: (row['name'].casefold(), row['id']))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def action_staff_options(request):
    dept = request.query_params.get('department', '')
    if dept not in DEPTS:
        return err('Invalid subdepartment.')
    if not (has_program_oversight(request.user) or may(request.user, dept, write=True)):
        return err('Not authorized to assign actions in this subdepartment.', 403)
    return Response({'results': action_owner_options_including_parent(dept)})

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def actions(request):
    if request.method=='GET':
        dept=request.query_params.get('department','overview')
        if dept=='overview' and not (has_program_oversight(request.user)):return err('Not authorized.',403)
        if dept!='overview' and (dept not in DEPTS or not may(request.user,dept)):return err('Not authorized.',403)
        q=DepartmentAction.objects.all() if dept=='overview' else DepartmentAction.objects.filter(department=dept)
        return Response({'results':list(q.order_by('-created_at').values('id','department','title','owner','owner_user_id','priority','due_date','status','support_needed','reflection')[:200])})
    dept=request.data.get('department')
    if dept not in DEPTS or not (may(request.user,dept,write=True) or has_program_oversight(request.user)):return err('Not authorized.',403)
    title=str(request.data.get('title','')).strip()
    if not title or len(title)>220:return err('Action title is required.')
    priority=request.data.get('priority','medium'); status=request.data.get('status','open')
    if priority not in {'high','medium','low'} or status not in {'open','ongoing','blocked','completed'}:return err('Invalid action values.')
    due=parse_date(str(request.data.get('due_date'))) if request.data.get('due_date') else None
    if request.data.get('due_date') and not due:return err('Invalid due date.')
    owner_id = request.data.get('owner_user_id')
    if owner_id is None or isinstance(owner_id, bool) or not str(owner_id).isdigit():
        return err('Select an active staff owner from the selected subdepartment or its parent department.')
    permitted = {row['id']: row for row in action_owner_options_including_parent(dept)}
    owner = permitted.get(int(owner_id))
    if owner is None:
        return err('This staff member has no active assignment in the selected subdepartment or its parent department.', 400)
    if due is None:
        return err('A valid due date is required.')
    obj=DepartmentAction.objects.create(
        department=dept, title=title, owner_user_id=owner['id'], owner=owner['name'][:150],
        priority=priority, due_date=due, status=status,
        support_needed=str(request.data.get('support_needed',''))[:3000],
        reflection=str(request.data.get('reflection',''))[:3000], recorded_by=request.user)
    return Response({'saved':True,'id':obj.id},status=201)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def weekly_breakdown(request):
    """Per-department unique-student attendance for the selected reporting range."""
    from registry.models import StudentProfile, StudentEPEnrollment, Family
    from academics.models import AcademicClass, ClassEnrollment
    from family_attendance.models import AttendanceEntry
    from datetime import timedelta

    term_value = request.query_params.get('term')
    week_value = request.query_params.get('week')
    if not str(term_value or '').isdigit():
        return err('Select a term.')
    term = Term.objects.filter(pk=int(term_value)).first()
    if not term:
        return err('Term not found.', 404)
    weeks = term_weeks(term)
    if week_value == 'term':
        start, end = term.start_date, term.end_date
    elif str(week_value or '').isdigit() and 1 <= int(week_value) <= len(weeks):
        w = weeks[int(week_value)-1]
        start, end = w['start'], w['end']
    else:
        return err('Select a valid term week.')
    if not request.user.is_superuser and not roles(request.user):
        return err('Not authorized.', 403)
    view_all = request.user.is_superuser or 'program_director' in roles(request.user)
    through = min(end, timezone.localdate())
    weekdays = ([start + timedelta(days=i) for i in range((through-start).days+1)
                 if (start + timedelta(days=i)).weekday() < 5]
                if through >= start else [])
    output = []
    current = StudentProfile.objects.filter(status='ongoing')

    # EP: denominator is unique currently enrolled students per program.
    # ASYV_LEAP_BREAKDOWN_CATEGORIES_V1
    # Unique CURRENT students per program (and grade where relevant).
    # Keep the exact persisted program_type values: club, ep_art,
    # ep_science, sport, professional_skills.
    if view_all or may(request.user, 'leap'):
        from registry.models import StudentEPEnrollment
        from datetime import timedelta

        last_day = min(end, timezone.localdate())
        valid_days = ([start + timedelta(days=i)
                       for i in range((last_day - start).days + 1)
                       if (start + timedelta(days=i)).weekday() < 5]
                      if last_day >= start else [])
        active_enrollments = StudentEPEnrollment.objects.filter(
            student__status='ongoing'
        ).exclude(student__user__life_status__iexact='died')
        program_ids = active_enrollments.values_list('program_id', flat=True).distinct()
        programs = EPProgram.objects.filter(
            pk__in=program_ids,
            program_type__in=['club', 'ep_art', 'ep_science', 'sport', 'professional_skills'],
        ).order_by('program_type', 'name', 'id')
        ep_rows = []
        for program in programs:
            members = active_enrollments.filter(program_id=program.pk)
            # ASYV_LEAP_GRADE_FROM_CLASS_ENROLLMENT_V1
            # Derive cohort from each CURRENT student's active academic enrollment
            # in the academic year selected for this report, not from EPProgram.
            member_ids = list(members.values_list('student_id', flat=True).distinct())
            if program.program_type == 'club':
                cohorts = [(None, 'All current grades', member_ids)]
            else:
                from collections import defaultdict
                class_placements = (ClassEnrollment.objects.filter(
                    student_id__in=member_ids,
                    academic_class__academic_year_id=term.academic_year_id,
                    status='active',
                ).select_related('academic_class__grade', 'student__family__grade')
                 .order_by('-enrolled_on', '-id'))
                student_grades = {}
                for placement in class_placements:
                    # A class may have no grade FK. Then use the enrolled
                    # student's assigned residential family cohort.
                    grade = (placement.academic_class.grade or
                             (placement.student.family.grade if placement.student.family_id else None))
                    if grade is not None and placement.student_id not in student_grades:
                        student_grades[placement.student_id] = (grade.id, grade.name)
                # Students without active class placement still have a
                # family/cohort; keep them in the breakdown rather than lose them.
                for student in StudentProfile.objects.filter(id__in=member_ids).select_related('family__grade'):
                    if student.id not in student_grades and student.family_id and student.family.grade_id:
                        g = student.family.grade
                        student_grades[student.id] = (g.id, g.name)
                grade_members = defaultdict(list)
                for sid in member_ids:
                    grade_members[student_grades.get(sid, (None, 'Unassigned grade'))].append(sid)
                cohorts = [(gid, gname, sids) for (gid, gname), sids in
                           sorted(grade_members.items(), key=lambda kv: (kv[0][1].lower(), kv[0][0] or 0))]
            for grade_id, grade_name, ids in cohorts:
                n = len(ids)
                if not n:
                    continue
                unique_absent = (LEAPAttendance.objects.filter(
                    program_id=program.pk, day__in=valid_days,
                    status='absent', student_id__in=ids,
                ).values('student_id').distinct().count())
                present = max(0, n - unique_absent)
                ep_rows.append({
                    'scope': program.name, 'program_id': program.pk,
                    'type': program.program_type, 'grade': grade_name,
                    'grade_id': grade_id, 'present': present,
                    'absent': unique_absent, 'excused': 0,
                    'total_students': n,
                    'attendance': round(100 * present / n, 2),
                })
        output.append({'name': 'LEAP by EP / club / sport', 'rows': ep_rows})

    from family_attendance.models import AttendanceEntry
    if view_all or may(request.user, 'student_support'):
        family_rows = []
        families = Family.objects.filter(pk__in=current.values('family_id')).select_related('grade').order_by('grade__name','name')
        for family in families:
            ids = current.filter(family_id=family.pk).values('id')
            n = ids.count()
            absent = (AttendanceEntry.objects.filter(
                mode='family', status='absent', attendance_date__in=weekdays,
                student_id__in=ids).values('student_id').distinct().count())
            present = max(0,n-absent)
            family_rows.append({'scope':family.name,
                'type':family.grade.name if family.grade_id else '—',
                'present':present, 'absent':absent, 'excused':0,
                'total_students':n, 'attendance':round(100*present/n,2) if n else None})
        output.append({'name':'Residential attendance by family','rows':family_rows})

    # Academics: use dated class membership and unique StudentProfile IDs.
    if view_all or may(request.user, 'academics'):
        class_rows = []
        enrollments = ClassEnrollment.objects.filter(
            academic_class__academic_year=term.academic_year,
            student__status='ongoing', status='active')
        classes = AcademicClass.objects.filter(pk__in=enrollments.values('academic_class_id')).select_related(
            'level_combination__level','level_combination__combination').order_by('level_combination__level__name','level_combination__combination__name','section')
        for academic_class in classes:
            placed = enrollments.filter(academic_class_id=academic_class.pk)
            student_ids = placed.values('student_id').distinct()
            n = student_ids.count()
            absent = (AttendanceEntry.objects.filter(
                mode='class', status='absent', attendance_date__in=weekdays,
                academic_class_id=academic_class.pk, student_id__in=student_ids
            ).values('student_id').distinct().count())
            present = max(0,n-absent)
            class_rows.append({'scope':academic_class.name, 'type':'Academic class',
                'present':present,'absent':absent,'excused':0,
                'total_students':n,'attendance':round(100*present/n,2) if n else None})
        output.append({'name':'Academic attendance by class','rows':class_rows})
    return Response({'term':term.number, 'start':start.isoformat(),
                     'end':end.isoformat(), 'groups':output})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def attendance_details(request):
    # Authorized grade-based unique-student report with daily absence details.
    from collections import defaultdict
    from datetime import timedelta
    from registry.models import StudentProfile
    from family_attendance.models import AttendanceEntry
    from academics.models import ClassEnrollment

    mode = request.query_params.get('mode', '')
    if mode not in ('family', 'class'):
        return err('Invalid attendance mode.')
    if not may(request.user, 'student_support' if mode == 'family' else 'academics'):
        return err('Attendance details access denied.', 403)
    start = parse_date(str(request.query_params.get('start', '')))
    end = parse_date(str(request.query_params.get('end', '')))
    if not start or not end or end < start or (end - start).days > 370:
        return err('Invalid date range (maximum 370 days).')
    final = min(end, timezone.localdate())
    days = sum((start + timedelta(days=d)).weekday() < 5
               for d in range(max(0, (final - start).days + 1)))
    students = list(StudentProfile.objects.filter(status='ongoing')
                    .select_related('user', 'family__grade').order_by('id'))
    ids = {s.id for s in students}
    student_by_id = {s.id: s for s in students}
    # Use class placement from academic year of selected term whenever possible.
    term_id = request.query_params.get('term', '')
    term = Term.objects.filter(pk=term_id).first() if str(term_id).isdigit() else None
    assignments = ClassEnrollment.objects.filter(student_id__in=ids)
    if term:
        assignments = assignments.filter(academic_class__academic_year=term.academic_year)
    assignments = assignments.select_related('academic_class__level_combination__level',
        'academic_class__level_combination__combination').order_by('-enrolled_on', '-id')
    classes = {}
    for assignment in assignments:
        classes.setdefault(assignment.student_id, assignment.academic_class)

    def gender(s):
        g = (s.user.gender or '').strip().lower()
        return 'Girls' if g in ('female','f') else 'Boys' if g in ('male','m') else 'Unknown'

    def group_key(s, entry=None):
        if mode == 'family':
            return s.family.grade.name if s.family_id and s.family.grade_id else 'Unassigned grade'
        academic_class = (entry.academic_class if entry and entry.academic_class_id
                          else classes.get(s.id))
        return academic_class.level_combination.level.name if academic_class else 'Unassigned level'

    groups = defaultdict(lambda: {'all':set(), 'girls':set(), 'boys':set(),
                                  'unknown':set(), 'absent':set(), 'absent_girls':set(),
                                  'absent_boys':set(), 'absent_unknown':set(),
                                  'occurrences':0})
    for s in students:
        group = groups[group_key(s)]
        group['all'].add(s.id)
        group[gender(s).lower() if gender(s) != 'Unknown' else 'unknown'].add(s.id)

    entries = (AttendanceEntry.objects.filter(mode=mode, status='absent',
        attendance_date__gte=start, attendance_date__lte=final,
        student_id__in=ids).select_related('student__user', 'student__family__grade',
        'academic_class__level_combination__level').order_by('attendance_date','student_id','id'))
    records=[]
    seen=set()
    for entry in entries:
        if entry.attendance_date.weekday() > 4:
            continue
        key=(entry.student_id,entry.attendance_date)
        if key in seen:continue
        seen.add(key)
        s=student_by_id[entry.student_id]
        grade=group_key(s,entry)
        c=entry.academic_class if entry.academic_class_id else classes.get(s.id)
        raw_periods = entry.absent_periods if isinstance(entry.absent_periods, list) else []
        # The academic attendance form stores period numbers (e.g. [2, 4, 5]).
        # The React detail table expects labels (e.g. ['P2', 'P4', 'P5']).
        # Accept either representation for backwards compatibility.
        period_numbers = set()
        for period in raw_periods:
            if isinstance(period, bool):
                continue
            if isinstance(period, int) and 1 <= period <= 6:
                period_numbers.add(period)
            elif isinstance(period, str):
                normalized = period.strip().upper()
                if normalized in ('P1', 'P2', 'P3', 'P4', 'P5', 'P6'):
                    period_numbers.add(int(normalized[1:]))
                elif normalized in ('1', '2', '3', '4', '5', '6'):
                    period_numbers.add(int(normalized))
        periods = [f'P{number}' for number in sorted(period_numbers)]
        g=gender(s)
        bucket=groups[grade]
        bucket['absent'].add(s.id)
        bucket['absent_'+g.lower() if g!='Unknown' else 'absent_unknown'].add(s.id)
        bucket['occurrences']+=1
        records.append({'date':entry.attendance_date.isoformat(), 'student_id':s.id,
            'student':s.user.names, 'registration':s.user.reg_number or '',
            'gender':g, 'grade':grade, 'class':c.name if c else '—',
            'family':s.family.name if s.family_id else '—',
            'reason':entry.reason or '—', 'periods':periods})
    result=[]
    for grade,b in sorted(groups.items()):
        n=len(b['all'])
        result.append({'grade':grade, 'girls':len(b['girls']), 'boys':len(b['boys']),
          'unknown':len(b['unknown']), 'total':n,
          'absent_girls_unique':len(b['absent_girls']),
          'absent_boys_unique':len(b['absent_boys']),
          'absent_unknown_unique':len(b['absent_unknown']),
          'absent_unique':len(b['absent']), 'absences':b['occurrences'],
          'attendance':round(100*max(0,n-len(b['absent']))/n,2)
                       if n else None})
    total=len(students)
    expected=total
    unique=len({r['student_id'] for r in records})
    # ASYV_ATTENDANCE_ROSTER: list the WHOLE cohort (present and absent) so the
    # attendance popup can show every student, not only the absences. Purely
    # additive; the existing 'records' payload is unchanged.
    absence=defaultdict(lambda: {'dates':set(), 'periods':set()})
    for r in records:
        bucket=absence[r['student_id']]
        bucket['dates'].add(r['date'])
        bucket['periods'].update(r['periods'])
    roster=[]
    for s in students:
        info=absence.get(s.id)
        c=classes.get(s.id)
        roster.append({'student_id':s.id, 'student':s.user.names,
          'registration':s.user.reg_number or '', 'gender':gender(s),
          'grade':group_key(s), 'class':c.name if c else '—',
          'family':s.family.name if s.family_id else '—',
          'absent_days':len(info['dates']) if info else 0,
          'absent_periods':sorted(info['periods']) if info else [],
          'absent_dates':sorted(info['dates']) if info else [],
          'status':'Absent' if info else 'Present'})
    return Response({'mode':mode,'start':start.isoformat(),
      'end':final.isoformat() if final>=start else end.isoformat(),
      'days':days,'total_students':total,'expected':expected,
      'absences':len(records),'unique_absent':unique,
      'attendance':round(100*max(0,total-unique)/total,2)
                   if total else None,
      'grades':result,'records':records,'roster':roster})




# --- CRC Alumni dashboard additions ---
def _crc_alumni_read(user):
    return bool(user.is_superuser or has_program_oversight(user) or may(user, 'crc', write=False))


def _crc_alumni_write(user):
    return bool(user.is_superuser or has_program_oversight(user) or may(user, 'crc', write=True))


def _graduation_year(student):
    if student.exit_date:
        return student.exit_date.year
    cohort_end = student.family.grade.end_academic_year
    if cohort_end:
        return cohort_end.end_date.year
    completed = [e for e in student.class_enrollments.all() if e.status == 'completed' and e.academic_class.level_combination.level.name.upper() == 'S6']
    return max((e.exited_on or e.academic_class.academic_year.end_date).year for e in completed) if completed else None


def _label_from_education(history):
    if not history:
        return None
    ref = getattr(history, 'normalized_reference', None)
    if ref and getattr(ref, 'education_level_id', None):
        return ref.education_level.name
    return (history.education_level or '').strip() or 'Not specified'


def _country_from_education(history):
    if not history:
        return None
    ref = getattr(history, 'normalized_reference', None)
    if ref and getattr(ref, 'university_id', None) and getattr(ref.university, 'country_id', None):
        return ref.university.country.name
    return None


def _programs_from_educations(rows):
    found = set()
    for history in rows:
        ref = getattr(history, 'normalized_reference', None)
        value = ''
        if ref and getattr(ref, 'program_id', None):
            value = ref.program.name
        else:
            value = (history.program or '').strip()
        if value:
            found.add(value)
    return found


def _current_employment(rows):
    current = [row for row in rows if row.is_current and not row.end_date]
    if not current:
        return None
    latest = max(current, key=lambda row: (row.start_date or date.min, row.id))
    return latest if latest.employment_type in ('employed', 'self_employed', 'internship') else None


def _employment_label(history):
    if not history:
        return None
    mapping = {'employed': 'Employed', 'internship': 'Intern', 'self_employed': 'Self-employed', 'other': 'Other'}
    return mapping.get(history.employment_type, history.employment_type or 'Other')


def _employment_industry(history):
    if not history:
        return None
    ref = getattr(history, 'normalized_reference', None)
    if ref and getattr(ref, 'employer_id', None) and getattr(ref.employer, 'industry', ''):
        return ref.employer.industry.strip()
    value = (history.sector or '').strip()
    return value or 'Others / Not Specified'


def _employment_employer(history):
    if not history:
        return None
    if history.employment_type == 'self_employed':
        return 'Self-employed'
    ref = getattr(history, 'normalized_reference', None)
    if ref and getattr(ref, 'employer_id', None):
        return ref.employer.name
    value = (history.employer or '').strip()
    return value or ('Other' if history.employment_type == 'other' else None)


def _top_counts(counter, limit=None):
    rows = [{'label': key, 'count': value} for key, value in counter.items() if key]
    rows.sort(key=lambda row: (-row['count'], row['label']))
    return rows[:limit] if limit else rows


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def crc_alumni_dashboard(request):
    if not _crc_alumni_read(request.user):
        return err('Not authorized to view CRC alumni outcomes.', 403)
    from collections import Counter, defaultdict
    from academics.models import ClassEnrollment
    from registry.models import StudentProfile

    raw_years = str(request.query_params.get('years', '')).strip()
    selected_years = {int(part) for part in raw_years.split(',') if part.strip().isdigit()}
    gender_filter = canonical(request.query_params.get('gender', 'all') or 'all')
    if gender_filter not in ('all', 'male', 'female', 'unknown'):
        gender_filter = 'all'

    alumni = list(StudentProfile.objects.filter(status='graduated').exclude(user__life_status__iexact='died')
        .select_related('user', 'family__grade__end_academic_year')
        .prefetch_related(
            'further_education',
            'employment_history',
            'class_enrollments__academic_class__academic_year',
            'class_enrollments__academic_class__level_combination__level',
        )
        .order_by('id'))

    available_years = sorted({year for year in (_graduation_year(student) for student in alumni) if year})
    selected_grades = {int(part) for part in request.query_params.get('grades', '').split(',') if part.strip().isdigit()}
    available_grades = sorted({(student.family.grade_id, student.family.grade.name) for student in alumni}, key=lambda item: (item[1].casefold(), item[0]))
    filtered = []
    for student in alumni:
        year = _graduation_year(student)
        if selected_grades and student.family.grade_id not in selected_grades:
            continue
        if selected_years and year not in selected_years:
            continue
        raw_gender = canonical(getattr(student.user, 'gender', '') or 'unknown')
        normalized_gender = raw_gender if raw_gender in ('male', 'female') else 'unknown'
        if gender_filter != 'all' and normalized_gender != gender_filter:
            continue
        educations = list(student.further_education.all())
        employment_rows = list(student.employment_history.all())
        employment = _current_employment(employment_rows)
        latest_education = sorted(educations, key=lambda row: ((row.start_date or date.min), row.id), reverse=True)[0] if educations else None
        filtered.append({
            'student': student,
            'year': year,
            'gender': normalized_gender,
            'has_education': bool(educations),
            'has_employment': employment is not None,
            'employment': employment,
            'latest_education': latest_education,
            'study_programs': _programs_from_educations(educations),
        })

    total = len(filtered)
    employed = sum(item['has_employment'] for item in filtered)
    further_education = sum(item['has_education'] for item in filtered)

    by_year = defaultdict(list)
    employment_types = Counter()
    degree_levels = Counter()
    countries = Counter()
    areas = Counter()
    industries = Counter()
    employers = Counter()

    for item in filtered:
        by_year[item['year']].append(item)
        if item['employment']:
            employment_types[_employment_label(item['employment'])] += 1
            industries[_employment_industry(item['employment'])] += 1
            employer_label = _employment_employer(item['employment'])
            if employer_label:
                employers[employer_label] += 1
        if item['latest_education']:
            degree_levels[_label_from_education(item['latest_education'])] += 1
            country_label = _country_from_education(item['latest_education']) or 'Not recorded'
            if country_label:
                countries[country_label] += 1
        for program in item['study_programs']:
            areas[program] += 1

    trends = []
    for year in sorted(by_year, key=lambda y: (y is None, y or 0)):
        rows = by_year[year]
        year_total = len(rows)
        employment_only = sum(1 for item in rows if item['has_employment'] and not item['has_education'])
        education_only = sum(1 for item in rows if item['has_education'] and not item['has_employment'])
        both = sum(1 for item in rows if item['has_education'] and item['has_employment'])
        neither = sum(1 for item in rows if not item['has_education'] and not item['has_employment'])
        pct = lambda count: round(100 * count / year_total, 2) if year_total else 0
        trends.append({
            'year': year if year is not None else 'Unknown',
            'total': year_total,
            'employment_only': {'count': employment_only, 'percentage': pct(employment_only)},
            'further_education_only': {'count': education_only, 'percentage': pct(education_only)},
            'both': {'count': both, 'percentage': pct(both)},
            'neither': {'count': neither, 'percentage': pct(neither)},
        })

    total_employment = sum(employment_types.values()) or 1
    total_levels = sum(degree_levels.values()) or 1
    employment_dist = [{'label': row['label'], 'count': row['count'], 'percentage': round(100 * row['count'] / total_employment, 2)} for row in _top_counts(employment_types)]
    level_dist = [{'label': row['label'], 'count': row['count'], 'percentage': round(100 * row['count'] / total_levels, 2)} for row in _top_counts(degree_levels)]

    return Response({
        'available_years': available_years,
        'available_grades': [{'id': pk, 'name': name} for pk, name in available_grades],
        'summary': {
            'total_alumni': total,
            'unknown_graduation_year': sum(item['year'] is None for item in filtered),
            'employed': employed,
            'employed_percentage': round(100 * employed / total, 2) if total else 0,
            'further_education': further_education,
            'further_education_percentage': round(100 * further_education / total, 2) if total else 0,
        },
        'trends': trends,
        'distributions': {
            'employment_types': employment_dist,
            'degree_levels': level_dist,
            'countries': _top_counts(countries),
            'areas_of_study': _top_counts(areas),
            'industries': _top_counts(industries),
            'top_employers': _top_counts(employers, limit=10),
        },
        'permissions': {'can_edit_events': _crc_alumni_write(request.user)},
    })


@api_view(['GET', 'POST', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def crc_alumni_events(request):
    if request.method == 'GET':
        if not _crc_alumni_read(request.user):
            return err('Not authorized to view CRC alumni events.', 403)
        results = []
        for item in CRCAlumniEvent.objects.all():
            results.append({
                'id': item.id,
                'title': item.title,
                'event_date': item.event_date.isoformat(),
                'event_month': item.event_date.strftime('%B %Y'),
                'location': item.location,
                'description': item.description,
                'photo_url': request.build_absolute_uri(item.photo.url) if item.photo else None,
            })
        return Response({'results': results, 'can_edit': _crc_alumni_write(request.user)})

    if not _crc_alumni_write(request.user):
        return err('Not authorized to modify CRC alumni events.', 403)

    if request.method == 'POST':
        event_date = day_arg(request.data.get('event_date'))
        if not event_date:
            return err('Valid event date is required.')
        item = CRCAlumniEvent.objects.create(
            title=str(request.data.get('title', '')).strip(),
            event_date=event_date,
            location=str(request.data.get('location', '')).strip(),
            description=str(request.data.get('description', '')).strip(),
            photo=request.data.get('photo') or None,
            recorded_by=request.user,
        )
        if not item.title:
            item.delete()
            return err('Title is required.')
        return Response({'id': item.id, 'detail': 'Event created.'})

    item_id = request.data.get('id')
    if not str(item_id).isdigit():
        return err('A valid event id is required.')
    item = CRCAlumniEvent.objects.filter(pk=item_id).first()
    if not item:
        return err('Event not found.', 404)

    if request.method == 'DELETE':
        item.delete()
        return Response(status=204)

    event_date = day_arg(request.data.get('event_date'), default=item.event_date)
    if not event_date:
        return err('Valid event date is required.')
    title = str(request.data.get('title', item.title)).strip()
    if not title:
        return err('Title is required.')
    item.title = title
    item.event_date = event_date
    item.location = str(request.data.get('location', item.location)).strip()
    item.description = str(request.data.get('description', item.description)).strip()
    if request.data.get('clear_photo') in ('1', 'true', 'True', True):
        item.photo = None
    if request.data.get('photo'):
        item.photo = request.data.get('photo')
    item.save()
    return Response({'detail': 'Event updated.'})
