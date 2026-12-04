"""Strict two-period comparisons for authorized, existing metrics."""
import re
import math

ALIASES = {
 'clinic visits':'clinic', 'clinic activity':'clinic', 'public health activities':'public_health',
 'crc activities':'crc', 'school attendance':'attendance', 'family attendance':'family',
 'student life attendance':'family', 'leap attendance':'leap_attendance',
 'teacher reporting':'lfhs_coverage', 'teacher reporting coverage':'lfhs_coverage',
 'assessments':'lfhs_assessments', 'assessment quantities':'lfhs_assessments',
 'notebook checks':'lfhs_notebooks', 'notebook checking':'lfhs_notebooks',
 'hod reports':'lfhs_hod', 'academic reporting activities':'lfhs_activities',
}

def plan(text, split, dated, prompts, allowed):
    text=' '.join(text.casefold().strip().rstrip('?.!').split())
    if not text.startswith('compare '): return None
    body=text[8:]
    names=dict(ALIASES)
    for k,p in prompts.items():
        base,_=split(p.casefold())
        names[base.removeprefix('show ').removeprefix('compare ')]=k
    for name in sorted(names,key=len,reverse=True):
        if not body.startswith(name+' '): continue
        key=names[name]
        tail=body[len(name):].strip()
        tail=re.sub(r'^(?:for|in|during|between) ','',tail)
        candidates=[]
        for m in re.finditer(r'\s+(?:and|versus|vs\.?|to)\s+',tail):
            a,b=tail[:m.start()].strip(),tail[m.end():].strip()
            ba,pa=split('metric '+a); bb,pb=split('metric '+b)
            if ba==bb=='metric' and pa and pb: candidates.append((pa,pb))
        if not candidates: return None # preserve existing single-period Compare prompts
        if len(candidates)!=1: raise ValueError('Specify exactly two unambiguous reporting periods.')
        if key not in allowed: raise PermissionError('This topic is outside your authorized analytics scope.')
        if key not in dated: raise ValueError('Historical comparisons are not supported for this metric.')
        return key,*candidates[0]
    return None

def valid(v): return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>=0

def metric(key,data):
    rows=data.get('rows',[])
    if not rows or any(not valid(r.get('value')) for r in rows): return None
    if key=='lfhs_coverage':
        vals={r['label']:r['value'] for r in rows}
        if len(rows)!=2 or set(vals)!={'Reported','Yet to report'}: return None
        n=vals['Reported']; d=sum(vals.values())
        return (100*n/d,'%',n,d) if d else None
    if data.get('attendance_total'):
        t=data['attendance_total']; n=t['numerator']; d=t['denominator']
        return (100*n/d,'%',n,d) if d else None
    if data.get('unit')=='%':
        if not all(valid(r.get('numerator')) and valid(r.get('denominator')) and r['numerator']<=r['denominator'] for r in rows): return None
        n=sum(r['numerator'] for r in rows); d=sum(r['denominator'] for r in rows)
        return (100*n/d,'%',n,d) if d else None
    if key not in {'clinic','public_health','crc','lfhs_assessments','lfhs_notebooks','lfhs_hod','lfhs_activities'}: return None
    return (sum(r['value'] for r in rows),data.get('unit','records'),None,None)

def comparison(key, first, second, p1, p2, output):
    a,b=metric(key,first),metric(key,second)
    scope=lambda p:f'{p[0]} to {p[1]}'
    note='Recorded data only. Missing rows are not assumed to be zero. Weekly reports can overlap period boundaries. Historical eligibility and recording methods follow the existing analytics.'
    findings=[]; rows=[]
    if a is None or b is None or a[1]!=b[1]:
        findings.append('Comparable totals or verified denominators are unavailable for one or both periods; no change calculated.')
    else:
        x,u,n,d=a; y,_,n2,d2=b
        rows=[{'label':scope(p1),'value':round(x,2)},{'label':scope(p2),'value':round(y,2)}]
        findings.append(f'First period: {x:.2f} {u}; second period: {y:.2f} {u}.')
        findings.append(f'Change from first to second: {y-x:+.2f} '+('percentage points.' if u=='%' else u+'.'))
        findings.append(f'Relative change: {(y-x)/x*100:+.2f}%.' if x else 'Relative change undefined because the first period is zero.')
        if u=='%':
            findings.append(f'Denominators: {n:g}/{d:g} and {n2:g}/{d2:g}.')
            if min(d,d2)<30: findings.append('Small recorded denominator; interpret cautiously.')
        if (p1[1]-p1[0])!=(p2[1]-p2[0]): findings.append('Periods have different lengths; raw counts are not directly comparable as rates.')
    return {'mode':'live','title':'Historical comparison: '+key.replace('lfhs_','').replace('_',' '),'period':scope(p1)+' versus '+scope(p2),'rows':rows,'unit':a[1] if a and b and a[1]==b[1] else '', 'message':note,'source':'Existing authorized ASYV analytics','output':output,'narrative':{'summary':findings[0],'findings':findings[1:],'recommendations':['Verify recording completeness and reporting schedules before interpreting changes.'],'limitations':note}}

def run(key,s1,s2,output,resolve,academic,compute,narrative,connection,transaction):
    p1,p2=resolve(s1),resolve(s2)
    if max(p1[0],p2[0])<=min(p1[1],p2[1]): raise ValueError('Choose two non-overlapping reporting periods.')
    reports=[]
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute('SET TRANSACTION READ ONLY')
            cur.execute("SET LOCAL statement_timeout = '8000ms'")
        for p in (p1,p2):
            data=academic.compute(key,p,{}) if key in academic.PROMPTS else compute(key,p,{})
            if 'title' in data and key not in academic.PROMPTS: data['narrative']=narrative(key,data)
            data['output']=output
            reports.append(data)
    summary=comparison(key,*reports,p1,p2,output)
    return {'mode':'live','title':'Historical performance comparison','period':summary['period'],'message':'Change is measured from the first requested period to the second.','reports':[summary,*reports],'output':output}

def selftest():
    from datetime import date
    def split(s):
        for v in ('last month','this month','last week','this week'):
            if s.endswith(' '+v): return s[:-len(v)-1],v
        return s,None
    allowed={'clinic','attendance','lfhs_coverage'}
    assert plan('compare clinic visits last month and this month',split,allowed,{},allowed)==('clinic','last month','this month')
    assert plan('compare school attendance last week',split,allowed,{},allowed) is None
    try: plan('compare clinic visits last month and this month',split,allowed,{},set())
    except PermissionError: pass
    else: raise AssertionError('authorization')
    assert metric('attendance',{'unit':'%','rows':[{'value':100,'numerator':1,'denominator':1},{'value':0,'numerator':0,'denominator':3}]})==(25.0,'%',1,4)
    assert metric('attendance',{'unit':'%','rows':[{'value':0,'numerator':0,'denominator':0}]}) is None
    assert metric('clinic',{'rows':[]}) is None
    p=(date(2026,10,1),date(2026,10,31),'October'); q=(date(2026,11,1),date(2026,11,30),'November')
    d=lambda x:{'unit':'visits','rows':[{'value':x}]}
    assert any('+25.00%' in f for f in comparison('clinic',d(40),d(50),p,q,'all')['narrative']['findings'])
    assert any('undefined' in f for f in comparison('clinic',d(0),d(50),p,q,'all')['narrative']['findings'])
    assert metric('lfhs_coverage',{'rows':[{'label':'Reported','value':20},{'label':'Yet to report','value':3}]})[2:]==(20,23)
    print('9 comparison checks passed.')
if __name__=='__main__': selftest()
