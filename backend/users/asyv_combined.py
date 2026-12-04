"""Institutional report orchestration. Existing metrics, no generated SQL."""
import re
from . import asyv_math

GROUPS = {
    'academics': ('lfhs_coverage','lfhs_activities','lfhs_assessments','lfhs_notebooks','lfhs_hod'),
    'attendance': ('attendance',),
    'student life': ('family',),
    'leap': ('leap_attendance',),
    'clinic': ('clinic',),
    'public health': ('public_health',),
    'crc': ('crc',),
}
SNAPSHOTS = {'academics': ('lfhs_projects',), 'leap': ('leap',), 'alumni': ('alumni',), 'student population': ('gender',)}
ALIASES = {'school attendance':'attendance','family attendance':'student life','career resource center':'crc','lfhs':'academics','healthy living':'clinic and public health'}

def plan(text, split, dated, allowed):
    """Only accept complete, explicit combined-report patterns."""
    text=' '.join(text.casefold().strip().rstrip('?.!').split())
    base, spec=split(text)
    overview=re.fullmatch(r'(?:show |give me |generate )?(?:an? )?(?:institutional|village|asyv|executive) (?:overview|summary|report)( with current snapshots)?',base)
    selected=re.fullmatch(r'(?:show |generate |give me )?(?:a )?combined report (?:for|on) (.+?)( with current snapshots)?',base)
    if not (overview or selected): return None
    snapshots=bool((overview or selected).group(1 if overview else 2))
    if not spec: raise ValueError('Specify a reporting period, for example last week or current term.')
    if overview:
        groups=list(GROUPS)+(['alumni','student population'] if snapshots else [])
    else:
        groups=[]
        for name in re.split(r'\s*(?:,|\band\b)\s*',selected.group(1)):
            if not name: continue
            name=ALIASES.get(name.strip(),name.strip())
            groups.extend(name.split(' and '))
        if not groups or any(g not in GROUPS and g not in SNAPSHOTS for g in groups):
            raise ValueError('Choose supported areas: academics, attendance, student life, LEAP, clinic, public health, CRC, alumni or student population. Library analytics is not connected yet.')
        if any(g not in GROUPS for g in groups) and not snapshots:
            raise ValueError('Alumni and student population are current snapshots only. Add "with current snapshots" before the period to include them.')
    keys=[]; omitted=[]
    for group in groups:
        for key in GROUPS.get(group,())+(SNAPSHOTS.get(group,()) if snapshots else ()):
            if key not in allowed:
                if not overview: raise PermissionError('One or more requested reports are outside your authorized analytics scope.')
                omitted.append(key); continue
            if key not in keys: keys.append(key)
    if not keys: raise PermissionError('No requested reports are available within your authorized scope.')
    return keys,spec,omitted

def run(keys,spec,omitted,output,resolve,dated,academic,compute,narrative,connection,transaction,DatabaseError):
    period=resolve(spec)
    reports=[]
    for key in keys:
        try:
            with transaction.atomic():
                with connection.cursor() as cur:
                    cur.execute('SET TRANSACTION READ ONLY')
                    cur.execute("SET LOCAL statement_timeout = '3000ms'")
                requested=period if key in dated else None
                data=academic.compute(key,requested,{}) if key in academic.PROMPTS else compute(key,requested,{})
                if 'title' in data and key not in academic.PROMPTS:
                    data['narrative']=narrative(key,data)
                if key not in dated:
                    data['period']='Current snapshot (not historical) | '+data.get('period','')
                # Academic operation titles contain default period wording. Use the actual scope field.
                if key in academic.PROMPTS and 'title' in data:
                    data['title']=re.sub(r' for the current (?:week|term|academic year)$','',data['title'],flags=re.I)
                data['output']=output
                reports.append(asyv_math.enrich(data))
        except (DatabaseError,ValueError):
            reports.append({'mode':'live','message':'Report unavailable: '+key.replace('_',' ')+'. No data substituted.'})
    return {'mode':'live','title':'Institutional combined report','period':f'{period[0]} to {period[1]}',
            'message':'Each section retains its own units and denominator. Current snapshots are separately labelled. Weekly reports can overlap the selected dates. '+('Overview restricted to your authorized areas.' if omitted else ''),
            'reports':reports,'output':output}
