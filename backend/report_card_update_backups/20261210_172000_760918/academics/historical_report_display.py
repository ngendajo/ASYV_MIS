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
