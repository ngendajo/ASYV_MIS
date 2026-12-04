from collections import Counter, defaultdict
from .historical_advanced import advanced_summary, add_advanced_sheets
from decimal import Decimal
from io import BytesIO
from django.http import HttpResponse
from django.db.models import Q
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from registry.models import StaffAssignment, StudentProfile
from registry.position_dashboards import canonical, has_program_oversight, active_dashboard_roles
from .models import ClassEnrollment, HistoricalSubjectMark, NationalExamResult, NationalExamSubjectResult


def allowed(u):
    if not u.is_authenticated or not u.is_active or canonical(getattr(u,'life_status',''))=='died': return False
    if u.is_superuser or has_program_oversight(u): return True
    if any(r['key']=='school_leadership' for r in active_dashboard_roles(u)): return True
    today=timezone.localdate()
    assignments=StaffAssignment.objects.filter(user=u).filter(Q(start_date__isnull=True)|Q(start_date__lte=today)).filter(Q(end_date__isnull=True)|Q(end_date__gte=today)).select_related('position')
    return any(canonical(a.position.name) in {'dos','director of studies','dean of studies'} for a in assignments) or u.groups.filter(name__in=['School Administrators','System Administrators','Historical Academic Records']).exists()


def mean(xs):
    return round(sum(xs)/len(xs),2) if xs else None

def response(data):
    r=Response(data); add_never_cache_headers(r); return r

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def analytics(request):
    if not allowed(request.user): raise PermissionDenied('Historical academic analytics access is restricted.')
    p=request.query_params
    base=ClassEnrollment.objects.filter(Q(pk__in=HistoricalSubjectMark.objects.values('enrollment_id'))|Q(pk__in=NationalExamResult.objects.values('enrollment_id')))
    fields={'cohort':'academic_class__grade__name','year':'academic_class__academic_year__name','gender':'student__user__gender','combination':'academic_class__level_combination__combination__name'}
    options={k:sorted({v for v in base.values_list(f,flat=True).distinct() if v}) for k,f in fields.items()}
    qs=base
    for k,f in fields.items():
        if p.get(k): qs=qs.filter(**{f+'__iexact':p[k]})
    es=list(qs.select_related('student__user','student__family__grade','academic_class__academic_year','academic_class__grade','academic_class__level_combination__level','academic_class__level_combination__combination').order_by('academic_class__academic_year__start_date','pk'))
    ids=[e.pk for e in es]; per=defaultdict(list); subjects=defaultdict(lambda:defaultdict(list)); missing=0
    for m in HistoricalSubjectMark.objects.filter(enrollment_id__in=ids).select_related('class_subject__subject','class_sub_subject__sub_subject'):
        cs=m.class_subject; sub=m.class_sub_subject; credit=sub.credits if sub else cs.credits
        vals=[m.term1,m.term2,m.term3]; missing+=sum(v is None for v in vals)
        vals.append(sum(vals)/3 if all(v is not None for v in vals) else None)
        per[m.enrollment_id].append((credit,vals)); name=cs.subject.name+(' / '+sub.sub_subject.name if sub else '')
        for k,v in zip(('term1','term2','term3','final'),vals):
            if v is not None: subjects[name][k].append(float(v))
    exams=list(NationalExamResult.objects.filter(enrollment_id__in=ids)); exam_by={x.enrollment_id:x for x in exams}; grades=Counter(NationalExamSubjectResult.objects.filter(exam_result__enrollment_id__in=ids).values_list('grade',flat=True)); groups=defaultdict(Counter); years=defaultdict(set); rows=[]
    for e in es:
        ac=e.academic_class; u=e.student.user; lc=ac.level_combination; combo=lc.combination.name if lc.combination_id else ''; year=ac.academic_year.name
        years[year].add(e.student_id); marks=per[e.pk]; av=[]
        for i in range(4):
            total=sum((c for c,v in marks if c is not None),Decimal(0))
            av.append(round(float(sum(c*v[i] for c,v in marks)/total),2) if total and all(c is not None and v[i] is not None for c,v in marks) else None)
        ex=exam_by.get(e.pk)
        if ex: groups[combo][ex.result]+=1
        rows.append(dict(student_id=e.student_id,user_id=u.pk,registration=str(u.reg_number or ''),name=str(u.names),gender=u.gender,cohort=ac.grade.name if ac.grade_id else '',has_report=bool(marks),year=year,class_name=ac.name,combination=combo,term1=av[0],term2=av[1],term3=av[2],final=av[3],exam_result=ex.result if ex else '',aggregate=float(ex.weighted_aggregate) if ex and ex.weighted_aggregate is not None else None))
    counts=Counter(x.result for x in exams); passed=sum(n for k,n in counts.items() if k.casefold()=='pass')
    summary=dict(enrollments=len(es),students=len({e.student_id for e in es}),reports=len(per),subject_records=sum(map(len,per.values())),missing_marks=missing,candidates=len(exams),passed=passed,pass_rate=round(100*passed/len(exams),2) if exams else None)
    # Search and drill-down affect details only; filter controls affect all summary data.
    search=p.get('q','').casefold().split(); metric=p.get('metric','')
    detail=[r for r in rows if all(t in ' '.join(str(r[k]) for k in ('name','registration','class_name','cohort')).casefold() for t in search) and (not metric or metric=='reports' and r['has_report'] or metric=='candidates' and r['exam_result'] or metric=='passed' and r['exam_result'].casefold()=='pass' or metric=='incomplete' and r['has_report'] and r['final'] is None)]
    advanced=advanced_summary(rows,subjects,NationalExamSubjectResult.objects.filter(exam_result__enrollment_id__in=ids).values_list('subject__name','grade'))
    if p.get('export'):
        fmt=p['export']; cols=['registration','name','gender','cohort','year','class_name','term1','term2','term3','final','exam_result','aggregate']; buf=BytesIO()
        if fmt=='xlsx':
            from openpyxl import Workbook
            w=Workbook(); s=w.active;s.title='Academic history';s.append(cols)
            for r in detail:
                s.append([("'"+r[k] if isinstance(r[k],str) and r[k].startswith(('=','+','-','@')) else r[k]) for k in cols])
            s.freeze_panes='A2';s.auto_filter.ref=s.dimensions; add_advanced_sheets(w,advanced); w.save(buf); mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        elif fmt=='pdf':
            from reportlab.platypus import SimpleDocTemplate, LongTable, TableStyle, Paragraph
            from reportlab.lib.pagesizes import A4, landscape
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.lib import colors
            from xml.sax.saxutils import escape
            style=getSampleStyleSheet()['BodyText']; short=['registration','name','year','class_name','final','exam_result','aggregate']; data=[short]+[[Paragraph(escape(str(r[k] if r[k] is not None else '—')),style) for k in short] for r in detail]; table=LongTable(data,repeatRows=1,colWidths=[75,205,55,105,55,100,75]);table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e3eee6')),('GRID',(0,0),(-1,-1),.3,colors.grey),('VALIGN',(0,0),(-1,-1),'TOP')]));SimpleDocTemplate(buf,pagesize=landscape(A4)).build([Paragraph('ASYV — Historical academic results',getSampleStyleSheet()['Title']),table]);mime='application/pdf'
        else: raise ValidationError('Unsupported export.')
        out=HttpResponse(buf.getvalue(),content_type=mime);out['Content-Disposition']=f'attachment; filename="academic-history.{fmt}"';add_never_cache_headers(out);return out
    try: offset=max(0,int(p.get('offset','0')))
    except ValueError: raise ValidationError('Invalid offset.')
    return response(dict(advanced=advanced,outcomes=dict(Counter({e.student_id:e.student.status for e in es}.values())),options=options,summary=summary,years=[dict(year=y,students=len(s)) for y,s in years.items()],combinations=[dict(name=k,candidates=sum(v.values()),passed=v.get('Pass',0),pass_rate=round(100*v.get('Pass',0)/sum(v.values()),2)) for k,v in sorted(groups.items())],grades=dict(grades),subjects=[dict(name=k,**{a:mean(v[a]) for a in ('term1','term2','term3','final')}) for k,v in sorted(subjects.items())],averages={k:mean([r[k] for r in rows if r[k] is not None]) for k in ('term1','term2','term3','final')},results=detail[offset:offset+30],total=len(detail),has_more=offset+30<len(detail)))
