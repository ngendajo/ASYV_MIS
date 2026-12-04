"""Descriptive evidence analysis of already authorized live reports."""
from math import isfinite

def number(x):
    return type(x) in (int, float) and isfinite(x)

def enrich(data):
    if not isinstance(data, dict): return data
    for child in data.get('reports', []) if isinstance(data.get('reports'), list) else []:
        enrich(child)
    if data.get('mode') != 'live' or not data.get('title') or not data.get('period'): return data
    rows = data.get('rows')
    if not isinstance(rows, list) or not rows or len(rows)>150: return data
    if not all(isinstance(r,dict) and isinstance(r.get('label'),str) and number(r.get('value')) for r in rows): return data
    title = data['title'].casefold(); unit = str(data.get('unit','')).strip()
    if unit == '%' and any(not 0 <= r['value'] <= 100 for r in rows): return data
    narrative = data.get('narrative')
    if not isinstance(narrative,dict): return data
    if not all(isinstance(narrative.get(k),list) for k in ('findings','recommendations')): return data
    findings = narrative['findings']; recs = narrative['recommendations']
    def add(target, text):
        if text not in target: target.append(text)
    def fmt(v): return f'{v:,.2f}'.rstrip('0').rstrip('.') if not float(v).is_integer() else f'{int(v):,}'
    def labels(v):
        names=[r['label'] for r in rows if r['value']==v]
        return ', '.join(names[:3]) + (f' (+{len(names)-3} others)' if len(names)>3 else '')
    values=[r['value'] for r in rows]; hi=max(values); lo=min(values)
    if len(rows)>1 and hi!=lo:
        suffix='%' if unit=='%' else (' '+unit if unit else '')
        gap=' percentage points' if unit=='%' else (' '+unit if unit else '')
        add(findings, f'Evidence comparison: {labels(hi)} ({fmt(hi)}{suffix}) versus {labels(lo)} ({fmt(lo)}{suffix}); gap {fmt(hi-lo)}{gap}.')
    if 'curriculum' in title and unit=='%':
        incomplete=sum(v<100 for v in values)
        add(findings,f'{incomplete} of {len(rows)} displayed groups have less than 100% recorded curriculum completion.')
        add(recs,'Compare remaining topics with dated teaching plans before identifying delays; check missing progress entries with department heads.')
    elif 'reporting' in title and unit=='%':
        add(findings,f'{sum(v==100 for v in values)} of {len(rows)} displayed groups have 100% recorded reporting completeness.')
        add(recs,'Check expected teacher-week obligations and draft submissions; agree on follow-up deadlines with the relevant HoDs.')
    elif 'assessment' in title and unit!='%':
        add(findings,f'{sum(v==0 for v in values)} of {len(rows)} displayed groups have zero recorded assessment quantity.')
        add(recs,'Reconcile reported quantities with teachers and approved assessment requirements; zero recorded quantity is not proof of no assessment.')
    elif 'attendance' in title and unit=='%':
        add(recs,'Review the lowest recorded attendance categories with the responsible team and verify roster and absence recording before interventions.')
    elif 'clinic' in title:
        add(recs,'Review visit recording coverage and service demand with Healthy Living; visit counts alone do not establish illness prevalence.')
    elif 'alumni' in title:
        add(recs,'Check missing education or employment histories and follow-up coverage before interpreting outcome differences.')
    elif 'leap' in title or 'program' in title or 'clubs' in title:
        add(recs,'Review participation with program leads alongside capacity, preferences and roster completeness; overlapping groups are not additive.')
    elif 'library' in title or 'overdue' in title:
        add(recs,'Reconcile loan and return records with the librarian before following up on outstanding items.')
    else:
        add(recs,'Verify record coverage and category definitions before using these figures for planning.')
    lim=narrative.get('limitations','')
    note='Additional analysis describes displayed records only; no causal inference, target breach or historical trend is assumed.'
    if isinstance(lim,str) and note not in lim: narrative['limitations']=(lim+' '+note).strip()
    return data
