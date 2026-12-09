from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from functools import lru_cache
import json

TERMS=('term1','term2','term3')
ZERO=Decimal(0)
def dec(v): return Decimal(str(v)) if v is not None else None
def round2(v): return v.quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
@lru_cache(maxsize=4)
def archive(cohort):
    path=Path(__file__).with_name(cohort+'_printed_results.json')
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}

def apply_policy(enrollment,result):
    cohort=enrollment.student.family.grade.name.strip().casefold()
    key=str(result['year'])+'|'+str(enrollment.student.user.reg_number).strip().casefold()
    source=archive(cohort).get(key) if cohort in {'imbuto','indatwa','ingenzi','ishema','icyizere'} else None
    # Preserve only the two documented individual credit exceptions, not obsolete archived averages.
    exceptions={('imbuto','2012|101716','french|'):Decimal(0),('indatwa','2011|20145','geography|'):Decimal(0)}
    rows=result['rows']
    for row in rows:
        name=row['subject'].strip().casefold()+'|'+(row['subsubject'] or '').strip().casefold()
        if (cohort,key,name) in exceptions:
            row['credits']=exceptions[cohort,key,name]
    # Include expected curriculum subjects with no mark row at all. Avoid double-counting parent subjects.
    from .models import ClassSubject, ClassSubSubject
    existing={(r['subject'].strip().casefold(),(r['subsubject'] or '').strip().casefold()) for r in rows}
    for cs in ClassSubject.objects.filter(academic_class=enrollment.academic_class).select_related('subject'):
        subs=list(ClassSubSubject.objects.filter(class_subject=cs).select_related('sub_subject'))
        options=[(s.sub_subject.name,s.credits) for s in subs] if subs else [('',cs.credits)]
        for sub,credits in options:
            name=(cs.subject.name.strip().casefold(),sub.strip().casefold())
            if name in existing or credits is None or credits<=0: continue
            if sub and (name[0],'') in existing: continue
            rows.append(dict(subject=cs.subject.name,subsubject=sub,credits=credits,term1=None,term2=None,term3=None,teacher='',comment='',final=None))
            existing.add(name)
    result['original_printed_results']=source
    result['printed_source']=False
    missing=sum(row[t] is None for row in rows for t in TERMS)
    for row in rows:
        row['final']=round2(sum((dec(row[t]) or ZERO for t in TERMS),ZERO)/3)
    unknown=any(r['credits'] is None for r in rows)
    total=sum((dec(r['credits']) or ZERO for r in rows),ZERO)
    averages={t:None for t in (*TERMS,'final')}
    if total and not unknown:
        for t in TERMS:
            averages[t]=round2(sum(((dec(r[t]) or ZERO)*dec(r['credits']) for r in rows),ZERO)/total)
        averages['final']=round2(sum(((sum((dec(r[t]) or ZERO for t in TERMS),ZERO)/3)*dec(r['credits']) for r in rows),ZERO)/total)
    result.update(credits=None if unknown else total,averages=averages,incomplete=bool(missing or unknown or not total),missing_term_marks=missing,average_policy='missing_marks_count_as_zero')
    return result
