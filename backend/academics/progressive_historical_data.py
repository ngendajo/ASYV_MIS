from decimal import Decimal
from pathlib import Path
from functools import lru_cache
import json
from .models import HistoricalSubjectMark

FIELDS=['source_annual_mark','source_annual_grade']+[f'term{t}_{k}' for t in range(1,4) for k in ('classwork','class_culture','final_exam','grade')]
@lru_cache(maxsize=1)
def source():
    return {(str(x['year']),x['registration']):x for x in json.loads(Path(__file__).with_name('imena_printed_averages.json').read_text(encoding='utf-8'))}

def enrich(enrollment,r):
    marks=list(HistoricalSubjectMark.objects.filter(enrollment=enrollment).select_related('class_subject__subject','class_sub_subject__sub_subject'))
    progressive=any(getattr(m,f,None) is not None and getattr(m,f,None)!='' for m in marks for f in FIELDS if f not in ('source_annual_mark','source_annual_grade'))
    imena=enrollment.student.family.grade.name.strip().casefold()=='imena'
    if not (progressive or imena): return r
    indexed={(m.class_subject.subject.name,m.class_sub_subject.sub_subject.name if m.class_sub_subject else ''):m for m in marks}
    if len(indexed)!=len(marks): raise ValueError('Duplicate historical mark identities')
    for row in r['rows']:
        m=indexed.get((row['subject'],row['subsubject'] or ''))
        if m is None: continue
        for f in FIELDS: row[f]=getattr(m,f)
        row['final']=sum((row[k] or Decimal(0) for k in ('term1','term2','term3')),Decimal(0))/3
    total=sum((Decimal(str(x['credits'] or 0)) for x in r['rows']),Decimal(0))
    r['credits']=total
    r['averages']={k:sum(((x[k] or Decimal(0))*Decimal(str(x['credits'] or 0)) for x in r['rows']),Decimal(0))/total if total else None for k in ('term1','term2','term3','final')}
    r['progressive']=progressive
    if imena:
        a=source().get((str(r['year']),str(enrollment.student.user.reg_number).strip()))
        if a is None: raise ValueError('Missing Imena original average archive')
        r['printed_averages']={k:Decimal(a[v]) if a.get(v) not in (None,'') else None for k,v in [('term1','term1'),('term2','term2'),('term3','term3'),('final','annual')]}
    return r

# ASYV_ISONGA_METADATA_V1
_legacy_enrich = enrich

def enrich(enrollment, r):
    from .models import HistoricalReportMetadata
    meta = HistoricalReportMetadata.objects.filter(enrollment=enrollment).first()
    if meta is None:
        return _legacy_enrich(enrollment, r)
    fmt = meta.assessment_format
    if fmt not in ('standard','progressive_40_10_50','progressive_50_50'):
        raise ValueError('Unknown historical assessment format: '+str(fmt))
    marks = list(HistoricalSubjectMark.objects.filter(enrollment=enrollment).select_related('class_subject__subject','class_sub_subject__sub_subject'))
    indexed = {(m.class_subject.subject.name, m.class_sub_subject.sub_subject.name if m.class_sub_subject else ''):m for m in marks}
    if len(indexed)!=len(marks):
        raise ValueError('Inconsistent historical mark identities')
    for row in r['rows']:
        m=indexed.get((row['subject'],row['subsubject'] or ''))
        if m is None: continue
        for f in FIELDS: row[f]=getattr(m,f)
        row['final']=sum((row[k] if row[k] is not None else Decimal(0) for k in ('term1','term2','term3')),Decimal(0))/3
    total=sum((Decimal(str(x['credits'] or 0)) for x in r['rows']),Decimal(0))
    r['credits']=total
    r['averages']={k:sum(((x[k] or Decimal(0))*Decimal(str(x['credits'] or 0)) for x in r['rows']),Decimal(0))/total if total else None for k in ('term1','term2','term3','final')}
    r['assessment_format']=fmt
    r['progressive']=fmt!='standard'
    r['printed_averages']={k:getattr(meta,v) for k,v in [('term1','source_term1_average'),('term2','source_term2_average'),('term3','source_term3_average'),('final','source_annual_average')]}
    r['attendance']={f'term{t}':getattr(meta,f'term{t}_attendance') for t in range(1,4)}
    return r
