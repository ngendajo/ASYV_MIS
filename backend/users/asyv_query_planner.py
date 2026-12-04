"""Strict query grammar; no arbitrary SQL or silently discarded filters."""
import re

def plan(text):
    s=' '.join(text.casefold().strip().rstrip('?.!').split())
    m=re.fullmatch(r'(?:how many|count|show|categorize|group|list) (?:current |active )?(students|boys|girls|male students|female students)(?: are)?(?: do we have)? (?:in each|by|per) (?:current )?(families|family|gender)',s)
    if m:
        entity,group=m.groups()
        gender={'boys':'male','girls':'female','male students':'male','female students':'female'}.get(entity)
        return ('students',group if group=='gender' else 'family',gender)
    return None

def report(p):
    from registry.models import StudentProfile
    from django.db.models import Count
    from django.utils import timezone
    _,group,gender=p
    q=StudentProfile.objects.filter(status='ongoing')
    # Gender codes are normalized explicitly; unknown values are not guessed.
    gender_field='user__gender'
    if gender:
        from django.db.models import Q
        q=q.filter(Q(**{gender_field+'__iexact':gender})|Q(**{gender_field+'__iexact':gender[0]}))
    fields=['family_id','family__name','family__grade__name'] if group=='family' else [gender_field]
    rows=[]
    for r in q.order_by().values(*fields).annotate(n=Count('pk',distinct=True)).order_by(*fields):
        if group=='family': label=f"{r['family__name']} ({r['family__grade__name']})" if r['family_id'] else 'Unassigned family'
        else: label=str(r[gender_field] or 'Unknown')
        rows.append({'label':label,'value':r['n']})
    total=sum(r['value'] for r in rows)
    title=f'Current {gender or "all"} students by {group}'
    note='Counts ongoing student profiles. Only groups with matching students are displayed; absent groups are not evidence of missing records. Gender filters accept male/female or M/F codes.'
    summary=f'{total} matching current students across {len(rows)} displayed groups.'
    return {'mode':'live','title':title,'rows':rows,'unit':'students','message':summary,'source':'registry.StudentProfile / Family / users.User','period':f'Current snapshot: {timezone.localdate()}','as_of':timezone.now().isoformat(),'output':'table','narrative':{'summary':summary,'findings':[summary],'recommendations':[],'limitations':note}}

def tests():
    cases={'How many girls are in each current family?':None,'How many girls are in each family?':('students','family','female'),'Count boys by family':('students','family','male'),'Show current students by gender':('students','gender',None),'Count female students per family':('students','family','female'),'Show students by family last week':None,'List absent students by family':None,'Show staff by gender':None}
    # Accept current modifier on grouping, without discarding any other qualifier.
    for question,want in cases.items():
        if question=='How many girls are in each current family?': want=('students','family','female')
        assert plan(question)==want,(question,plan(question),want)
    print(f'{len(cases)} planner checks passed.')
if __name__=='__main__': tests()
