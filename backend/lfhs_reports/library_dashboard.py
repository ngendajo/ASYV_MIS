from collections import Counter, defaultdict
from datetime import timedelta
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.http import HttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from registry.models import StudentProfile, StaffAssignment
from academics.models import ClassEnrollment
from .models import Book, BookCopy, Author, Category, Issue_Book
from .permissions import librarian


def snapshot(start, end):
    today = timezone.localdate()
    students = list(StudentProfile.objects.select_related('user','family__grade'))
    profiles = {s.user_id:s for s in students}
    current = [s for s in students if s.status=='ongoing' and s.user.life_status!='died']
    placements = {}
    for e in ClassEnrollment.objects.filter(student_id__in=[s.pk for s in current],status='active',enrolled_on__lte=today).select_related('academic_class__level_combination__level','academic_class__level_combination__combination').order_by('-enrolled_on','-pk'):
        placements.setdefault(e.student_id,e.academic_class.name)
    staff = defaultdict(list)
    for a in StaffAssignment.objects.select_related('position').filter(Q(start_date__isnull=True)|Q(start_date__lte=today)).filter(Q(end_date__isnull=True)|Q(end_date__gte=today)):
        staff[a.user_id].append(a.position.name)
    def person(u):
        s=profiles.get(u.pk); positions=staff.get(u.pk,[])
        if s and s.status=='ongoing': kind='Student'
        elif positions: kind='Teacher' if any('teacher' in p.casefold() or 'head of department' in p.casefold() for p in positions) else 'Other staff'
        elif s and s.status=='graduated': kind='Alumni'
        elif s: kind=s.status.title()
        else: kind='Other borrower'
        return {'borrower':u.names,'registration':u.reg_number or '', 'type':kind,'grade':s.family.grade.name if s else '', 'family':s.family.name if s else '', 'class':placements.get(s.pk,'') if s else ''}
    loans=list(Issue_Book.objects.select_related('borrower','book').order_by('-issuedate','-pk'))
    active=[l for l in loans if l.actual_return_date is None]
    issued=[l for l in loans if start<=l.issuedate<=end]
    returned=[l for l in loans if l.actual_return_date and start<=l.actual_return_date<=end]
    active_counts=Counter(l.borrower_id for l in active)
    overdue_counts=Counter(l.borrower_id for l in active if l.issuedate<today-timedelta(days=30))
    def loanrow(l):
        due=l.issuedate+timedelta(days=30)
        return {**person(l.borrower),'book':l.book.book_name,'isbn':l.book.isbnumber,'library_number':l.library_number,'issued':str(l.issuedate),'due':str(due),'returned':str(l.actual_return_date or ''),'days_overdue':max(0,(today-due).days) if not l.actual_return_date else 0,'status':'Returned' if l.actual_return_date else 'Overdue' if today>due else 'Due today' if today==due else 'Active'}
    ar=[loanrow(l) for l in active]
    roster=[{**person(s.user),'active_loans':active_counts[s.user_id],'overdue_loans':overdue_counts[s.user_id]} for s in current]
    copies=list(BookCopy.objects.filter(is_active=True).values_list('book_id','library_number'))
    occupied={(l.book_id,l.library_number) for l in active}
    totals=Counter(b for b,n in copies); available=Counter(b for b,n in copies if (b,n) not in occupied)
    issued_by_book=Counter(l.book_id for l in active)
    books=[{'book':b.book_name,'isbn':b.isbnumber,'category':b.category.category_name,'author':b.author.author_name,'catalog_quantity':b.number_of_books,'physical_copies':totals[b.pk],'issued':issued_by_book[b.pk],'available':available[b.pk],'price':str(b.price)} for b in Book.objects.select_related('author','category').order_by('book_name','pk')]
    borrowers={l.borrower_id for l in issued}
    def participation(key):
        groups=defaultdict(lambda:[0,0])
        for s in current:
            p=person(s.user); label=p[key] or 'Not recorded'; label=(p['grade']+' / '+label) if key in ('family','class') else label; groups[label][0]+=1; groups[label][1]+=int(s.user_id in borrowers)
        return [{key:k,'students':n,'borrowers':b,'percentage':round(100*b/n,1) if n else 0} for k,(n,b) in sorted(groups.items())]
    def counts(values,key): return [{key:k,'count':n} for k,n in Counter(values).most_common()]
    reports={'books':books,'available':[b for b in books if b['available']>0],'students':roster,'active':ar,'overdue':[r for r in ar if r['days_overdue']>0],'student_loans':[r for r in ar if r['type']=='Student'],'teacher_loans':[r for r in ar if r['type']=='Teacher'],'staff_loans':[r for r in ar if r['type']=='Other staff'],'alumni_loans':[loanrow(l) for l in active if profiles.get(l.borrower_id) and profiles[l.borrower_id].status=='graduated'],'issued':[loanrow(l) for l in issued],'returned':[loanrow(l) for l in returned],'grade':participation('grade'),'family':participation('family'),'class':participation('class'),'borrower_type':counts((person(l.borrower)['type'] for l in issued),'type'),'top_books':counts((l.book.book_name for l in issued),'book'),'top_borrowers':counts((f'{l.borrower.names} ({l.borrower.reg_number or l.borrower_id})' for l in issued),'borrower'),'categories':counts((b['category'] for b in books),'category'),'authors':counts((b['author'] for b in books),'author')}
    summary={'titles':len(books),'copies':len(copies),'students':len(current),'active':len(active),'overdue':len(reports['overdue']),'available':sum(available.values()),'catalog_quantity':sum(b['catalog_quantity'] for b in books),'issued':len(issued),'returned':len(returned),'transactions':len(issued)+len(returned)}
    return summary,reports


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def library_dashboard(request):
    if not librarian(request.user): return Response({'detail':'Library permission required.'},status=403)
    today=timezone.localdate()
    try:
        start=parse_date(request.query_params.get('start',str(today.replace(day=1))))
        end=parse_date(request.query_params.get('end',str(today)))
    except ValueError: return Response({'detail':'Invalid date.'},status=400)
    if not start or not end or start>end: return Response({'detail':'Invalid date range.'},status=400)
    summary,reports=snapshot(start,end)
    name=request.query_params.get('report','')
    if not name: return Response({'summary':summary})
    if name not in reports: return Response({'detail':'Unknown report.'},status=400)
    rows=reports[name]
    q=request.query_params.get('search','').casefold().strip()
    if q: rows=[r for r in rows if any(q in str(v).casefold() for v in r.values())]
    if request.query_params.get('export')=='xlsx':
        from openpyxl import Workbook
        from io import BytesIO
        wb=Workbook(); ws=wb.active; ws.title='Library report'
        columns=list(rows[0]) if rows else ['Result']; ws.append(columns)
        for row in rows:
            ws.append([("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v) for v in (row.get(k,'') for k in columns)])
        ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
        out=BytesIO(); wb.save(out)
        response=HttpResponse(out.getvalue(),content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'); response['Content-Disposition']=f'attachment; filename="library-{name}.xlsx"'; return response
    if request.query_params.get('export')=='pdf':
        from io import BytesIO
        from html import escape
        from reportlab.platypus import SimpleDocTemplate, Paragraph, LongTable, TableStyle, Spacer
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A3, landscape
        out=BytesIO(); styles=getSampleStyleSheet(); small=styles['BodyText']; small.fontSize=8; small.leading=10
        cols=list(rows[0]) if rows else ['Result']; data=[[Paragraph(escape(k.replace('_',' ').title()),small) for k in cols]]
        data += [[Paragraph(escape(str(r.get(k,''))),small) for k in cols] for r in rows]
        if not rows: data.append([Paragraph('0 records',small)])
        doc=SimpleDocTemplate(out,pagesize=landscape(A3),leftMargin=24,rightMargin=24,topMargin=24,bottomMargin=24)
        table=LongTable(data,repeatRows=1,colWidths=[doc.width/len(cols)]*len(cols)); table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.lightgrey),('GRID',(0,0),(-1,-1),.25,colors.grey),('VALIGN',(0,0),(-1,-1),'TOP')]))
        doc.build([Paragraph('ASYV MIS – Library: '+escape(name.replace('_',' ').title()),styles['Title']),Paragraph(f'{start} to {end} · {len(rows)} records',styles['Normal']),Spacer(1,12),table]); response=HttpResponse(out.getvalue(),content_type='application/pdf'); response['Content-Disposition']=f'attachment; filename="library-{name}.pdf"'; return response
    try: offset=max(0,int(request.query_params.get('offset',0)))
    except ValueError: return Response({'detail':'Invalid offset.'},status=400)
    return Response({'count':len(rows),'results':rows[offset:offset+30],'next_offset':offset+30 if offset+30<len(rows) else None})
