from io import BytesIO
from .historical_report_display import grade, grading_footer
from pathlib import Path
from decimal import Decimal, ROUND_CEILING
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, Image

def mark(v):
    return '' if v is None or v == '' else str(Decimal(str(v)).to_integral_value(rounding=ROUND_CEILING))

def progressive_pdf(student,r,transcript=False):
    buffer=BytesIO(); doc=SimpleDocTemplate(buffer,pagesize=landscape(A4),leftMargin=20,rightMargin=20,topMargin=18,bottomMargin=55)
    body=ParagraphStyle('body',fontName='Helvetica',fontSize=7,leading=8.5)
    center=ParagraphStyle('center',parent=body,alignment=TA_CENTER)
    title=ParagraphStyle('title',parent=center,fontName='Helvetica-Bold',fontSize=13,leading=16)
    def p(v,style=body): return Paragraph(escape('' if v is None else str(v)),style)
    assets=Path(__file__).parent/'historical_assets'
    logos=[Image(str(assets/n),width=45,height=45,kind='proportional') for n in ('asyv.png','lfhs.png')]
    header=Table([[logos[0],[p('LIQUIDNET FAMILY HIGH SCHOOL',title),p('Agahozo-Shalom Youth Village',center),p('PROGRESSIVE '+('ACADEMIC TRANSCRIPT' if transcript else 'REPORT CARD'),title)],logos[1]]],colWidths=[55,680,55])
    story=[header,Spacer(1,5),p(f"Student: {student['name']}    |    Registration: {student['registration']}    |    Cohort: {student['cohort']}"),p(f"Class: {r['class_name']}    |    Academic year: {r['year']}"),Spacer(1,7)]
    is50=r.get('assessment_format')=='progressive_50_50'
    keys=('classwork','final_exam') if is50 else ('classwork','class_culture','final_exam')
    labels=(['Classwork /50'] if is50 else ['Classwork /40','Class Culture /10'])+['Final Examination /50','Total /100','Grade']
    n=len(labels); annual=2+3*n; last=annual+2
    top=['Subject / subsubject','Credits']+sum(([f'Term {t}']+['']*(n-1) for t in range(1,4)),[])+['Annual','','Teacher / Comment']
    sub=['','']+labels*3+['Mark /100','Grade','']
    header_cell=ParagraphStyle('headercell',parent=center,fontSize=6,leading=7)
    rows=[[p(x,center) for x in top],[p(x,header_cell) for x in sub]]
    for x in r['rows']:
        name=x['subject']+(' - '+x['subsubject'] if x['subsubject'] else '')
        vals=[p(name),p(mark(x['credits']),center)]
        for t in range(1,4):
            prefix=f'term{t}'; vals += [p(mark(x.get(prefix+'_'+k)),center) for k in keys]+[p(mark(x.get(prefix)),center),p(x.get(prefix+'_grade'),center)]
        vals += [p(mark(x.get('source_annual_mark')),center),p(x.get('source_annual_grade'),center),p(' — '.join(v for v in (x.get('teacher'),x.get('comment')) if v))]; rows.append(vals)
    for label,avg in [('Average',r['averages'])]:
        if avg is None: continue
        vals=[p(label),p(' / '.join(mark(r['term_credits'][t]) for t in ('term1','term2','term3')) if len(set(r.get('term_credits',{}).values()))>1 else mark(r.get('term_credits',{}).get('term1',r['credits'])),center)]
        for t in range(1,4): vals += [p('')]*len(keys)+[p(mark(avg.get(f'term{t}')),center),p(grade(avg.get(f'term{t}')),center)]
        vals += [p(mark(avg.get('final')),center),p(grade(avg.get('final')),center),p('')]; rows.append(vals)
    widths=[125,28]+([40,47,32,28] if is50 else [38,32,43,25,25])*3+[30,30,138]
    # fit inside landscape frame
    widths=[w*790/sum(widths) for w in widths]
    ts=[('GRID',(0,0),(-1,-1),.35,colors.HexColor('#84948b')),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3),('LEFTPADDING',(0,0),(-1,-1),2),('RIGHTPADDING',(0,0),(-1,-1),2),('BACKGROUND',(0,0),(-1,1),colors.HexColor('#e4eae5')),('SPAN',(0,0),(0,1)),('SPAN',(1,0),(1,1)),('SPAN',(last,0),(last,1)),('SPAN',(annual,0),(annual+1,0))]
    for t,c in enumerate(('#dcefe2','#fff0d7','#e8e3d8')):
        start=2+t*n; ts.extend([('SPAN',(start,0),(start+n-1,0)),('BACKGROUND',(start,0),(start+n-1,-1),colors.HexColor(c))])
    ts.append(('BACKGROUND',(0,-1),(-1,-1),colors.HexColor('#dce7ed')))
    table=Table(rows,colWidths=widths,repeatRows=2);table.setStyle(TableStyle(ts));story.extend([table,Spacer(1,7)])
    if is50:
        attendance=r.get('attendance',{})
        values=[]
        for t in range(1,4):
            v=attendance.get(f'term{t}'); values.append('' if v is None else format(Decimal(str(v)).normalize(),'f')+'%')
        att=Table([[p('Class Attendance'),*[p(f'Term {t}: {v}',center) for t,v in enumerate(values,1)]]],colWidths=[160,210,210,210])
        att.setStyle(TableStyle([('GRID',(0,0),(-1,-1),.35,colors.HexColor('#84948b')),('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#e4eae5'))]))
        story.extend([att,Spacer(1,5)])
    story.extend([Spacer(1,12),Table([[p('________________________',center),p('________________________',center)],[p('Director of Studies' if r.get('assessment_format') else 'Class Teacher',center),p('Head Teacher' if r.get('assessment_format') else 'School Principal',center)]],colWidths=[395,395])])
    doc.build(story,onFirstPage=grading_footer,onLaterPages=grading_footer);return buffer.getvalue()

def metadata_standard_pdf(student,r,transcript=False):
    buffer=BytesIO(); doc=SimpleDocTemplate(buffer,pagesize=A4,leftMargin=25,rightMargin=25,topMargin=25,bottomMargin=55)
    body=ParagraphStyle('body',fontName='Helvetica',fontSize=8,leading=10)
    center=ParagraphStyle('center',parent=body,alignment=TA_CENTER)
    title=ParagraphStyle('title',parent=center,fontName='Helvetica-Bold',fontSize=13,leading=16)
    def p(v,style=body): return Paragraph(escape('' if v is None else str(v)),style)
    assets=Path(__file__).parent/'historical_assets'
    logos=[Image(str(assets/n),width=45,height=45,kind='proportional') for n in ('asyv.png','lfhs.png')]
    header=Table([[logos[0],[p('LIQUIDNET FAMILY HIGH SCHOOL',title),p('Agahozo-Shalom Youth Village',center),p('ACADEMIC TRANSCRIPT' if transcript else 'ANNUAL REPORT CARD',title)],logos[1]]],colWidths=[55,420,55])
    story=[header,Spacer(1,14),p(f"Student: {student['name']}  |  Registration: {student['registration']}"),p(f"Cohort: {student['cohort']}  |  Class: {r['class_name']}  |  Academic year: {r['year']}"),Spacer(1,10)]
    teacher=any(x.get('teacher') for x in r['rows']); comment=any(x.get('comment') for x in r['rows'])
    labels=['Subject / subsubject','Credits','Term 1','Term 2','Term 3','Original annual mark','Calculated annual mark']+(['Teacher'] if teacher else [])+(['Comment'] if comment else [])
    rows=[[p(v,center) for v in labels]]
    for x in r['rows']:
        name=x['subject']+(' - '+x['subsubject'] if x['subsubject'] else '')
        rows.append([p(name),p(mark(x['credits']),center)]+[p(' '.join(filter(None,[mark(x.get(k)),grade(x.get(k),x.get(k+'_grade') if k.startswith('term') else x.get('source_annual_grade') if k=='source_annual_mark' else None)])),center) for k in ('term1','term2','term3','source_annual_mark','final')]+([p(x.get('teacher'))] if teacher else [])+([p(x.get('comment'))] if comment else []))
    for label,avg,original in [('Average',r['averages'],False)]:
        if avg is None: continue
        rows.append([p(label),p(mark(r['credits']),center)]+[p(mark(avg.get(k)),center) for k in ('term1','term2','term3')]+[p(mark(avg.get('final')) if original else '',center),p('' if original else mark(avg.get('final')),center)]+[p('')]*(int(teacher)+int(comment)))
    widths=[120,32,35,35,35,50,50]+([75] if teacher else [])+([100] if comment else []); widths=[w*530/sum(widths) for w in widths]
    table=Table(rows,colWidths=widths,repeatRows=1);table.setStyle(TableStyle([('GRID',(0,0),(-1,-1),.35,colors.HexColor('#84948b')),('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e4eae5')),('BACKGROUND',(0,-1),(-1,-1),colors.HexColor('#dce7ed')),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4),('LEFTPADDING',(0,0),(-1,-1),3),('RIGHTPADDING',(0,0),(-1,-1),3)]))
    story.extend([table,Spacer(1,20),Table([[p('________________________',center),p('________________________',center)],[p('Director of Studies',center),p('Head Teacher',center)]],colWidths=[265,265])]); doc.build(story,onFirstPage=grading_footer,onLaterPages=grading_footer); return buffer.getvalue()


def mixed_pdf(standard,student,reports,transcript=False):
    reports=[r for r in reports if r.get('rows')]
    if not reports: raise ValueError('No historical report cards available.')
    if not any(r.get('progressive') or r.get('assessment_format') for r in reports):
        return standard(student,reports,transcript=transcript)
    def render(r):
        if r.get('progressive'): return progressive_pdf(student,r,transcript)
        if r.get('assessment_format')=='standard': return metadata_standard_pdf(student,r,transcript)
        return standard(student,[r],transcript=transcript)
    if len(reports)==1: return render(reports[0])
    from pypdf import PdfReader,PdfWriter
    writer=PdfWriter()
    for r in reports:
        for page in PdfReader(BytesIO(render(r))).pages: writer.add_page(page)
    out=BytesIO();writer.write(out);return out.getvalue()
