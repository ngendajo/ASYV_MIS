"""Phase 3: bounded, aggregate-only analytics. No generated SQL or external AI calls."""
import logging
from datetime import timedelta
from django.db import DatabaseError, connection, transaction
from django.db.models import Count, Q, F
from django.db.models.functions import TruncMonth
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from registry.models import AcademicYear, Term, StudentProfile, StudentEPEnrollment, AlumniEmployment
from academics.models import ClassSubject, TopicProgress
from family_attendance.models import AttendanceEntry
from program_performance.models import OperationalEvent, DepartmentAction, LEAPAttendance
from lfhs_reports.models import WeeklyCRCItem
from .ai_demo import allowed_keys, AIExecutivePermission
from .ai_narrative import narrative
from . import asyv_academic_ai
from . import asyv_period
from . import asyv_entities
from . import asyv_natural
from . import asyv_combined
from . import asyv_math
from . import asyv_compare
from . import asyv_attendance

log = logging.getLogger(__name__)
PROMPTS = {
 'attendance': 'Compare recorded class attendance by academic level',
 'gender': 'Show student population by gender',
 'curriculum': 'Compare curriculum completion',
 'department': 'Compare departmental action completion',
 'clinic': 'Show monthly clinic activity',
 'leap': 'Show LEAP participation by program type',
 'alumni': 'Show alumni employment',
 'family': 'Compare recorded family attendance by cohort',
 'public_health': 'Show public health activity counts',
 'crc': 'Show CRC report items by category',
 'leap_attendance': 'Show recorded LEAP attendance by program type',
}

PROMPTS.update(asyv_academic_ai.PROMPTS)

def topics(user):
    keys = allowed_keys(user)
    if 'attendance' in keys: keys.add('crc')
    if 'clinic' in keys: keys.add('public_health')
    if 'leap' in keys: keys.update({'family', 'leap_attendance'})
    return keys | asyv_academic_ai.allowed(user, keys)

def current_students():
    return StudentProfile.objects.filter(status='ongoing').exclude(user__life_status__iexact='died')

def period():
    today = timezone.localdate()
    term = Term.objects.filter(start_date__lte=today,end_date__gte=today).select_related('academic_year').order_by('-start_date','pk').first()
    if term:
        return term.start_date, today, f'{term.academic_year.name}, Term {term.number}'
    return today-timedelta(days=29), today, 'Last 30 calendar days (no current term)'

def grouped(qs, field, distinct_field='pk'):
    return [{'label': str(x[field] or 'Unknown'), 'value': x['n']} for x in qs.order_by().values(field).annotate(n=Count(distinct_field,distinct=True)).order_by(field)]

def rates(qs, field, status='present'):
    return [{'label':str(x[field] or 'Unknown'),'value':round(100*x['yes']/x['n'],1),'numerator':x['yes'],'denominator':x['n']} for x in qs.order_by().values(field).annotate(n=Count('pk'),yes=Count('pk',filter=Q(status=status))).order_by(field) if x['n']]

def result(title, rows, unit, note, source, scope):
    if len(rows)>150:
        return {'mode':'live','message':'This report exceeds the 150-category display limit. No partial chart is shown.'}
    return {'mode':'live','title':title,'rows':rows,'unit':unit,'message':note if rows else 'No matching records were found. '+note,'source':source,'period':scope,'as_of':timezone.now().isoformat()}

def compute(key, requested_period=None, filters=None, absence_details=False):
    filters=filters or {}
    start,end,label=requested_period or period(); span=f'{label}: {start} to {end}'
    students=current_students()
    if key=='gender':
        return result('Current students by recorded gender',grouped(students,'user__gender'),'students','Counts ongoing students excluding deceased users. Unknown gender remains visible.','registry.StudentProfile / users.User','Current snapshot')
    if key in {'attendance','family','leap_attendance'}:
        return asyv_attendance.compute(key,start,end,filters,students,result,span,absence_details=absence_details)
    if key=='curriculum':
        year=AcademicYear.objects.filter(start_date__lte=end,end_date__gte=end).order_by('-start_date','pk').first()
        if not year: return result('Curriculum completion',[],'%','No current academic year.','academics.ClassSubject / TopicProgress','Current academic year')
        base=ClassSubject.objects.filter(academic_class__academic_year=year,academic_class__is_active=True,curriculum__isnull=False)
        level='academic_class__level_combination__level__name'
        totals=base.order_by().values(level).annotate(n=Count('curriculum__units__topics')).order_by(level)
        done=dict(TopicProgress.objects.filter(class_subject__in=base,status='completed',topic__unit__curriculum_id=F('class_subject__curriculum_id')).order_by().values_list('class_subject__'+level).annotate(n=Count('pk')))
        rows=[{'label':x[level],'value':round(100*done.get(x[level],0)/x['n'],1),'numerator':done.get(x[level],0),'denominator':x['n']} for x in totals if x['n']]
        return result('Curriculum topic completion by level',rows,'%','Completed class-topic pairs divided by all planned class-topic pairs; missing progress counts as incomplete. This is a topic-weighted measure.','academics.ClassSubject / CurriculumTopic / TopicProgress',year.name)
    if key=='department':
        q=DepartmentAction.objects.all()
        return result('Departmental action completion',rates(q,'department','completed'),'%','Completed actions divided by all recorded actions per department; this is not target attainment.','program_performance.DepartmentAction','All recorded actions')
    if key=='clinic':
        q=OperationalEvent.objects.filter(kind='clinic_visit',day__range=(start,end)).annotate(month=TruncMonth('day'))
        rows=grouped(q,'month'); rows=[dict(r,label=r['label'][:7]) for r in rows]
        return result('Recorded clinic visits by month',rows,'visits','Counts recorded visits, not unique patients. Months with no recorded visits are omitted.','program_performance.OperationalEvent',span)
    if key=='public_health':
        q=OperationalEvent.objects.filter(kind__in=['public_health_activity','life_skills','missed_meal','hygiene_inspection'],day__range=(start,end))
        return result('Recorded public health events',grouped(q,'kind'),'events','Counts event records, not unique students. Missing categories do not establish zero activity.','program_performance.OperationalEvent',span)
    if key=='leap':
        q=StudentEPEnrollment.objects.filter(student__in=students)
        return result('Current LEAP registrations by type',grouped(q,'status','student_id'),'students','Unique current students per type. A student may be counted in several types; do not sum as unique population.','registry.StudentEPEnrollment','Current snapshot')
    if key=='alumni':
        q=AlumniEmployment.objects.filter(student__status='graduated',is_current=True).exclude(student__user__life_status__iexact='died')
        return result('Recorded current alumni employment',grouped(q,'employment_type','student_id'),'alumni','Unique living alumni per recorded employment type; multiple types can overlap. Alumni without a current record are not classified as unemployed.','registry.AlumniEmployment','Current snapshot')
    if key=='crc':
        q=WeeklyCRCItem.objects.filter(is_deleted=False,report__week_start__lte=end,report__week_end__gte=start)
        return result('CRC report items by category',grouped(q,'section'),'items','Counts non-deleted report items in overlapping reporting weeks, not unique activities or students.','lfhs_reports.WeeklyCRCItem',span)
    raise ValueError('Unknown metric')

def _asyv_scope_titles(data):
    """Use the actual scope printed in period, never the default prompt period."""
    import re
    if not isinstance(data, dict):
        return data
    if isinstance(data.get('reports'), list):
        for report in data['reports']:
            _asyv_scope_titles(report)
    if isinstance(data.get('title'), str) and data.get('period'):
        data['title'] = re.sub(r'\s+for (?:the )?current (?:academic year|term|week|month)$', '', data['title'], flags=re.I)
    return data

# Phase 13.2: explicit absence-list questions, not implicit conversation memory.
def _absence_list_plan(text):
    import re
    base, spec = asyv_period.split(text)
    base = base.strip().rstrip('?.!')
    base = re.sub(r'\b(?:whom|who) (?:where|were) (?:these |the )?students who (?:where|were) absent\b', 'list absent students', base)
    aliases = r'(?:list|show|give me|identify) (?:the )?(?:names of )?(?:absent students|students who were absent)|who (?:was|were) absent|which students (?:were|are) absent'
    m = re.fullmatch(r'(?:'+aliases+r')(?: (?:in|from|for) (school|class|family|student life|leap))?', base)
    if not m: return None
    key = {'family':'family','student life':'family','leap':'leap_attendance'}.get(m[1], 'attendance')
    return key, spec

class AILiveView(APIView):
    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['X-ASYV-AI-Version'] = 'asyv-ai-13.2'
        response['Cache-Control'] = 'no-store'
        if isinstance(getattr(response, 'data', None), dict):
            _asyv_scope_titles(response.data)
            response.data['engine_version'] = 'asyv-ai-13.2'
        # Phase 19C evidence reasoning
        if 200 <= response.status_code < 300 and request.method == "POST":
            from .asyv_evidence import enrich
            enrich(getattr(response, "data", None))
        # Phase 20 performance alerts
        if 200 <= response.status_code < 300 and request.method == "POST":
            from .asyv_alerts import apply
            apply(getattr(response, "data", None))
        return response
    permission_classes=[AIExecutivePermission]
    def get(self,request):
        return Response({'enabled':True,'mode':'live','topics':sorted(topics(request.user)), 'prompts':[{'key':k,'question':v} for k,v in PROMPTS.items() if k in topics(request.user)]})
    def post(self,request):
        question=request.data.get('question')
        if not isinstance(question,str) or not question.strip() or len(question)>1000:
            return Response({'detail':'Enter a question of 1–1000 characters.'},status=400)
        # Strict matching: unsupported filters, date ranges and questions never silently ignored.
        normalize=lambda s:' '.join(s.casefold().strip().rstrip('?.!').split())
        text = normalize(question)
        output = request.data.get('output', 'all')
        if output not in ('all','text','chart','table'):
            return Response({'detail':'Invalid output format.'},status=400)

        # Clinic distinct student analytics
        from . import asyv_clinic_students
        clinic_plan = asyv_clinic_students.plan(text, request.data.get('conversation_context'))
        if clinic_plan:
            from program_performance.views import may
            if 'clinic' not in topics(request.user) or not may(request.user,'clinic'):
                return Response({'detail':'Clinic analytics are outside your authorized scope.'},status=403)
            # The existing operational events GET endpoint requires write=True
            # even for reading named clinic records. Do not broaden that policy.
            if clinic_plan[0]=='list' and not may(request.user,'clinic',write=True):
                return Response({'detail':'Named clinic records require existing clinical record access. Aggregate counts are available.'},status=403)
            try:
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute('SET TRANSACTION READ ONLY')
                        cursor.execute("SET LOCAL statement_timeout = '8000ms'")
                    data = asyv_clinic_students.report(clinic_plan)
                return Response(data)
            except ValueError as exc:
                return Response({'mode':'live','message':str(exc)},status=400)
            except DatabaseError:
                return Response({'detail':'Clinic analytics unavailable. Check server records.'},status=503)

        # Phase 21.4.5 report customization
        from . import asyv_report_context, asyv_student_directory, asyv_field_projection
        text = asyv_report_context.rewrite(text, request.data.get('conversation_context'), asyv_student_directory, asyv_field_projection)
        # Phase 21.4.6 directory operations
        from . import asyv_directory_ops
        directory_command = asyv_directory_ops.parse_command(text)
        directory_context = request.data.get('conversation_context')
        if directory_command:
            if not isinstance(directory_context, dict) or directory_context.get('scope') != 'custom_directory' or directory_context.get('entity') not in ('students','staff','teachers'):
                return Response({'mode':'live','message':'Open a student, staff or teacher directory first.'})
            previous = directory_context.get('question')
            if not isinstance(previous,str) or len(previous)>1000:
                return Response({'mode':'live','message':'Please repeat the original directory question.'})
            entity = directory_context['entity']
            valid = asyv_student_directory.plan(previous) if entity == 'students' else asyv_field_projection.parse(previous,entity)
            if not valid:
                return Response({'mode':'live','message':'Please repeat the original directory question.'})
            text = previous


        # Current student directory (executive only)
        from . import asyv_student_directory
        student_directory_plan = asyv_student_directory.plan(text)
        if student_directory_plan:
            from registry.position_dashboards import has_program_oversight
            if not (request.user.is_authenticated and request.user.is_active and (request.user.is_superuser or has_program_oversight(request.user))):
                return Response({'detail':'This directory is outside your authorized scope.'},status=403)
            try:
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute('SET TRANSACTION READ ONLY')
                        cursor.execute("SET LOCAL statement_timeout = '8000ms'")
                    data = asyv_student_directory.report(student_directory_plan)
                    data = asyv_report_context.attach(data,text,'students')
                    if directory_command:
                        data = asyv_directory_ops.transform(data,directory_command)
                return Response(data)
            except (DatabaseError, ValueError):
                return Response({'detail':'Student directory unavailable. Check server records.'},status=503)


        # Phase 18.9 LEAP intelligence
        from . import asyv_leap_ai
        leap_plan = asyv_leap_ai.plan(text, request.data.get('conversation_context'))
        if leap_plan and 'leap' in topics(request.user):
            try:
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute('SET TRANSACTION READ ONLY')
                        cursor.execute("SET LOCAL statement_timeout = '8000ms'")
                    leap_plan = asyv_leap_ai.resolve_candidate(leap_plan)
                    if leap_plan:
                        data = asyv_leap_ai.report(leap_plan,result)
                        data = asyv_leap_ai.attach_program_context(data,leap_plan)
                if leap_plan:
                    data.setdefault('output',output)
                    return Response(data)
            except (DatabaseError, ValueError):
                return Response({'detail':'LEAP analytics unavailable. Check server records.'},status=503)
        elif leap_plan and leap_plan[0] != 'named_candidate':
            return Response({'detail':'This topic is outside your authorized analytics scope.'},status=403)


        # Phase 18.8 library intelligence
        from . import asyv_library_ai
        library_plan = asyv_library_ai.plan(text)
        if library_plan:
            # Use the existing school analytics permission, never client-supplied roles.
            if 'curriculum' not in topics(request.user):
                return Response({'detail':'This topic is outside your authorized analytics scope.'},status=403)
            try:
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute('SET TRANSACTION READ ONLY')
                        cursor.execute("SET LOCAL statement_timeout = '8000ms'")
                    data = asyv_library_ai.report(library_plan,result)
                data['output'] = 'table' if library_plan in ('overdue_list','overdue_students') else output
                return Response(data)
            except (DatabaseError, ValueError):
                return Response({'detail':'Library analytics unavailable. Check the library records and server configuration.'},status=503)


        # Phase 18.5 alumni education
        from . import asyv_alumni_education
        education_plan = asyv_alumni_education.plan(text)
        if education_plan:
            if 'alumni' not in topics(request.user):
                return Response({'detail':'This topic is outside your authorized analytics scope.'},status=403)
            try:
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute('SET TRANSACTION READ ONLY')
                        cursor.execute("SET LOCAL statement_timeout = '8000ms'")
                    data = asyv_alumni_education.report(education_plan,result)
                data['output'] = 'table' if education_plan[0]=='list' else output
                return Response(data)
            except DatabaseError:
                log.warning('Alumni education analytics database query failed',exc_info=True)
                return Response({'detail':'Alumni education analytics unavailable. Check database migrations and server logs.'},status=503)

        # Phase 17 bounded topic context
        from . import asyv_topic_context
        text = asyv_topic_context.rewrite(text, request.data.get('conversation_context'))
        # Phase 15 academic relational planner
        from . import asyv_relational
        relational_operation = asyv_relational.plan(text, request.data.get('conversation_context'))
        if relational_operation is not None:
            if not asyv_relational.allowed(request.user):
                return Response({'detail':'This topic is outside your authorized academic scope.'},status=403)
            try:
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute('SET TRANSACTION READ ONLY')
                        cursor.execute("SET LOCAL statement_timeout = '8000ms'")
                    data = asyv_relational.report(relational_operation)
                    # Phase 18.1 totals and names
                    if data.get("structured_table") and relational_operation[0]=="homeroom_counts":
                        data["conversation_context"]={"scope":"homeroom_population"}
                return Response(data)
            except ValueError as exc:
                return Response({'mode':'live','message':str(exc)})
            except DatabaseError:
                log.warning('ASYV academic relational query failed')
                return Response({'detail':'Academic directory unavailable.'},status=503)
        # ASYV family Mama directory V1
        from . import asyv_family_directory
        if (family_operation := asyv_family_directory.plan(text)):
            if not asyv_family_directory.allowed(request.user, topics(request.user)):
                return Response({'detail':'This topic is outside your authorized analytics scope.'},status=403)
            try:
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute('SET TRANSACTION READ ONLY')
                        cursor.execute("SET LOCAL statement_timeout = '8000ms'")
                    data = asyv_family_directory.report(family_operation)
                    if family_operation in ('current_names','current_count','current_directory','current_students'):
                        data = asyv_topic_context.attach(data, 'families')
                    if family_operation=='current_directory' and data.get('structured_table'):
                        data['conversation_context']={'scope':'family_population'}
                return Response(data)
            except DatabaseError:
                log.warning('ASYV family directory query failed')
                return Response({'detail':'Family directory unavailable.'},status=503)
        # ASYV staff population snapshot V1
        from . import asyv_staff_population
        staff_kind = asyv_staff_population.plan(text)
        if staff_kind:
            from registry.position_dashboards import has_program_oversight
            if not topics(request.user) or not has_program_oversight(request.user):
                return Response({'detail':'This topic is outside your authorized analytics scope.'},status=403)
            try:
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute('SET TRANSACTION READ ONLY')
                        cursor.execute("SET LOCAL statement_timeout = '8000ms'")
                    data = asyv_staff_population.report(staff_kind, result)
                    if staff_kind.startswith(('fields:staff:','fields:teachers:')):
                        data = asyv_report_context.attach(data,text,staff_kind.split(':')[1])
                        if directory_command:
                            data = asyv_directory_ops.transform(data,directory_command)
                    if staff_kind in ('total','department','position','gender'):
                        data = asyv_topic_context.attach(data, 'staff')
                data['output'] = output
                return Response(data)
            except DatabaseError:
                return Response({'detail':'Staff analytics unavailable. Check database and server logs.'},status=503)
        # Phase 13.2: list requests use the same roster and authorization as attendance statistics.
        absence_plan = _absence_list_plan(text)
        if absence_plan is not None:
            key, spec = absence_plan
            if key not in topics(request.user):
                return Response({'detail':'This topic is outside your authorized analytics scope.'},status=403)
            if not spec:
                return Response({'mode':'live','message':'Specify an attendance period, such as last week. For a different area, explicitly specify family or LEAP.'})
            try:
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute('SET TRANSACTION READ ONLY')
                        cursor.execute("SET LOCAL statement_timeout = '8000ms'")
                    data = compute(key, asyv_period.resolve(spec), {}, absence_details=True)
                    data['output'] = 'table'
                return Response(data)
            except ValueError as exc:
                return Response({'mode':'live','message':str(exc)})
            except DatabaseError:
                log.warning('ASYV absence list query failed')
                return Response({'detail':'Absence list unavailable.'},status=503)
        try:
            comparison = asyv_compare.plan(text, asyv_period.split, asyv_period.DATED, PROMPTS, topics(request.user))
            if comparison is not None:
                return Response(asyv_compare.run(*comparison, output, asyv_period.resolve,
                    asyv_academic_ai, compute, narrative, connection, transaction))
        except PermissionError as exc:
            return Response({'detail':str(exc)}, status=403)
        except ValueError as exc:
            return Response({'mode':'live','message':str(exc)})
        except DatabaseError:
            log.warning('ASYV comparison query failed')
            return Response({'detail':'Historical comparison unavailable.'},status=503)
        try:
            combined = asyv_combined.plan(text, asyv_period.split, asyv_period.DATED, topics(request.user))
            if combined is not None:
                return Response(asyv_combined.run(*combined, output, asyv_period.resolve, asyv_period.DATED,
                    asyv_academic_ai, compute, narrative, connection, transaction, DatabaseError))
        except PermissionError as exc:
            return Response({'detail':str(exc)}, status=403)
        except ValueError as exc:
            return Response({'mode':'live','message':str(exc)})
        for prefix in ('summarize ', 'summary of ', 'recommendations for ', 'recommendations on ', 'explain ', 'executive summary of '):
            if text.startswith(prefix):
                text=text[len(prefix):]
                output='text'
                break
        try:
            text = asyv_natural.rewrite(text, PROMPTS)
            text, filters = asyv_entities.parse(text)
        except ValueError as exc:
            return Response({'mode':'live','message':str(exc)})
        key=next((k for k,v in PROMPTS.items() if normalize(v)==text),None)
        dated_key, spec = asyv_period.match(text, PROMPTS)
        if spec and key is None:
            if dated_key is None:
                return Response({'mode':'live','message':'The reporting period was recognized. Select an approved report and replace its date phrase; other custom filters are not yet supported.'})
            key=dated_key
        if key is None and filters:
            return Response({"mode":"live","message":"Use an approved report question followed by semicolon filters. No report executed."})
        # Phase 21 approved aliases
        if key is None:
            from .asyv_learning import resolve
            key = resolve(text, PROMPTS, question, filters, spec)
        if key is None:
            from .asyv_intent import route
            return Response(route(text, topics(request.user), PROMPTS))
        if key not in topics(request.user):
            return Response({'detail':'This topic is outside your authorized analytics scope.'},status=403)
        try:
            # Separate read-only transaction for aggregate queries; no user-provided SQL.
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute('SET TRANSACTION READ ONLY')
                    cursor.execute("SET LOCAL statement_timeout = '8000ms'")
                requested_period=None
                if spec and key in asyv_period.DATED:
                    try:
                        requested_period=asyv_period.resolve(spec)
                    except ValueError as exc:
                        return Response({'mode':'live','message':str(exc)})
                elif spec and dated_key and text != normalize(PROMPTS[key]):
                    return Response({'mode':'live','message':'Custom dates are not supported for this snapshot or project report.'})
                try:
                    asyv_entities.validate(key, filters)
                    data=asyv_academic_ai.compute(key, requested_period, filters) if key in asyv_academic_ai.PROMPTS else compute(key, requested_period, filters)
                except ValueError as exc:
                    return Response({'mode':'live','message':str(exc)})
                if filters and 'title' in data:
                    data['period'] += ' | ' + asyv_entities.label(filters)
            if "title" in data:
                if key not in asyv_academic_ai.PROMPTS:
                    data["narrative"] = narrative(key, data)
                data["output"] = output
            return Response(asyv_math.enrich(data))
        except DatabaseError:
            log.warning('ASYV AI analytics database query failed for metric %s',key)
            return Response({'detail':'Live analytics unavailable. Check database migrations and server logs.'},status=503)
