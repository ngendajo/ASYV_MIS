import re
ALIASES={
 'name':r'(?:full |student |teacher |staff |alumni )?names?',
 'email':r'(?:e-?mails?(?: addresses)?)', 'phone':r'(?:phone|telephone|mobile)(?: numbers?)?',
 'position':r'positions?|roles?|job titles?', 'department':r'departments?', 'gender':r'gender',
 'family':r'famil(?:y|ies)', 'cohort':r'cohorts?|grade(?: names?)?', 'mama':r'mamas?|family mothers?',
 'total':r'(?:student counts?|student population|number of students|total students|totals?)',
 'boys':r'boys', 'girls':r'girls', 'unknown':r'unspecified gender',
 'institution':r'universit(?:y|ies)|institutions?', 'country':r'countr(?:y|ies)(?: of study)?'}
LABELS=dict(name='Name',email='Registered email',phone='Registered phone',position='Position',department='Department',gender='Gender',family='Family',cohort='Grade name',mama='Mama',total='Total students',boys='Boys',girls='Girls',unknown='Unspecified gender',institution='University / institution',country='Country of study')
ENTITIES={'teachers':{'name','email','phone'},'staff':{'name','reg','email','position','department','gender'},'families':{'family','cohort','mama','total','boys','girls','unknown'},'alumni':{'name','institution','country','cohort','gender'}}
def parse(text,entity):
    s=' '.join(text.casefold().strip().rstrip('?.!').split())
    noun={'teachers':r'(?:lfhs )?teachers(?: at lfhs)?','staff':r'staff(?: members)?|employees','families':r'families','alumni':r'alumni'}[entity]
    m=re.fullmatch(r'(?:(?:list(?: of)?|show|display|give me|export) )?(?:the )?(?:all )?(?:current |active )?(?:'+noun+r') (?:with|and|including) (?:their )?(.+)',s)
    if not m: return None
    rest=m[1]; fields=[]
    while rest:
        matches=[(k,t) for k in ENTITIES[entity] for t in [re.match(r'(?:'+ALIASES[k]+r')(?=\s*(?:,| and | & |$))',rest)] if t]
        if not matches: return None
        k,t=max(matches,key=lambda x:x[1].end()); fields.append(k); rest=rest[t.end():].strip()
        if rest:
            sep=re.match(r'(?:,\s*(?:and\s+)?|and\s+|&\s+)(?:their\s+)?',rest)
            if not sep: return None
            rest=rest[sep.end():].strip()
            if not rest: return None
    identity='family' if entity=='families' else 'name'
    return tuple(dict.fromkeys([identity]+fields))
def table(fields, records):
    return {'columns':[{'key':k,'label':LABELS[k]} for k in fields], 'records':[{k:r.get(k,'Not recorded') for k in fields} for r in records]}
def finish(title,fields,records,source,period,note,as_of):
    summary=f'{len(records)} matching records. Requested fields: '+', '.join(LABELS[k] for k in fields)+'.'
    return dict(mode='live',title=title,rows=[],unit='records',output='table',message=summary,source=source,period=period,as_of=as_of,structured_table=table(fields,records),narrative=dict(summary=summary,findings=[summary],recommendations=[],limitations=note))

# Phase 21.4.4.1 staff contact fields
ALIASES['reg']=r'(?:reg\.?|registration)(?:\s+(?:numbers?|nos?\.?))'
ALIASES['department']=r'departments?(?: they are in)?'
LABELS['reg']='Registration number'
_previous_staff_fields_parse=parse
def parse(text,entity):
    if entity=='staff':
        text=re.sub(r'\b(with|including|and)\s+they\s+',r'\1 their ',text,flags=re.I)
    return _previous_staff_fields_parse(text,entity)

# Phase 21.4.4.2 staff phone fields
ENTITIES['staff'].add('phone')
def staff_phone(user):
    concrete={f.name for f in user._meta.concrete_fields}
    fields=[f for f in ('phone_number','phone','mobile_number','mobile','telephone','telephone_number') if f in concrete]
    if not fields: return 'No registered phone field'
    return '; '.join(dict.fromkeys(str(getattr(user,f) or '').strip() for f in fields if str(getattr(user,f) or '').strip())) or 'Not recorded'
