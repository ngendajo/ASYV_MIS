
import re
from collections import Counter

FIELDS={'name':'name','student name':'name','teacher name':'name','registration number':'reg','reg number':'reg','gender':'gender','grade':'grade','grade name':'grade','cohort':'grade','class':'class_name','family':'family','department':'department','position':'position'}
def parse_command(text):
    s=' '.join(text.casefold().strip().rstrip('?.!').split())
    m=re.fullmatch(r'(?:sort|arrange)(?: them)? by (.+?)(?: (ascending|descending|asc|desc)(?: order)?)?',s)
    if m and m[1] in FIELDS: return ('sort',FIELDS[m[1]],m[2] in ('descending','desc'))
    m=re.fullmatch(r'(?:group(?: them)?|count(?: them)?|show counts) by (.+)',s)
    if m and FIELDS.get(m[1]) in {'gender','grade','class_name','family','department','position'}: return ('group',FIELDS[m[1]],False)
    m=re.fullmatch(r'show (?:the )?(?:first|top) ([1-9][0-9]{0,2})(?: rows)?',s)
    if m and 'top' not in s: return ('first',int(m[1]),False)
    if s in ('add grand total','add grand totals','include totals','show totals','count them'): return ('total',None,False)
    return None

def transform(data,command):
    t=data.get('structured_table') if isinstance(data,dict) else None
    if not isinstance(t,dict): return data
    cols=t.get('columns'); records=t.get('records')
    if not isinstance(cols,list) or not isinstance(records,list) or not all(isinstance(r,dict) for r in records): return data
    if any(not isinstance(c,dict) or 'key' not in c for c in cols): return data
    op,key,desc=command; keys={c['key'] for c in cols}
    if op in ('sort','group') and key not in keys:
        return {'mode':'live','message':'Add the requested field to your report first, then repeat the instruction.'}
    out=dict(data); table=dict(t); out['structured_table']=table
    if op=='sort':
        known=[r for r in records if r.get(key) not in (None,'','Not recorded','Not assigned')]; missing=[r for r in records if r.get(key) in (None,'','Not recorded','Not assigned')]
        table['records']=sorted(known,key=lambda r:str(r[key]).casefold(),reverse=desc)+missing
        summary=f'{len(records)} report rows sorted by {key} '+('descending.' if desc else 'ascending.')
    elif op=='first':
        table['records']=records[:key]; summary=f'Showing {len(table["records"])} of {len(records)} report rows in existing order.'
    elif op=='group':
        counts=Counter(str(r.get(key) or 'Not recorded') for r in records)
        label=next(c.get('label',key) for c in cols if c['key']==key)
        table['columns']=[{'key':key,'label':label},{'key':'count','label':'Count'}]
        table['records']=[{key:k,'count':v} for k,v in sorted(counts.items(),key=lambda p:(-p[1],p[0].casefold()))]
        out['rows']=[]; out['unit']='records'; summary=f'{len(records)} report rows in {len(counts)} groups. Multiple assignments shown together remain one category.'
    else:
        table['columns']=[{'key':'label','label':'Measure'},{'key':'count','label':'Count'}]; table['records']=[{'label':'Total report rows','count':len(records)}]; out['rows']=[];out['unit']='records'; summary=f'Total: {len(records)} report rows.'
    out['message']=summary; out['title']=str(data.get('title','Directory'))+' — '+{'sort':'sorted','group':'grouped counts','first':'first rows','total':'total'}[op]
    narrative=dict(data.get('narrative') or {}); narrative.update(summary=summary,findings=[summary],recommendations=[]);out['narrative']=narrative
    return out

# Phase 21.4.8 mathematical operations
import math
import statistics
_original_parse = parse_command
_original_transform = transform
NUMERIC_FIELDS = {
    'count':'count', 'counts':'count', 'student count':'count',
    'total students':'total', 'total':'total', 'boys':'boys', 'girls':'girls',
    'quantity':'quantity', 'assessment quantity':'quantity',
    'value':'value', 'percentage':'percentage', 'completion':'completion',
}
GROUP_FIELDS = {k:v for k,v in FIELDS.items() if v in {'gender','grade','class_name','family','department','position'}}

def parse_command(text):
    s = ' '.join(text.casefold().strip().rstrip('?.!').split())
    m = re.fullmatch(r'(?:show )?(?:the )?(top|bottom) ([1-9][0-9]{0,2}) (grades?|cohorts?|classes|families|departments?|positions?|genders?)(?: by (?:student |staff |teacher |record )?count)?',s)
    if m:
        group={'grades':'grade','grade':'grade','cohorts':'grade','cohort':'grade','classes':'class_name','families':'family','departments':'department','department':'department','positions':'position','position':'position','genders':'gender','gender':'gender'}[m[3]]
        return ('math_rank',(group,int(m[2])),m[1]=='bottom')
    m = re.fullmatch(r'(?:show |calculate )?(?:the )?(?:percentages?|percentage distribution|proportions?) by (.+)',s)
    if m and m[1] in GROUP_FIELDS:return ('math_percent',GROUP_FIELDS[m[1]],False)
    m = re.fullmatch(r'(?:show |calculate )?(?:the )?(sum|average|mean|median|minimum|maximum|min|max) (?:of )?(.+?)(?: by (.+))?',s)
    if m and m[2] in NUMERIC_FIELDS and (not m[3] or m[3] in GROUP_FIELDS):
        return ('math_aggregate',(m[1],NUMERIC_FIELDS[m[2]],GROUP_FIELDS.get(m[3])),False)
    m = re.fullmatch(r'compare (?:them )?by (.+)',s)
    if m and m[1] in GROUP_FIELDS:return ('math_percent',GROUP_FIELDS[m[1]],False)
    return _original_parse(text)

def _math_error(message):
    return {'mode':'live','message':message}

def _number(value):
    # Do not treat booleans, numeric-looking identifiers or missing strings as numbers.
    if isinstance(value,bool) or not isinstance(value,(int,float)):return None
    try:return value if math.isfinite(value) else None
    except (OverflowError,ValueError):return None

def _group_label(value):
    return 'Not recorded' if value is None or value=='' else str(value)

def transform(data,command):
    if not command or not command[0].startswith('math_'):
        return _original_transform(data,command)
    t=data.get('structured_table') if isinstance(data,dict) else None
    if not isinstance(t,dict):return _math_error('Open a compatible structured directory first.')
    cols=t.get('columns'); records=t.get('records')
    if not isinstance(cols,list) or not isinstance(records,list) or not all(isinstance(r,dict) for r in records) or not all(isinstance(c,dict) and isinstance(c.get('key'),str) for c in cols):return _math_error('The previous report has no compatible table.')
    keys={c['key']:c.get('label',c['key']) for c in cols}
    op,arg,reverse=command
    rows=[]; outcols=[]; unit='records'
    if op in ('math_rank','math_percent'):
        group,n=arg if op=='math_rank' else (arg,None)
        if group not in keys:return _math_error('Add the grouping field to the original directory first.')
        counts=Counter(_group_label(r.get(group)) for r in records)
        ordered=sorted(counts.items(),key=lambda p:(p[1] if reverse else -p[1],p[0].casefold()))
        if n is not None:ordered=ordered[:n]
        outcols=[{'key':group,'label':keys[group]},{'key':'count','label':'Record count'},{'key':'share','label':'Share (%)'}]
        rows=[{group:k,'count':v,'share':round(100*v/len(records),2)} for k,v in ordered]
        summary=f'{len(records)} source report rows; {len(counts)} groups; {len(rows)} groups displayed. Shares use all source rows as denominator.'
        chart=[{'label':r[group],'value':r['count']} for r in rows]
    else:
        method,field,group=arg
        if field not in keys or (group and group not in keys):return _math_error('The requested numeric or grouping field is not in the original report. Add it first.')
        groups={}
        for r in records:groups.setdefault(_group_label(r.get(group)) if group else 'All records',[]).append(_number(r.get(field)))
        fn={'sum':sum,'average':statistics.mean,'mean':statistics.mean,'median':statistics.median,'minimum':min,'min':min,'maximum':max,'max':max}[method]
        outcols=[{'key':'label','label':keys[group] if group else 'Scope'},{'key':'value','label':method.title()+' of '+keys[field]},{'key':'valid','label':'Numeric records'},{'key':'missing','label':'Missing/non-numeric'}]
        for label,values in sorted(groups.items()):
            valid=[v for v in values if v is not None]
            val=fn(valid) if valid else None
            if val is not None and not _number(val) and val!=0:val=None
            rows.append({'label':label,'value':round(val,6) if val is not None else None,'valid':len(valid),'missing':len(values)-len(valid)})
        chart=[{'label':r['label'],'value':r['value']} for r in rows if r['value'] is not None]
        summary=f'{method.title()} of {keys[field]} across {len(records)} source report rows. Missing and non-numeric cells are excluded; empty groups are not zero.'
        unit=keys[field]
    out=dict(data); out['structured_table']={'columns':outcols,'records':rows};out['rows']=chart[:150];out['unit']=unit
    out['title']=str(data.get('title','Directory'))+' — '+('group ranking' if op=='math_rank' else 'group distribution' if op=='math_percent' else 'numeric aggregation')
    out['message']=summary
    narrative=dict(data.get('narrative') or {});narrative.update(summary=summary,findings=[summary],recommendations=[])
    limits=narrative.get('limitations',[]);limits=limits if isinstance(limits,list) else [str(limits)]
    narrative['limitations']=limits+['Calculations use returned source rows, not necessarily the complete database population. Multiple assignments in one cell remain one category. Do not aggregate overlapping groups as unique people.']
    out['narrative']=narrative
    return out
