"""Report-only calculations; never changes imported data."""
from decimal import Decimal
from copy import deepcopy
TERMS = ('term1', 'term2', 'term3')

def number(v):
    return None if v is None or v == '' else Decimal(str(v))

def grade(v, original=None):
    if original and str(original).strip():
        return str(original).strip()
    v = number(v)
    if v is None: return ''
    return next((g for cutoff,g in ((80,'A'),(75,'B'),(70,'C'),(65,'D'),(60,'E'),(50,'S'),(0,'F')) if v >= cutoff), '')

def mean(values):
    values = [number(v) for v in values if number(v) is not None]
    return sum(values, Decimal(0))/len(values) if values else None

def calculate(r):
    for row in r['rows']:
        row['final'] = mean(row.get(t) for t in TERMS)
        for t in TERMS:
            row[t+'_grade'] = grade(row.get(t), row.get(t+'_grade'))
        if number(row.get('source_annual_mark')) is None:
            row['source_annual_mark'] = row['final']
        row['source_annual_grade'] = grade(row.get('source_annual_mark'), row.get('source_annual_grade'))
    av, credits = {}, {}
    for t in TERMS:
        rows = [x for x in r['rows'] if number(x.get(t)) is not None and (number(x.get('credits')) or 0)>0]
        parents = {x['subject'] for x in rows if x.get('subsubject')}
        rows = [x for x in rows if x.get('subsubject') or x['subject'] not in parents]
        total = sum((number(x['credits']) for x in rows), Decimal(0))
        credits[t] = total
        av[t] = sum((number(x[t])*number(x['credits']) for x in rows), Decimal(0))/total if total else None
    av['final'] = mean(av.values())
    r['averages'] = av
    r['term_credits'] = credits
    return r

def combine_ey(reports):
    # Input is ordered chronologically; final enrollment supplies class heading.
    r = deepcopy(reports[-1]); merged = {}; attendance = {}; dates = set()
    for report in reports:
        dates.update(report.get('release_dates', []))
        attendance.update({k:v for k,v in report.get('attendance', {}).items() if v is not None})
        for row in report['rows']:
            key = (row['subject'], row.get('subsubject') or '', number(row.get('credits')))
            if key not in merged: merged[key] = deepcopy(row); continue
            target = merged[key]
            for k,v in row.items():
                if v is None or v == '': continue
                if k in TERMS or any(k.startswith(t+'_') for t in TERMS):
                    if target.get(k) not in (None, '', v): raise ValueError('Conflicting EY assessment values')
                    target[k] = v
                elif k in ('source_annual_mark','source_annual_grade'):
                    target[k] = v
                elif k in ('teacher','comment') and v != target.get(k):
                    target[k] = ' / '.join(dict.fromkeys(filter(None,[target.get(k),v])))
    r.update(rows=list(merged.values()), attendance=attendance, release_dates=sorted(dates))
    return calculate(r)


def grading_table():
    """Compact grading legend placed immediately before signatures."""
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_CENTER
    from reportlab.platypus import Table, TableStyle, Paragraph
    title = Paragraph('Current grading system', ParagraphStyle('grading_title', fontName='Helvetica', fontSize=7, leading=9, alignment=TA_CENTER))
    table = Table([[title, '', '', '', '', '', '', ''],
                   ['Grade', 'A', 'B', 'C', 'D', 'E', 'S', 'F'],
                   ['Mark /100', '80-100', '75-<80', '70-<75', '65-<70', '60-<65', '50-<60', '0-<50']],
                  colWidths=[60]+[45]*7, rowHeights=[12,12,12], hAlign='CENTER')
    table.setStyle(TableStyle([('SPAN',(0,0),(-1,0)),
        ('FONTNAME',(0,1),(-1,1),'Helvetica-Bold'),
        ('FONTNAME',(0,2),(-1,2),'Helvetica'), ('FONTSIZE',(0,0),(-1,-1),7),
        ('ALIGN',(0,0),(-1,-1),'CENTER'), ('VALIGN',(0,0),(-1,-1),'MIDDLE'),
        ('TOPPADDING',(0,0),(-1,-1),0), ('BOTTOMPADDING',(0,0),(-1,-1),0),
        ('BACKGROUND',(0,1),(-1,1),colors.HexColor('#e4eae5')),
        ('GRID',(0,1),(-1,-1),0.35,colors.HexColor('#84948b'))]))
    return table
