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

def topics(user):
    keys = allowed_keys(user)
    if 'attendance' in keys: keys.add('crc')
    if 'clinic' in keys: keys.add('public_health')
    if 'leap' in keys: keys.update({'family', 'leap_attendance'})
    return keys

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

def compute(key):
    start,end,label=period(); span=f'{label}: {start} to {end}'
    students=current_students()
    if key=='gender':
        return result('Current students by recorded gender',grouped(students,'user__gender'),'students','Counts ongoing students excluding deceased users. Unknown gender remains visible.','registry.StudentProfile / users.User','Current snapshot')
    if key in {'attendance','family'}:
        mode='class' if key=='attendance' else 'family'
        field='academic_class__level_combination__level__name' if mode=='class' else 'family__grade__name'
        q=AttendanceEntry.objects.filter(mode=mode,attendance_date__range=(start,end),student__in=students,attendance_date__week_day__in=[2,3,4,5,6])
        return result(PROMPTS[key],rates(q,field),'%','Present records divided by all recorded student-days (including excused), Monday–Friday. Unrecorded days are excluded. This is not period-level attendance or the executive dashboard absence-based KPI.','family_attendance.AttendanceEntry',span)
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
    if key=='leap_attendance':
        q=LEAPAttendance.objects.filter(day__range=(start,end),student__in=students,day__week_day__in=[2,3,4,5,6])
        return result('Recorded LEAP attendance by program type',rates(q,'program__program_type'),'%','Present entries divided by recorded entries including excused; historical entries within the period may include changed registrations.','program_performance.LEAPAttendance',span)
    if key=='alumni':
        q=AlumniEmployment.objects.filter(student__status='graduated',is_current=True).exclude(student__user__life_status__iexact='died')
        return result('Recorded current alumni employment',grouped(q,'employment_type','student_id'),'alumni','Unique living alumni per recorded employment type; multiple types can overlap. Alumni without a current record are not classified as unemployed.','registry.AlumniEmployment','Current snapshot')
    if key=='crc':
        q=WeeklyCRCItem.objects.filter(is_deleted=False,report__week_start__lte=end,report__week_end__gte=start)
        return result('CRC report items by category',grouped(q,'section'),'items','Counts non-deleted report items in overlapping reporting weeks, not unique activities or students.','lfhs_reports.WeeklyCRCItem',span)
    raise ValueError('Unknown metric')

class AILiveView(APIView):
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
        for prefix in ('summarize ', 'summary of ', 'recommendations for ', 'recommendations on ', 'explain ', 'executive summary of '):
            if text.startswith(prefix):
                text=text[len(prefix):]
                output='text'
                break
        key=next((k for k,v in PROMPTS.items() if normalize(v)==text),None)
        if key is None:
            return Response({'mode':'live','message':'Select an approved question. You can prefix it with summarize, explain, or recommendations for. Custom filters and unrestricted questions are not yet supported.'})
        if key not in topics(request.user):
            return Response({'detail':'This topic is outside your authorized analytics scope.'},status=403)
        try:
            # Separate read-only transaction for aggregate queries; no user-provided SQL.
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute('SET TRANSACTION READ ONLY')
                    cursor.execute("SET LOCAL statement_timeout = '8000ms'")
                data=compute(key)
            if "title" in data:
                data["narrative"] = narrative(key, data)
                data["output"] = output
            return Response(data)
        except DatabaseError:
            log.warning('ASYV AI analytics database query failed for metric %s',key)
            return Response({'detail':'Live analytics unavailable. Check database migrations and server logs.'},status=503)
