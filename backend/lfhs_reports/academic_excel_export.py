from io import BytesIO
from types import SimpleNamespace
from django.http import HttpResponse
from django.http import QueryDict
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied, ValidationError
from registry.position_dashboards import has_program_oversight, has_dashboard_role
from registry.models import AcademicYear
from .academic_performance import _academic_performance
from .project_reporting_overview import _project_reporting_overview

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def academic_excel_export(request):
    wb,year=_academic_workbook(request)
    return _excel_response(wb,year)

def _academic_workbook(request):
    user=request.user
    if not user.is_active or str(getattr(user,'life_status','')).lower()=='died' or not (user.is_superuser or has_program_oversight(user) or has_dashboard_role(user,'school_leadership')):
        raise PermissionDenied()
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.formatting.rule import ColorScaleRule
    p=request.query_params
    year=p.get('year',''); term=p.get('term','').strip()
    if term not in ('','Term 1','Term 2','Term 3'): raise ValidationError('Invalid project term.')
    def report(mode):
        q=QueryDict('',mutable=True);q.update(dict(year=year,start=p.get('start',''),end=p.get('end',''),mode=mode))
        return _academic_performance(SimpleNamespace(user=user,query_params=q),export_all=True).data
    teacher=report('teacher'); roster=report('roster'); hod=report('hod')
    q=QueryDict('',mutable=True);q.update(dict(year=year,term=term))
    projects=_project_reporting_overview(SimpleNamespace(user=user,query_params=q),export_all=True).data
    ay=AcademicYear.objects.get(pk=year)
    wb=Workbook();wb.remove(wb.active)
    # LFHS_PRESENTATION_NUMBERS_V1: presentation only, never change stored IDs.
    def sheet(name,headers,rows):
        headers=list(headers)
        if headers[0] in ('Report ID','Item ID','Project ID','Progress ID','Teacher ID'):
            headers[0]='No.'
            rows=((n,*row[1:]) for n,row in enumerate(rows,1))
        ws=wb.create_sheet(name);ws.append(headers)
        for row in rows:
            # Split very long text into continuation rows rather than silently truncating.
            chunks=[]
            for value in row:
                if isinstance(value,str):
                    value=ILLEGAL_CHARACTERS_RE.sub('',value)
                    chunks.append([value[i:i+32000] for i in range(0,len(value),32000)] or [''])
                else: chunks.append([value])
            for n in range(max(map(len,chunks),default=1)):
                ws.append([c[n] if n<len(c) else None for c in chunks])
                for cell in ws[ws.max_row]:
                    if isinstance(cell.value,str): cell.data_type='s' # do not execute formulas from report text
                    cell.alignment=Alignment(vertical='top',wrap_text=True)
                if ws.max_row%2==0:
                    for cell in ws[ws.max_row]: cell.fill=PatternFill('solid',fgColor='F1F6F2')
        for cell in ws[1]:
            cell.fill=PatternFill('solid',fgColor='365E3B');cell.font=Font(bold=True,color='FFFFFF');cell.alignment=Alignment(wrap_text=True,vertical='center')
        ws.row_dimensions[1].height=30;ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
        for i,h in enumerate(headers,1):
            ws.column_dimensions[get_column_letter(i)].width=55 if any(k in h.lower() for k in ('description','notes','reflection','teamwork','activity details','highlights')) else 25
        ws.sheet_view.showGridLines=False
        return ws
    def joined(v):return '; '.join(str(x) for x in (v or []))
    def textdate(v):return v.isoformat() if hasattr(v,'isoformat') else str(v or '')
    c=teacher['coverage']; st=teacher['stats']; ps=projects['stats']; b=teacher['breakdown']
    overview=[('Academic year',ay.name),('Report start',p.get('start') or str(ay.start_date)),('Report end',p.get('end') or str(ay.end_date)),('Project term',term or 'All terms'),('Scope','Teacher/HoD reports: selected period. Projects: selected academic year and project term, full progress history. Search is ignored for complete export.'),('Teachers',c['eligible']),('Reporting teachers',c['reporting']),('Teachers yet to report',c['eligible']-c['reporting']),('Reporting coverage (%)',c['percentage']),('Teachers without department',st['unmapped_teachers']),('Teacher weekly reports',st['teacher']),('HoD reports',st['hod'])]
    for k,label in [('homeroom','Homeroom meetings'),('assessment','Assessment reports'),('notebook','Notebook check reports'),('incident','Student incidents'),('reflection','Teacher reflections')]: overview.append((label,b.get(k,{}).get('records',0)))
    overview.extend([('Assessment quantity',b.get('assessment',{}).get('quantity',0)),('Notebooks checked',b.get('notebook',{}).get('quantity',0)),('Total projects',ps['total']),('Assigned projects',ps['assigned']),('In progress projects',ps['in_progress']),('Completed projects',ps['completed']),('Projects without reports',ps['no_report']),('Projects with other status',ps['other']),('Project progress reports',ps['reports'])])
    ws=sheet('General Overview',['Indicator','Value'],overview);ws.column_dimensions['A'].width=36;ws.column_dimensions['B'].width=90
    ds=sheet('Department Performance',['Department','HoD','Eligible teachers','Reporting teachers','Yet to report','Coverage (%)'],[(d['name'],joined(d['hods']),d['eligible'],d['reporting'],d['eligible']-d['reporting'],d['percentage']) for d in teacher['departments']]);ds.column_dimensions['A'].width=55
    if ds.max_row>1: ds.conditional_formatting.add(f'F2:F{ds.max_row}',ColorScaleRule(start_type='num',start_value=0,start_color='FCA5A5',mid_type='num',mid_value=70,mid_color='FCD34D',end_type='num',end_value=100,end_color='86EFAC'))
    kinds=[('homeroom','Homeroom Meetings'),('assessment','Assessments'),('notebook','Notebook Checks'),('incident','Student Incidents'),('reflection','Teacher Reflections')]
    def summary_items(items,k):
        return '\n\n'.join(f"{i['title']} ({i['count']}) — {joined(i['classes'])} {i['sub_subject']}\n{i['description']}" for i in items if i['kind_key']==k)
    report_numbers={r['id']: n for n,r in enumerate(teacher['results'],1)}
    project_numbers={r['id']: n for n,r in enumerate(projects['results'],1)}
    sheet('Weekly Teacher Reports',['Report ID','Department','HoD','Teacher','Week',*[v+' activity details' for k,v in kinds],'Other notes'],[(r['id'],joined(r['departments']),joined(r['heads']),r['name'],r['period'],*[summary_items(r['items'],k) for k,v in kinds],r['notes']) for r in teacher['results']])
    for k,label in kinds:
        sheet(label,['Item ID','Weekly report No.','Teacher','Week','Department','Type / title','Class / subject','Sub-subject','Quantity','Description','Priority','Resolved'],[(i['id'],report_numbers[r['id']],r['name'],r['period'],joined(r['departments']),i['title'],joined(i['classes']),i['sub_subject'],i['count'],i['description'],i['priority'] if k in ('homeroom','incident') else None,i['resolved'] if k in ('homeroom','incident') else None) for r in teacher['results'] for i in r['items'] if i['kind_key']==k])
    sheet('Academic Projects',['Project ID','Title','Class','Subject','Sub-subject','Term','Teachers at creation','Mapped','Latest status','Description','Progress reports'],[(r['id'],r['title'],r['class_name'],r['subject'],r['sub_subject'],r['term'],joined(r['teachers']),r['mapped'],r['latest_status'] or 'No report',r['description'],len(r['reports'])) for r in projects['results']])
    sheet('Project Reports',['Progress ID','Project No.','Project title','Class','Subject','Term','Status','Recorded at','Description'],[(x['id'],project_numbers[r['id']],r['title'],r['class_name'],r['subject'],r['term'],x['status'],textdate(x['created_at']),x['description']) for r in projects['results'] for x in r['reports']])
    sheet('HoD Reports',['Report ID','Department','Recorded author','Week','Collaboration & teamwork','HoD notes / reflections','Recorded at'],[(r['id'],r['name'],r['submitted_by'],r['period'],r['teamwork'],r['notes'],textdate(r['created_at'])) for r in hod['results']])
    sheet('Missing Reports',['Teacher ID','Teacher','Department','Reporting status'],[(r['id'],r['name'],joined(r['departments']),'Yet to report') for r in roster['results'] if not r['reported']])
    sheet('Teacher Roster',['Teacher ID','Teacher','Department','Reporting status'],[(r['id'],r['name'],joined(r['departments']),'Reported' if r['reported'] else 'Yet to report') for r in roster['results']])
    return wb,year

def _excel_response(wb,year):
    buf=BytesIO();wb.save(buf)
    response=HttpResponse(buf.getvalue(),content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition']=f'attachment; filename="LFHS_Academic_Performance_{year}.xlsx"'
    response['Cache-Control']='private, no-store'
    return response
