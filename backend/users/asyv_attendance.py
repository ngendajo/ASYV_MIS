"""Absence-only attendance, matching the unique-student dashboard KPI."""
from collections import defaultdict
from datetime import timedelta


def summarize(roster, absent):
    rows=[]
    for label, ids in sorted(roster.items()):
        n=len(ids); a=len(ids & absent.get(label,set()))
        if n: rows.append(dict(label=label,value=round(100*(n-a)/n,2),numerator=n-a,denominator=n,absent=a))
    all_ids=set().union(*roster.values()) if roster else set()
    all_absent=set().union(*(ids & absent.get(label,set()) for label,ids in roster.items())) if roster else set()
    n=len(all_ids); a=len(all_absent)
    return rows,dict(numerator=n-a,denominator=n,absent=a,value=round(100*(n-a)/n,2) if n else None)


def compute(key,start,end,filters,students,result,span,absence_details=False):
    from django.utils import timezone
    from registry.models import Family,EPProgram,StudentEPEnrollment,AcademicYear
    from academics.models import ClassEnrollment
    from family_attendance.models import AttendanceEntry
    from program_performance.models import LEAPAttendance
    from . import asyv_entities as entities
    entities.validate(key,filters)
    end=min(end,timezone.localdate())
    days=[start+timedelta(days=i) for i in range((end-start).days+1) if (start+timedelta(days=i)).weekday()<5]
    roster=defaultdict(set); missing=defaultdict(set)
    title={'attendance':'School attendance by academic level','family':'Family attendance by cohort','leap_attendance':'LEAP attendance by program type'}[key]
    note='Absence-only KPI: unique eligible current students minus unique students marked absent at least once in the selected Monday–Friday period. Zero absent means 100% with a nonempty roster. Excused marks are not counted as absent. Current rosters are used; historical membership changes and holidays are not reconstructed. This is not a daily or period-level attendance rate.'
    source='Current roster and absence records'
    if not days:
        return result(title,[],'%', 'No elapsed weekdays in the selected period; attendance is undefined.',source,span)
    # Current roster only: never project current memberships onto a previous academic year.
    year=AcademicYear.objects.filter(start_date__lte=timezone.localdate(),end_date__gte=timezone.localdate()).first()
    if not year or start<year.start_date or end>year.end_date:
        return result(title,[],'%', 'Historical attendance requires verified historical rosters; this current-roster KPI only supports dates inside the current academic year.',source,span)
    if key=='attendance':
        q=ClassEnrollment.objects.filter(student__in=students,status='active',academic_class__academic_year=year)
        for name,value in filters.items():
            q=q.filter(academic_class_id__in=entities.classes(value,start,end,name=='grade'))
        pairs=defaultdict(set)
        for sid,cid,label in q.values_list('student_id','academic_class_id','academic_class__level_combination__level__name'):
            label=label or 'Unknown'; roster[label].add(sid); pairs[(sid,cid)].add(label)
        for sid,cid in AttendanceEntry.objects.filter(mode='class',status='absent',attendance_date__in=days,student__in=students).values_list('student_id','academic_class_id').distinct():
            for label in pairs.get((sid,cid),()): missing[label].add(sid)
    elif key=='family':
        q=students
        if 'family' in filters: q=q.filter(family_id=entities.exact(Family.objects.all(),filters['family']))
        pairs={}
        for sid,fid,label in q.values_list('id','family_id','family__grade__name'):
            if fid is None: continue
            label=label or 'Unknown'; roster[label].add(sid); pairs[(sid,fid)]=label
        for sid,fid in AttendanceEntry.objects.filter(mode='family',status='absent',attendance_date__in=days,student__in=students).values_list('student_id','family_id').distinct():
            if (sid,fid) in pairs: missing[pairs[(sid,fid)]].add(sid)
    else:
        q=StudentEPEnrollment.objects.filter(student__in=students)
        if 'program' in filters: q=q.filter(program_id=entities.exact(EPProgram.objects.all(),filters['program']))
        pairs={}
        for sid,pid,label in q.values_list('student_id','program_id','program__program_type'):
            label=label or 'Unknown'; roster[label].add(sid); pairs[(sid,pid)]=label
        for sid,pid in LEAPAttendance.objects.filter(day__in=days,status='absent',student__in=students).values_list('student_id','program_id').distinct():
            if (sid,pid) in pairs: missing[pairs[(sid,pid)]].add(sid)
        note+=' Program types may overlap; overall rate deduplicates students across types.'
    if absence_details:
        ids=set().union(*(members & missing.get(label,set()) for label,members in roster.items())) if roster else set()
        names=list(students.filter(pk__in=ids).order_by('user__names','pk').values_list('user__names', flat=True))
        rows=[{'label':name,'value':1} for name in names]
        scope={'attendance':'School','family':'Family','leap_attendance':'LEAP'}[key]
        summary=f'{len(names)} distinct eligible students marked absent at least once in {scope} attendance.' if roster else 'No eligible roster; absence list cannot be established.'
        data=result(scope+' — absent students',rows,'student',note,source,span)
        data['message']=summary+' '+note
        data['narrative']={'summary':summary,'findings':[],'recommendations':[],'limitations':note}
        return data
    rows,total=summarize(roster,missing)
    data=result(title,rows,'%',note,source,span)
    if 'rows' in data: data['attendance_total']=total
    return data


def selftest():
    assert summarize({'A':{1,2,3}}, {})[1]['value']==100
    assert summarize({'A':{1,2,3}}, {'A':{1,9}})[1]['numerator']==2
    assert summarize({}, {})[1]['value'] is None
    assert summarize({'A':{1,2},'B':{2,3}}, {'A':{2},'B':{2}})[1]['denominator']==3
    assert summarize({'A':{1,2}}, {'A':{1,2}})[1]['value']==0
    print('5/5 absence-only calculation tests passed.')

if __name__=='__main__': selftest()
