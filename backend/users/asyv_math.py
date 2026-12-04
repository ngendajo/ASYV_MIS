"""Descriptive statistics, with explicit denominators and no generated SQL."""
import math
import statistics
import re


def number(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)


def summarize(data):
    rows=data.get('rows',[])
    if not rows or any(not number(r.get('value')) for r in rows):
        return ['No usable numerical rows; no statistics calculated.']
    values=[r['value'] for r in rows]
    unit=data.get('unit','')
    if data.get('attendance_total'):
        t=data['attendance_total']
        return [f"Overall attendance: {t['value']}% ({t['numerator']}/{t['denominator']} unique eligible students); {t['absent']} marked absent.", 'Current-roster absence-only KPI; check schedules and recording completeness.']
    if unit=='%':
        if all(number(r.get('numerator')) and number(r.get('denominator')) and 0<=r['numerator']<=r['denominator'] for r in rows):
            n=sum(r['numerator'] for r in rows); d=sum(r['denominator'] for r in rows)
            findings=[f'Weighted recorded rate: {100*n/d:.2f}% ({n:g}/{d:g}).'] if d else ['Rate undefined: denominator is zero.']
            if d and d<30: findings.append('Fewer than 30 recorded observations; interpret cautiously. This is a review threshold, not a statistical significance test.')
            findings.append('Recording completeness is unknown; unrecorded observations are not assumed present or absent.')
        else:
            findings=['No verified denominators: an overall weighted rate cannot be calculated.']
        return findings
    if unit=='teachers' and {r['label'] for r in rows}=={'Reported','Yet to report'} and len(rows)==2:
        n=sum(values); done=next(r['value'] for r in rows if r['label']=='Reported')
        return [f'Reporting coverage: {100*done/n:.2f}% ({done:g}/{n:g} eligible teachers).'] if n else ['Reporting coverage undefined: no eligible teachers.']
    findings=[f'Displayed categories: {len(values)}; median category value: {statistics.median(values):g} {unit}.']
    if len(values)>1:
        findings.append(f'Mean category value: {statistics.mean(values):.2f}; population standard deviation: {statistics.pstdev(values):.2f} {unit}. These describe category values, not individuals.')
        findings.append(f'Category range: {min(values):g} to {max(values):g} {unit}.')
    return findings


def enrich(data):
    if not isinstance(data,dict): return data
    if isinstance(data.get('reports'),list):
        data['reports']=[enrich(r) for r in data['reports']]
    elif 'rows' in data:
        narrative=data.setdefault('narrative',{})
        findings=narrative.setdefault('findings',[])
        for finding in summarize(data):
            if finding not in findings: findings.append(finding)
    return data


def selftest():
    assert '25.00%' in summarize({'unit':'%','rows':[{'value':100,'numerator':1,'denominator':1},{'value':0,'numerator':0,'denominator':3}]})[0]
    assert 'undefined' in summarize({'unit':'%','rows':[{'value':0,'numerator':0,'denominator':0}]})[0]
    assert 'cannot' in summarize({'unit':'%','rows':[{'value':90}]})[0]
    assert '86.96%' in summarize({'unit':'teachers','rows':[{'label':'Reported','value':20},{'label':'Yet to report','value':3}]})[0]
    assert 'No usable' in summarize({'rows':[]})[0]
    assert 'median category value: 2' in summarize({'unit':'items','rows':[{'value':1},{'value':3}]})[0]
    d={'reports':[{'rows':[{'value':1}],'unit':'items'}]}; enrich(d); enrich(d); assert len(d['reports'][0]['narrative']['findings'])==1
    assert 'undefined' in summarize({'unit':'teachers','rows':[{'label':'Reported','value':0},{'label':'Yet to report','value':0}]})[0]
    print('8/8 mathematical reasoning tests passed.')

if __name__=='__main__': selftest()
