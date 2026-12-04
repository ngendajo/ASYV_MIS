"""Scoped Family Mother workspace. No global directory or attendance grants."""
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from registry.models import Family, StudentProfile, AcademicYear, StaffAssignment, eligible_family_mama
from academics.models import ClassEnrollment, ClassSubject, ClassSubSubject, TeachingAssignment, SubSubjectAssignment
from lfhs_reports.models import HomeroomAssignment
from family_attendance.models import AttendanceEntry
from family_attendance.views import roster


def assignments(user):
    if not user.is_authenticated or not user.is_active or getattr(user,'must_change_password',False) or str(user.life_status).casefold() == 'died':
        return StaffAssignment.objects.none()
    q=StaffAssignment.objects.filter(user=user).filter(Q(position__name__iexact='Mama') | Q(position__name__iexact='Family Mother'))
    if not any(eligible_family_mama(a) for a in q.select_related('user','position','department')):
        return q.none()
    return q


def owned(user):
    # Historical visibility is limited to the family links still in the registry.
    return Family.objects.filter(mama__in=assignments(user)).select_related('grade', 'mama__user', 'mama__position', 'mama__department')


def current_year(day):
    years = list(AcademicYear.objects.filter(start_date__lte=day,end_date__gte=day)[:2])
    return years[0] if len(years)==1 else None


def current_members(family):
    return family.students.filter(status='ongoing').exclude(user__life_status__iexact='died')


def can_write(family):
    return family.is_active and eligible_family_mama(family.mama) and current_members(family).exists()


def deny():
    return Response({'detail':'This family or student is not available in your assigned workspace.'},status=403)


def name_record(s):
    return {'id':s.pk,'name':s.user.names,'reg_number':s.user.reg_number or '', 'gender':s.user.gender or '', 'phone':mama_phone(s.user) if s.status=='graduated' else '', 'status':s.status}


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dashboard(request):
    if not assignments(request.user).exists(): return deny()
    day=timezone.localdate(); year=current_year(day)
    results=[]
    for f in owned(request.user).order_by('grade__name','name'):
        n=current_members(f).count()
        results.append({'id':f.pk,'name':f.name,'grade':f.grade.name,'current_students':n,'alumni':mama_alumni(f).count(),'can_record':bool(year and can_write(f)), 'appointment_start':f.mama.start_date.isoformat() if f.mama.start_date else None, 'attendance_from':max(year.start_date,f.mama.start_date or day).isoformat() if year else day.isoformat()})
    return Response({'date':day.isoformat(),'academic_year':year.name if year else None,'families':results,'calendar':mama_calendar(year,day)})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def members(request, family_id):
    f=owned(request.user).filter(pk=family_id).first()
    if not f:return deny()
    scope=request.query_params.get('scope','current')
    if scope not in ('current','alumni'):return Response({'detail':'Invalid member category.'},status=400)
    q=current_members(f) if scope=='current' else mama_alumni(f)
    search=request.query_params.get('search','').strip()[:100]
    if search:q=q.filter(Q(user__names__icontains=search)|Q(user__reg_number__icontains=search))
    try: offset=max(0,int(request.query_params.get('offset',0)))
    except ValueError:return Response({'detail':'Invalid offset.'},status=400)
    q=q.select_related('user').order_by('user__names','pk'); count=q.count()
    return Response({'count':count,'results':mama_member_academics(list(q[offset:offset+30]),scope)})


def overlapping(q,start,end):
    return q.filter(start_date__lte=end).filter(Q(end_date__isnull=True)|Q(end_date__gte=start))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def student(request, family_id, student_id):
    f=owned(request.user).filter(pk=family_id).first()
    if not f:return deny()
    s=f.students.filter(pk=student_id,status__in=['ongoing','graduated']).select_related('user').first()
    if not s:return deny()
    day=timezone.localdate(); placements=[]
    for p in ClassEnrollment.objects.filter(student=s,enrolled_on__lte=day).select_related('academic_class__academic_year','academic_class__level_combination__level','academic_class__level_combination__combination').order_by('-enrolled_on'):
        c=p.academic_class; start=p.enrolled_on; end=min(p.exited_on or day,c.academic_year.end_date,s.exit_date or day,day)
        if end<start:continue
        subjects=[]
        for cs in ClassSubject.objects.filter(academic_class=c).select_related('subject').order_by('subject__name'):
            ts=overlapping(TeachingAssignment.objects.filter(class_subject=cs).select_related('teacher'),start,end)
            subs=[]
            for sub in ClassSubSubject.objects.filter(class_subject=cs).select_related('sub_subject'):
                st=overlapping(SubSubjectAssignment.objects.filter(class_sub_subject=sub).select_related('teacher'),start,end)
                subs.append({'name':sub.sub_subject.name,'teachers':[mama_teacher_contact(t) for t in st]})
            subjects.append({'name':cs.subject.name,'teachers':[mama_teacher_contact(t) for t in ts],'subsubjects':subs})
        hs=overlapping(HomeroomAssignment.objects.filter(academic_class=c).select_related('teacher'),start,end)
        placements.append({'class_name':c.name,'level':c.level_combination.level.name,'year':c.academic_year.name,'status':p.status,'current':bool(s.status=='ongoing' and p.status=='active' and c.is_active and c.academic_year.start_date<=day<=c.academic_year.end_date),'from':start.isoformat(),'to':end.isoformat(),'subjects':subjects,'homeroom':[mama_teacher_contact(t) for t in hs]})
    if s.status=='graduated':
        for placement in placements:
            placement.pop('homeroom',None)
            for subject in placement['subjects']:
                subject.pop('teachers',None)
                for sub in subject['subsubjects']:
                    sub.pop('teachers',None)
    return Response({**name_record(s),'family':f.name,'grade':f.grade.name,'placements':placements,**mama_outcomes(s)})


@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def attendance(request,family_id):
    today=timezone.localdate(); year=current_year(today)
    raw_day=request.data.get('date') if request.method=='POST' else request.query_params.get('date',today.isoformat())
    try:
        day=date.fromisoformat(raw_day)
    except (TypeError,ValueError):return Response({'detail':'Invalid attendance date.'},status=400)
    if not year:return Response({'detail':'No unique current academic year.'},status=400)
    with transaction.atomic():
        f=owned(request.user).filter(pk=family_id).first()
        if not f:return deny()
        if request.method=='POST':
            Family.objects.select_for_update().get(pk=f.pk)
            f=owned(request.user).filter(pk=family_id).first()
            if not f:return deny()
            StaffAssignment.objects.select_for_update().get(pk=f.mama_id)
            f=owned(request.user).filter(pk=family_id).first()
        if not f or not can_write(f):return deny()
        if not mama_date_allowed(day,today,year,f.mama):return Response({'detail':'Date outside permitted current-year assignment.'},status=403)
        if not Term.objects.filter(academic_year=year,start_date__lte=day,end_date__gte=day).exists() and day!=today:return Response({'detail':'Date outside registered academic terms.'},status=400)
        students=roster('family',f,day,year)
        ids={s.pk for s in students}
        entries=AttendanceEntry.objects.filter(mode='family',attendance_date=day,student_id__in=ids)
        if request.method=='POST':
            if request.data.get('date')!=day.isoformat():return Response({'detail':'Date changed; reload attendance.'},status=409)
            raw=request.data.get('entries'); clean={}
            if not isinstance(raw,list) or len(raw)>500:return Response({'detail':'Invalid attendance entries.'},status=400)
            for item in raw:
                try:
                    sid=int(item['student']); status=item['status']; reason=item.get('reason','').strip()
                    if sid not in ids or sid in clean or status not in ('absent','clear') or len(reason)>2000 or (status=='absent' and not reason):raise ValueError
                except (TypeError,ValueError,AttributeError,KeyError):return Response({'detail':'Invalid student, status or absence reason.'},status=400)
                clean[sid]=(status,reason)
            # ASYV_MAMA_PARTIAL_V1: only explicit edits; untouched absences remain intact.
            if not clean:return Response({'detail':'Select at least one student or clear an existing absence.'},status=400)
            existing={e.student_id:e for e in entries.filter(student_id__in=clean).select_for_update()}
            if any(e.family_id!=f.pk for e in existing.values()):return Response({'detail':'Conflicting family attendance exists; contact Student Life.'},status=409)
            for sid,(status,reason) in clean.items():
                e=existing.get(sid)
                if status=='clear':
                    if e and e.status=='absent':e.delete()
                elif e:
                    e.status='absent';e.reason=reason;e.updated_by=request.user;e.save(update_fields=['status','reason','updated_by','updated_at'])
                else:AttendanceEntry.objects.create(mode='family',attendance_date=day,student_id=sid,family=f,status='absent',reason=reason,recorded_by=request.user)
        absences={e.student_id:e for e in AttendanceEntry.objects.filter(mode='family',attendance_date=day,family=f,student_id__in=ids,status='absent')}
        return Response({'date':day.isoformat(),'expected':len(ids),'absent':len(absences),'present':len(ids)-len(absences),'attendance_percent':round(100*(len(ids)-len(absences))/len(ids),2) if ids else None,'students':[{**name_record(s),'absent':s.pk in absences,'reason':absences[s.pk].reason if s.pk in absences else ''} for s in students]})

# ASYV_MAMA_REPORTS_V1
from datetime import timedelta
from registry.models import Term


def mama_summary_totals(rows):
    expected=sum(r['expected'] for r in rows)
    absent=sum(r['absent'] for r in rows)
    return {'expected':expected,'absent':absent,'present':expected-absent,
            'attendance_percent':round(100*(expected-absent)/expected,2) if expected else None}


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def attendance_reports(request,family_id):
    f=owned(request.user).filter(pk=family_id).first()
    if not f or not can_write(f):return deny()
    today=timezone.localdate(); year=current_year(today)
    if not year:return Response({'detail':'No unique current academic year.'},status=400)
    terms=list(Term.objects.filter(academic_year=year,start_date__lte=today,end_date__gte=today)[:2])
    if len(terms)!=1:return Response({'detail':'No unique current academic term.'},status=400)
    term=terms[0]
    period=request.query_params.get('period','week')
    if period not in ('week','last_week','term'):return Response({'detail':'Invalid reporting period.'},status=400)
    monday=today-timedelta(days=today.weekday())
    start,end=term.start_date,min(term.end_date,today)
    if period=='week':start=max(start,monday)
    elif period=='last_week':start=max(start,monday-timedelta(days=7));end=min(end,monday-timedelta(days=1))
    if f.mama.start_date:start=max(start,f.mama.start_date)
    if start>end:return Response({'detail':'No eligible dates in this period of the current term.'},status=400)
    if (end-start).days>200:return Response({'detail':'Reporting period exceeds 201 days.'},status=400)
    # Only use the existing family roster and absence records. No attendance writes.
    absences={}
    for day,sid in AttendanceEntry.objects.filter(mode='family',family=f,status='absent',attendance_date__range=(start,end)).values_list('attendance_date','student_id'):
        absences.setdefault(day,set()).add(sid)
    daily=[]; members={}; unmatched=0; day=start
    while day<=end:
        students=roster('family',f,day,year)
        ids={s.pk for s in students}; recorded=absences.get(day,set()); missing=recorded & ids
        unmatched+=len(recorded-ids)
        daily.append({'date':day.isoformat(),'expected':len(ids),'absent':len(missing),'present':len(ids)-len(missing),'attendance_percent':round(100*(len(ids)-len(missing))/len(ids),2) if ids else None})
        for s in students:
            if s.pk in missing:
                item=members.setdefault(s.pk,{'name':s.user.names,'reg_number':s.user.reg_number or '', 'absent_days':0})
                item['absent_days']+=1
        day+=timedelta(days=1)
    # Recheck the scope before returning identifiable records.
    check=owned(request.user).filter(pk=family_id,mama_id=f.mama_id).first()
    if not check or not can_write(check):return deny()
    return Response({'family':f.name,'term':term.get_number_display(),'start':start.isoformat(),'end':end.isoformat(),'totals':mama_summary_totals(daily),'days':daily,'students':sorted(members.values(),key=lambda x:(-x['absent_days'],x['name'].casefold())), 'unmatched_absences':unmatched,'method':'Calendar days including weekends; current active enrollment roster filtered by enrollment start date. No recorded absence is treated as present for an eligible roster. Historical roster changes and holidays are not reconstructed. Totals are student-days, not distinct students.'})

# ASYV_MAMA_DATE_WEEK_V1
from datetime import date, timedelta
from registry.models import Term


def mama_date_allowed(day, today, year, assignment):
    # Current family link only. Never infer a missing appointment start for backdating.
    return bool(year and year.start_date <= day <= min(today, year.end_date)
                and (day == today or (assignment.start_date and assignment.start_date <= day))
                and (not assignment.end_date or day <= assignment.end_date))


def mama_calendar(year, today):
    if not year:return []
    result=[]
    for term in Term.objects.filter(academic_year=year).order_by('number'):
        start=term.start_date; monday=start-timedelta(days=start.weekday()); weeks=[]; n=1
        while monday<=min(term.end_date,today):
            first=max(start,monday); last=min(term.end_date,today,monday+timedelta(days=6))
            if first<=last:
                weeks.append({'number':n,'days':[(first+timedelta(days=i)).isoformat() for i in range((last-first).days+1)]})
            monday+=timedelta(days=7); n+=1
        if weeks:result.append({'id':term.pk,'label':term.get_number_display(),'weeks':weeks})
    return result

# ASYV_MAMA_ACADEMIC_V1

def mama_alumni(family):
    # Existing registry links are the only available evidence of family membership.
    return family.students.filter(status='graduated')


def mama_member_academics(records, scope):
    today=timezone.localdate()
    ids=[s.pk for s in records]
    placements=ClassEnrollment.objects.filter(student_id__in=ids,enrolled_on__lte=today).select_related('academic_class__academic_year','academic_class__level_combination__level','academic_class__level_combination__combination').order_by('-enrolled_on','-pk')
    if scope=='current':
        placements=placements.filter(status='active',academic_class__is_active=True,academic_class__academic_year__start_date__lte=today,academic_class__academic_year__end_date__gte=today)
    by_student={}
    for p in placements:
        by_student.setdefault(p.student_id,[]).append(p)
    class_ids={p.academic_class_id for ps in by_student.values() for p in ps}
    homes={}
    for h in HomeroomAssignment.objects.filter(academic_class_id__in=class_ids,start_date__lte=today).select_related('teacher'):
        homes.setdefault(h.academic_class_id,[]).append(h)
    result=[]
    for s in records:
        row=name_record(s); ps=by_student.get(s.pk,[])
        # ASYV_MAMA_ALUMNI_SUBJECTS_V1
        if s.status=='graduated':
            result.append(row)
            continue
        row.update({'class_name':'','level':'','year':'','lead':'','assistant':''})
        if ps:
            p=ps[0];c=p.academic_class
            start=today if scope=='current' else p.enrolled_on
            end=today if scope=='current' else min(p.exited_on or today,c.academic_year.end_date,s.exit_date or today,today)
            hs=[h for h in homes.get(c.pk,[]) if start<=end and h.start_date<=end and (not h.end_date or h.end_date>=start)]
            row.update({'homeroom_contacts':[mama_teacher_contact(h) for h in hs], 'class_name':c.name,'level':c.level_combination.level.name,'year':c.academic_year.name,'lead':', '.join(sorted({h.teacher.names for h in hs if h.role=='lead'})),'assistant':', '.join(sorted({h.teacher.names for h in hs if h.role=='assistant'}))})
        result.append(row)
    return result

# ASYV_MAMA_RESPONSIVE_V1

def mama_phone(user):
    fields={f.name for f in user._meta.concrete_fields}
    return next((str(getattr(user,k)).strip() for k in ('phone_number','phone','mobile_number','mobile','telephone','telephone_number') if k in fields and getattr(user,k,None)), '')


def mama_teacher_contact(t):
    return {'name':t.teacher.names,'role':t.role,'phone':mama_phone(t.teacher),'email':t.teacher.email or ''}


def mama_outcomes(s):
    if s.status!='graduated':return {}
    return {'education':list(s.further_education.values('institution','education_level','program','qualification','status','start_date','end_date')), 'employment':list(s.employment_history.values('employer','job_title','employment_type','sector','location','start_date','end_date','is_current'))}
