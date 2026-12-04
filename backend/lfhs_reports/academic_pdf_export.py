from io import BytesIO
from xml.sax.saxutils import escape
from django.http import HttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from .academic_excel_export import _academic_workbook


def render_academic_pdf(wb):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle, PageBreak
    from reportlab.graphics.shapes import Drawing, Rect, String
    from reportlab.pdfbase.pdfmetrics import stringWidth
    buf=BytesIO(); page=landscape(A3); margin=32
    doc=SimpleDocTemplate(buf,pagesize=page,leftMargin=margin,rightMargin=margin,topMargin=46,bottomMargin=40,title='LFHS Academic Performance')
    styles=getSampleStyleSheet(); green=colors.HexColor('#365E3B'); gray=colors.HexColor('#F1F6F2')
    body=ParagraphStyle('ReportCell',fontName='Helvetica',fontSize=8,leading=11,spaceAfter=0)
    head=ParagraphStyle('ReportHeader',parent=body,fontName='Helvetica-Bold',textColor=colors.white)
    section=ParagraphStyle('ReportSection',parent=styles['Heading1'],textColor=green,fontSize=17,leading=21,spaceAfter=12)
    story=[]; width=doc.width-12
    def para(v,style=body):
        import re
        s=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(v if v is not None else '—'))
        return Paragraph(escape(s).replace('\n','<br/>'),style)
    def rows(name):return list(wb[name].values)
    def heading(name):story.append(para(name,section))
    def table(name, weights=None):
        data=rows(name)
        if not data:return
        if len(data)==1:story.append(para('No records for this selection.'));return
        n=len(data[0]); weights=weights or [1]*n
        t=LongTable([[para(v,head if i==0 else body) for v in r] for i,r in enumerate(data)],colWidths=[width*w/sum(weights) for w in weights],repeatRows=1,splitByRow=1,splitInRow=1,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),green),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,gray]),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.25,colors.HexColor('#D3DDD5')),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]));story.append(t)
    def bars(label, entries):
        story.append(para(label,styles['Heading2']))
        for name,value in entries:
            try: val=float(value)
            except (TypeError,ValueError):val=None
            d=Drawing(width,27);name=str(name);d.add(String(0,16,name,fontSize=9,fillColor=green));x=min(max(245,stringWidth(name,'Helvetica',9)+14),width*.65); w=width-x-60
            d.add(Rect(x,13,w,9,fillColor=gray,strokeColor=None));
            if val is not None:
                color=colors.HexColor('#16834A' if val>=70 else '#D97706' if val>=50 else '#DC2626');d.add(Rect(x,13,w*max(0,min(100,val))/100,9,fillColor=color,strokeColor=None))
            d.add(String(x+w+8,14,'N/A' if val is None else f'{val:.1f}%',fontSize=9));story.append(d)
    overview=dict(rows('General Overview')[1:]);heading('General Progress Report')
    table('General Overview',[1,3]);story.append(Spacer(1,12))
    heading('Department reporting completion');bars('Reporting coverage by department',[(r[0],r[5] if r[2] else None) for r in rows('Department Performance')[1:]])
    table('Department Performance',[3,2,1,1,1,1]);story.append(PageBreak())
    heading('Academic projects');total=overview.get('Total projects') or 0
    bars('Project status distribution',[(k,100*(overview.get(k) or 0)/total if total else None) for k in ('Assigned projects','In progress projects','Completed projects','Projects without reports','Projects with other status')]);table('Academic Projects',[.6,2,1,1,1,.7,1.5,.6,1,2,.7]);story.append(Spacer(1,12));heading('Project progress history');table('Project Reports',[.6,.6,2,1,1,.7,1,1,3]);story.append(PageBreak())
    heading('Weekly Teacher Report');table('Weekly Teacher Reports',[.45,1.2,1,1,.9,2,2,2,2,2,2]);story.append(PageBreak())
    heading('Weekly HoD Report');table('HoD Reports',[.5,1.5,1,1,3.5,3.5,1]);story.append(PageBreak())
    heading('Missing teacher reports');table('Missing Reports',[.7,2,3,1]);story.append(Spacer(1,12));heading('Teacher roster');table('Teacher Roster',[.7,2,3,1])
    def footer(c,d):
        c.saveState();c.setFont('Helvetica-Bold',10);c.setFillColor(green);c.drawString(margin,page[1]-28,'AGAHOZO-SHALOM YOUTH VILLAGE | LIQUIDNET FAMILY HIGH SCHOOL');c.setFont('Helvetica',8);c.drawString(margin,20,'ASYV MIS | Confidential academic management report');c.drawRightString(page[0]-margin,20,f'Page {d.page}');c.restoreState()
    doc.build(story,onFirstPage=footer,onLaterPages=footer);return buf.getvalue()

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def academic_pdf_export(request):
    wb,year=_academic_workbook(request) # same authorization, filters and full dataset as Excel
    response=HttpResponse(render_academic_pdf(wb),content_type='application/pdf')
    response['Content-Disposition']=f'attachment; filename="LFHS_Academic_Performance_{year}.pdf"'
    response['Cache-Control']='private, no-store'
    return response
