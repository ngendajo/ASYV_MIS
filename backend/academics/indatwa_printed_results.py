# Indatwa archival printed results; no changes to database marks.
import json
from functools import lru_cache
from pathlib import Path
from decimal import Decimal
from rest_framework.exceptions import ValidationError

@lru_cache(maxsize=1)
def source():
    return json.loads(Path(__file__).with_name('indatwa_printed_results.json').read_text(encoding='utf-8'))

def dec(x):
    return Decimal(x) if x is not None else None

def apply_printed(enrollment, result):
    if enrollment.student.family.grade.name.strip().casefold() != 'indatwa':
        return result
    key = str(result['year'])+'|'+str(enrollment.student.user.reg_number).strip().casefold()
    record = source().get(key)
    if record is None:
        raise ValidationError('No original Indatwa report-card source for this enrollment.')
    rows = result['rows']
    keys = [r['subject'].strip().casefold()+'|'+(r['subsubject'] or '').strip().casefold() for r in rows]
    if len(keys)!=len(set(keys)) or set(keys)!=set(record['rows']):
        raise ValidationError('Indatwa subject list differs from the original report-card source.')
    for key2, row in zip(keys, rows):
        raw = record['rows'][key2]
        if any(row[t] != dec(raw[i]) for i,t in enumerate(('term1','term2','term3'))):
            raise ValidationError('Indatwa term marks differ from the archived source; review before printing.')
        if row['credits'] != dec(raw[4]) and not (key=='2011|20145' and key2=='geography|' and row['credits']==Decimal(2) and dec(raw[4])==0):
            raise ValidationError('Indatwa credits differ from archived source; review before printing.')
    for key2,row in zip(keys,rows):
        raw=record['rows'][key2]
        row['final']=dec(raw[3]);row['credits']=dec(raw[4])
    result['credits']=dec(record['credits'])
    result['averages']={k:dec(v) for k,v in zip(('term1','term2','term3','final'),record['averages'])}
    result['incomplete']=any(v is None for v in result['averages'].values())
    result['printed_source']=True
    result['source_page']=record['page']
    return result
