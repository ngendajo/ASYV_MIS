"""Evaluate authorized reports only; never query the database."""
import json
import logging
from pathlib import Path
from math import isfinite

DEFAULTS = {'teacher_reporting_min_percent': 100, 'curriculum_min_percent': None,
            'school_attendance_min_percent': None, 'family_attendance_min_percent': None,
            'leap_attendance_min_percent': None, 'overdue_loans_max': 0}
CONFIG = Path(__file__).with_name('asyv_alert_policy.json')
RULES = {
    'weekly reporting completeness by teacher': ('teacher_reporting_min_percent','below','Verify expected weeks and follow up with the relevant HoD.'),
    'academic department reporting completeness': ('teacher_reporting_min_percent','below','Review outstanding teacher-week reports with department heads.'),
    'teacher reporting comparison by week': ('teacher_reporting_min_percent','below','Check the completed-week calendar and submission records.'),
    'school attendance by academic level': ('school_attendance_min_percent','below','Verify the current roster and absence recording before follow-up.'),
    'family attendance by cohort': ('family_attendance_min_percent','below','Review recorded absences with Student Life; this is a cohort aggregate.'),
    'leap attendance by program type': ('leap_attendance_min_percent','below','Check scheduled participation and absence records with LEAP leads.'),
    'overdue loans': ('overdue_loans_max','above','Reconcile return records and arrange follow-up with the librarian.'),
}
for group in ('subject','class','teacher','level'):
    RULES['recorded curriculum completion by '+group]=('curriculum_min_percent','below','Compare full-year coverage with dated teaching plans; this is not proof of delay.')

def numeric(v):
    return type(v) in (int,float) and isfinite(v)

def validate(policy):
    if not isinstance(policy,dict) or set(policy)!=set(DEFAULTS):
        raise ValueError('Policy must contain exactly the documented keys.')
    for k,v in policy.items():
        if v is None: continue
        if not numeric(v) or v<0 or (k.endswith('_percent') and v>100) or (k.endswith('_max') and int(v)!=v):
            raise ValueError('Invalid threshold: '+k)
    return policy

def load_policy():
    return validate(json.loads(CONFIG.read_text(encoding='utf-8')))

def evaluate(data, policy):
    if not isinstance(data,dict) or data.get('mode')!='live' or not data.get('period'): return []
    rule=RULES.get(str(data.get('title','')).strip().casefold())
    if not rule: return []
    key,direction,action=rule; target=policy[key]
    if target is None: return []
    percent=key.endswith('_percent')
    if str(data.get('unit','')).casefold() not in (('%','percent') if percent else ('loans',)): return []
    rows=data.get('rows')
    if not isinstance(rows,list) or not 0<len(rows)<=150: return []
    alerts=[]
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('label'),str): continue
        v=r.get('value')
        if not numeric(v) or v<0: continue
        if percent:
            n,d=r.get('numerator'),r.get('denominator')
            if not numeric(n) or not numeric(d) or not 0<=n<=d or d<=0 or abs(v-100*n/d)>0.011: continue
            # Compare the underlying ratio, not the rounded display value.
            measure=100*n/d
        else:
            if int(v)!=v: continue
            measure=v
        if not (measure<target if direction=='below' else measure>target): continue
        alerts.append(dict(label=r['label'],value=v,threshold=target,direction=direction,metric=key,action=action))
    return alerts

def enrich(data, policy):
    if not isinstance(data,dict): return
    if isinstance(data.get('reports'),list):
        for child in data['reports']: enrich(child,policy)
    alerts=evaluate(data,policy)
    if not alerts: return
    data['performance_alerts']=alerts
    narrative=data.get('narrative')
    if not isinstance(narrative,dict): return
    findings=narrative.get('findings'); recs=narrative.get('recommendations')
    if not isinstance(findings,list) or not isinstance(recs,list): return
    def add(lst,s):
        if s not in lst: lst.append(s)
    add(findings,f'Performance alerts: {len(alerts)} displayed groups meet the configured alert condition. Period: {data["period"]}.')
    for a in alerts[:10]:
        suffix='%' if a['metric'].endswith('_percent') else ' loans'
        add(findings,f'Alert — {a["label"]}: {a["value"]:g}{suffix}; configured threshold {a["threshold"]:g}{suffix} ({a["direction"]}).')
        add(recs,a['action'])
    if len(alerts)>10: add(findings,f'{len(alerts)-10} additional matching groups are in the report data.')
    add(recs,'Verify source coverage and calendar exceptions before taking action. Alerts are review prompts, not disciplinary findings.')

def apply(data):
    try: policy=load_policy()
    except (OSError,ValueError,TypeError):
        logging.getLogger(__name__).warning('ASYV alert policy unavailable or invalid; alerts skipped.')
        return
    enrich(data,policy)
