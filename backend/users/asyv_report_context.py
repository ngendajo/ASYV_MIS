import re

STUDENT={'reg':'registration numbers','name':'names','gender':'gender','class_name':'classes','grade':'grade names','family':'families','leap':'LEAP programs','mama':'Mamas','homeroom':'homeroom teachers'}
STAFF={'name':'names','reg':'registration numbers','email':'emails','phone':'phone numbers','position':'positions','department':'departments','gender':'gender'}

def attach(data,question,entity):
    if isinstance(data,dict) and data.get('title') and isinstance(data.get('structured_table'),dict):
        data['conversation_context']={'scope':'custom_directory','entity':entity,'question':question}
    return data

def rewrite(text,context,student,projection):
    s=' '.join(text.casefold().strip().rstrip('?.!').split())
    m=re.fullmatch(r'(add|include|remove|exclude|drop) (?:their )?(.+)',s)
    g=re.fullmatch(r'(?:show|list) only (girls|boys|female students|male students)',s)
    if not (m or g) or not isinstance(context,dict) or context.get('scope')!='custom_directory': return text
    old=context.get('question'); entity=context.get('entity')
    if not isinstance(old,str) or len(old)>1000: return text
    if entity=='students':
        p=student.plan(old)
        if not isinstance(p,dict): return text
        fields=list(p['fields']); gender=p['gender']; aliases=STUDENT
        if g: gender='female' if g[1] in ('girls','female students') else 'male'
        else:
            part=student.plan('list current students with '+m[2])
            if not isinstance(part,dict): return text
            changes=[k for k in part['fields'] if k!='name']
            if not changes: return text
            if m[1] in ('remove','exclude','drop'): fields=[k for k in fields if k not in changes]
            else: fields=list(dict.fromkeys(fields+changes))
        if 'name' not in fields: fields.insert(0,'name')
        base='List '+(gender+' ' if gender else '')+'current students'
        if p['scope']: base+=' in '+(p['scope']+' ' if p['scope']!='class' else '')+p['target']
        if p['absence']: base+=' without '+('clubs' if p['absence']=='club' else 'LEAP')
        # Student grammar puts current before gender.
        base=base.replace('List female current','List current female').replace('List male current','List current male')
        new=base+' with '+', '.join(aliases[k] for k in fields)
        checked=student.plan(new)
        if not isinstance(checked,dict) or any(checked[k]!=p[k] for k in ('scope','target','absence')) or checked['gender']!=gender: return text
        if m and m[1] in ('remove','exclude','drop') and any(k in checked['fields'] for k in changes): return text
        return new
    if entity in ('staff','teachers') and m:
        fields=projection.parse(old,entity); changes=projection.parse('list '+entity+' with '+m[2],entity)
        if not fields or not changes: return text
        changes=[k for k in changes if k!='name']
        if not changes: return text
        if m[1] in ('remove','exclude','drop'): fields=[k for k in fields if k not in changes]
        else: fields=list(dict.fromkeys(list(fields)+changes))
        if any(k not in STAFF for k in fields): return text
        new='List current '+entity+' with '+', '.join(STAFF[k] for k in fields)
        if tuple(projection.parse(new,entity) or ())!=tuple(fields): return text
        return new
    return text
