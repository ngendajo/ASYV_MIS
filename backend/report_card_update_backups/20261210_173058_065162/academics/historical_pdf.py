from decimal import Decimal, ROUND_CEILING
from .historical_report_display import grade, grading_footer
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, PageBreak, Image
from reportlab.lib.enums import TA_CENTER


def make_pdf(student,reports,transcript=False):
    buffer=BytesIO(); doc=SimpleDocTemplate(buffer,pagesize=A4,leftMargin=30,rightMargin=30,topMargin=30,bottomMargin=65)
    styles=getSampleStyleSheet(); body=ParagraphStyle('Cell',fontName='Helvetica',fontSize=8,leading=10); center=ParagraphStyle('Centered',parent=body,alignment=TA_CENTER); heading=ParagraphStyle('Header',parent=center,fontSize=13,leading=17,fontName='Helvetica-Bold')
    def p(value,style=body): return Paragraph(escape(str(value or '')),style)
    def mark(v): return '' if v is None else str(Decimal(str(v)).to_integral_value(rounding=ROUND_CEILING))
    assets=Path(__file__).parent/'historical_assets'
    story=[]
    for i,r in enumerate(reports):
        if i: story.append(PageBreak())
        logos=[Image(str(assets/x),width=49,height=49,kind='proportional') for x in ('asyv.png','lfhs.png')]
        header=Table([[logos[0],[p('LIQUIDNET FAMILY HIGH SCHOOL',heading),p('Agahozo-Shalom Youth Village',center),p('Rubona, Rwamagana, Rwanda',center)],logos[1]]],colWidths=[60,415,60]); header.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'MIDDLE'),('ALIGN',(0,0),(-1,-1),'CENTER')]))
        story.extend([header,Spacer(1,18),p(('ACADEMIC TRANSCRIPT — ' if transcript else 'ANNUAL ACADEMIC REPORT CARD — ')+str(r['year']),heading),Spacer(1,14)])
        details=Table([[p('Student: '+student['name']),p('Registration: '+student['registration'])],[p('Cohort: '+student['cohort']),p('Level: '+r['level'])],[p('Class: '+r['class_name']),p('Academic year: '+str(r['year']))]],colWidths=[300,235]); story.extend([details,Spacer(1,12)])
        comments=any(x['comment'].strip() for x in r['rows']); widths=[127,30,39,39,39,43,105,113] if comments else [187,35,46,46,46,50,125]
        labels=['Subject / subsubject','CR','T1','T2','T3','Final','Teacher']+(['Comment'] if comments else [])
        rows=[[p(x,center) for x in labels]]
        for x in r['rows']:
            name=x['subject']+(' — '+x['subsubject'] if x['subsubject'] else '')
            rows.append([p(name),p(mark(x['credits']),center)]+[p(' '.join(filter(None,[mark(x[k]),grade(x[k],x.get(k+'_grade'))])),center) for k in ('term1','term2','term3','final')]+[p(x['teacher'])]+([p(x['comment'])] if comments else []))
        rows.append([p('Average'),p(mark(r['credits']),center)]+[p(mark(r['averages'][k]),center) for k in ('term1','term2','term3','final')]+[p('')]+([p('')] if comments else []))
        table=Table(rows,colWidths=widths,repeatRows=1,hAlign='CENTER'); table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#dce7dc')),('BACKGROUND',(0,-1),(-1,-1),colors.HexColor('#e8eee8')),('GRID',(0,0),(-1,-1),.35,colors.HexColor('#9aa59a')),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)])); story.extend([table,Spacer(1,9),p('CR = Credits; T1–T3 = term marks. Missing marks remain blank and are excluded from averages. Annual average uses available term averages.'),Spacer(1,12),p('Original release date(s): '+(', '.join(r['release_dates']) or 'Not recorded')),Spacer(1,24),Table([[p('________________________',center),p('________________________',center)],[p('Homeroom Teacher',center),p('School Principal',center)]],colWidths=[267,267])])
    def footer(canvas,doc):
        grading_footer(canvas,doc)
        canvas.saveState();canvas.setFont('Helvetica',7);canvas.drawCentredString(A4[0]/2,6,f'ASYV MIS · Historical academic records · Page {doc.page}');canvas.restoreState()
    doc.build(story,onFirstPage=footer,onLaterPages=footer);return buffer.getvalue()

# ASYV_PROGRESSIVE_V1
from .progressive_historical_pdf import mixed_pdf as _mixed_pdf
_standard_make_pdf = make_pdf
def make_pdf(student,reports,transcript=False):
    return _mixed_pdf(_standard_make_pdf,student,reports,transcript)
