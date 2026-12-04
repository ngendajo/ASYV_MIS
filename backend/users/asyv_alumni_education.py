"""Bounded alumni education analytics; no external services."""
import re
import unicodedata

def norm(s):
    return ' '.join(unicodedata.normalize('NFKC',str(s or '')).casefold().split())

def plan(text):
    s=norm(text).rstrip('?.!')
    m=re.fullmatch(r'(how many|count|list|show) (?:the )?alumni (?:who )?(?:studied|study|have studied|are studying|attended) (at|in) (.+)',s)
    if not m: return None
    target=m[3].strip()
    if not re.fullmatch(r"[\w .&’'()-]{2,200}",target) or re.search(r'\b(?:and|during|since|before|after|between|last|this)\b',target): return None
    return ('count' if m[1] in ('how many','count') else 'list', 'institution' if m[2]=='at' else 'country',target)

def report(p,result):
    from django.db.models import Q
    from registry.models import AlumniEducation
    from alumni_catalog.models import Country, CountryAlias, CatalogTerm, CatalogAlias
    # Phase 18.5.1: registered catalogue only
    op,kind,target=p
    base=AlumniEducation.objects.filter(student__status='graduated',status__in=['enrolled','completed','withdrawn']).select_related('student__user','analytics_tags__country','analytics_tags__institution__country')
    # Prefer normalized university; older records may have only catalogue tags.
    names={target}
    country_ids=set()
    if kind=='country':
        aliases={'usa':'us','u.s.a.':'us','u.s.a':'us','united states of america':'us','uk':'gb','u.k.':'gb'}
        key=aliases.get(target,target)
        country_ids.update(c.pk for c in Country.objects.all() if key in (norm(c.name),norm(c.code)))
        country_ids.update(CountryAlias.objects.filter(normalized_name=key).values_list('country_id',flat=True))
        if len(country_ids)!=1:
            return {'mode':'live','message':'Country not uniquely recognized in the registered catalogue. Use its full registered name.'}
    else:
        if target=='ur': names.add('university of rwanda')
        terms=CatalogTerm.objects.filter(kind='institution')
        term_ids=set(terms.filter(normalized_name__in=names).values_list('pk',flat=True))
        term_ids.update(CatalogAlias.objects.filter(term__kind='institution',normalized_name__in=names).values_list('term_id',flat=True))
        names.update(norm(n) for n in terms.filter(pk__in=term_ids).values_list('name',flat=True))
        names.update(norm(n) for n in CatalogAlias.objects.filter(term_id__in=term_ids).values_list('name',flat=True))
    people={}; unknown=0
    for row in base.iterator(chunk_size=500):
        tags=getattr(row,'analytics_tags',None)
        inst=tags.institution if tags and tags.institution_id else None
        label=inst.name if inst else row.institution
        cid=tags.country_id if tags and tags.country_id else (inst.country_id if inst else None)
        # Conflicting country links are unresolved, not guessed.
        if tags and tags.country_id and inst and inst.country_id and tags.country_id != inst.country_id:
            cid=None
        if cid is None: unknown+=1
        match=cid in country_ids if kind=='country' else bool({norm(label),norm(row.institution)} & names)
        if not match: continue
        person=people.setdefault(row.student.user_id, [row.student.user.names,set()]); person[1].add(label or 'Not specified')
    total=len(people)
    title='Alumni who studied '+('at ' if kind=='institution' else 'in ')+target
    note=f'{total} distinct graduated alumni with matching recorded education. Includes enrolled, completed and withdrawn histories; deferred records excluded. Country is based on registered catalogue country or institution links, never guessed. {unknown} eligible education records lack a country. Missing records can understate totals.'
    if op=='list' and total>150: return {'mode':'live','message':f'{total} matching alumni; exceeds the 150-row directory limit. Ask for a count instead.'}
    rows=[{'label':name,'value':', '.join(sorted(labels))} for name,labels in sorted(people.values(),key=lambda p:p[0] or '')] if op=='list' else [{'label':target,'value':total}]
    data=result(title,rows,'Institution' if op=='list' else 'alumni',note,'registry.AlumniEducation / alumni_catalog','All recorded study history')
    data['narrative']={'summary':note,'findings':[f'Distinct matching alumni: {total}.'],'recommendations':['Review missing education and country links before treating the count as complete.'],'limitations':note}
    return data

# Phase 18.6 distributions
_previous_plan = plan
_previous_report = report

_EDU_GROUPS = {'university':'institution','universities':'institution','institution':'institution','institutions':'institution','country of study':'country','countries of study':'country','country':'country','countries':'country','degree level':'level','education level':'level','field of study':'field','program':'field','qualification':'qualification'}
_EMP_GROUPS = {'employer':'employer','employers':'employer','employment status':'employment_type','industry':'sector','sector':'sector','country of employment':'country'}

def plan(text):
    s=norm(text).rstrip('?.!')
    m=re.fullmatch(r'(?:categorize|group|show|count|rank|break down) (?:the )?alumni by (.+)',s)
    if m:
        if m[1] in _EDU_GROUPS: return ('group','education',_EDU_GROUPS[m[1]])
        if m[1] in _EMP_GROUPS: return ('group','employment',_EMP_GROUPS[m[1]])
    if re.fullmatch(r'which (?:university|institution) has the most (?:asyv )?alumni',s): return ('rank','education','institution')
    if re.fullmatch(r'(?:how many|count) alumni (?:are studying|study) (?:abroad|outside rwanda)',s): return ('count','abroad','rwanda')
    if re.fullmatch(r'(?:how many|count) alumni (?:have received|received|have) scholarships?',s): return ('count','scholarship','recorded')
    if re.fullmatch(r'(?:list|show) (?:the )?unemployed alumni',s): return ('list','unemployed','current')
    if re.fullmatch(r'(?:how many|count) alumni (?:are unemployed|without jobs)',s): return ('count','unemployed','current')
    return _previous_plan(text)

def _country(tags, term):
    direct=getattr(tags,'country',None)
    linked=getattr(term,'country',None)
    if direct and linked and direct.pk!=linked.pk: return None
    return direct or linked

def _label(tags, field, fallback):
    term=getattr(tags,field,None)
    return (getattr(term,'name',None) or fallback or '').strip()

def _distribution(records):
    groups={}; people=set()
    for person,label in records:
        people.add(person)
        label=label or 'Not recorded / unresolved'
        key=norm(label)
        if key not in groups: groups[key]=[label,set()]
        groups[key][1].add(person)
    rows=[{'label':label,'value':len(ids)} for label,ids in groups.values()]
    rows.sort(key=lambda r:(-r['value'],norm(r['label'])))
    return rows,len(people)

def report(p,result):
    op,kind,target=p
    if kind not in ('education','employment','abroad','scholarship','unemployed'): return _previous_report(p,result)
    from registry.models import AlumniEducation, AlumniEmployment, StudentProfile
    alumni=StudentProfile.objects.filter(status='graduated')
    population=alumni.values('user_id').distinct().count()
    edu=AlumniEducation.objects.filter(student__status='graduated',status__in=['enrolled','completed','withdrawn']).select_related('student__user','analytics_tags__country','analytics_tags__institution__country','analytics_tags__level','analytics_tags__field','analytics_tags__qualification')
    jobs=AlumniEmployment.objects.filter(student__status='graduated',is_current=True).select_related('student__user','analytics_tags__country','analytics_tags__employer__country','analytics_tags__sector')
    source='registry.AlumniEducation / registry.AlumniEmployment / alumni_catalog'
    scope='All recorded education history' if kind in ('education','scholarship') else 'Recorded current status'
    rows=[]; total=0
    if kind in ('education','employment'):
        def records():
            for row in (edu if kind=='education' else jobs).iterator(chunk_size=500):
                tags=getattr(row,'analytics_tags',None)
                if target=='country':
                    term=getattr(tags,'institution' if kind=='education' else 'employer',None)
                    country=_country(tags,term); label=country.name if country else ''
                elif target=='employment_type': label=row.get_employment_type_display()
                else:
                    fallback={'institution':'institution','level':'education_level','field':'program','qualification':'qualification','employer':'employer','sector':'sector'}[target]
                    label=_label(tags,target,getattr(row,fallback,''))
                yield row.student.user_id,label
        rows,total=_distribution(records())
        title='Alumni by '+target.replace('_',' ')
        if op=='rank':
            known=[r for r in rows if r['label']!='Not recorded / unresolved']
            rows=[r for r in known if r['value']==known[0]['value']] if known else []
            title='University with the most recorded alumni (ties included)'
        note=f'{total} distinct alumni have eligible records out of {population} registered graduates. Categories may overlap; do not sum category counts as a unique population. Unresolved labels are shown separately in distributions. Education includes enrolled, completed and withdrawn, excluding deferred. Employment uses is_current=True, not inferred from missing jobs.'
    else:
        people={}; unknown=set(); seen=set()
        records=jobs.filter(employment_type='unemployed') if kind=='unemployed' else edu.filter(status='enrolled') if kind=='abroad' else edu
        for row in records.iterator(chunk_size=500):
            uid=row.student.user_id; seen.add(uid)
            if kind=='abroad':
                tags=getattr(row,'analytics_tags',None); country=_country(tags,getattr(tags,'institution',None))
                if not country: unknown.add(uid); continue
                if country.code.upper()=='RW': continue
            elif kind=='scholarship' and norm(row.scholarship) in ('','none','no','n/a','not applicable','unknown','-'): continue
            people[uid]=row.student.user.names
        total=len(people)
        title={'abroad':'Alumni with recorded enrolled education abroad','scholarship':'Alumni with recorded scholarship information','unemployed':'Alumni with recorded current unemployment'}[kind]
        note=f'{total} distinct matching alumni out of {population} registered graduates. Missing records do not imply a negative outcome.'
        if kind=='abroad': note+=f' {len(unknown)} alumni have enrolled education records with missing or conflicting country information; enrolled status may be stale.'
        if kind=='scholarship': note+=' Scholarship text indicates recorded information, not independently verified award receipt.'
        rows=[{'label':name,'value':'Recorded unemployed'} for name in sorted(people.values(),key=lambda x:x or '')] if op=='list' else [{'label':title,'value':total}]
    if len(rows)>150: return {'mode':'live','message':f'{len(rows)} rows exceed the display limit. No partial result is shown.'}
    data=result(title,rows,'Status' if op=='list' else 'alumni',note,source,scope)
    data['narrative']={'summary':note,'findings':[f'Distinct alumni represented: {total}.'],'recommendations':['Review missing or stale catalogue and outcome records.'],'limitations':note}
    return data

# Phase 18.7 alumni filters
_plan18_6=plan
_report18_6=report

def plan(text):
    s=norm(text).rstrip('?.!')
    m=re.fullmatch(r'(how many|count|list|show|compare) (?:the )?(?:(female|male) )?alumni(?: from (?:the )?cohort ([\w-]+))?(?: who)? (studied|have studied|are studying) (at|in) (.+)',s)
    if not m: return _plan18_6(text)
    op,gender,cohort,verb,where,target=m.groups()
    grouped=target.endswith(' by cohort')
    if grouped: target=target[:-10].strip()
    if not (gender or cohort or grouped or op=='compare' or verb=='are studying'): return _plan18_6(text)
    if not re.fullmatch(r"[\w .&’'()-]{2,200}",target) or re.search(r'\b(?:and|during|since|before|after|between|last|this|by|from|with)\b',target): return None
    if op=='compare' and not grouped: return None
    return ('group' if grouped else 'list' if op in ('list','show') else 'count','filtered_education',(gender,cohort,verb=='are studying','institution' if where=='at' else 'country',target))

def _gender_matches(actual, wanted):
    return not wanted or norm(actual) in ({'female','f'} if wanted=='female' else {'male','m'})

def report(p,result):
    op,kind,params=p
    if kind!='filtered_education': return _report18_6(p,result)
    from registry.models import AlumniEducation, Grade
    from alumni_catalog.models import Country, CountryAlias, CatalogTerm, CatalogAlias
    gender,cohort,current,where,target=params
    base=AlumniEducation.objects.filter(student__status='graduated',status__in=['enrolled'] if current else ['enrolled','completed','withdrawn']).select_related('student__user','student__family__grade','analytics_tags__country','analytics_tags__institution__country')
    if cohort:
        ids=list(Grade.objects.filter(name__iexact=cohort).values_list('pk',flat=True))
        if len(ids)!=1: return {'mode':'live','message':'Cohort not uniquely recognized. Use a unique registered cohort name.'}
        base=base.filter(student__family__grade_id=ids[0])
    names={target}; country_ids=set(); term_ids=set()
    if where=='country':
        key={'usa':'us','u.s.a.':'us','u.s.a':'us','united states of america':'us','uk':'gb','u.k.':'gb'}.get(target,target)
        country_ids.update(c.pk for c in Country.objects.all() if key in (norm(c.name),norm(c.code)))
        country_ids.update(CountryAlias.objects.filter(normalized_name=key).values_list('country_id',flat=True))
        if len(country_ids)!=1: return {'mode':'live','message':'Country not uniquely recognized. Use its registered name.'}
    else:
        if target=='ur': names.add('university of rwanda')
        terms=CatalogTerm.objects.filter(kind='institution')
        term_ids.update(terms.filter(normalized_name__in=names).values_list('pk',flat=True))
        term_ids.update(CatalogAlias.objects.filter(term__kind='institution',normalized_name__in=names).values_list('term_id',flat=True))
        if len(term_ids)>1: return {'mode':'live','message':'Institution name is ambiguous. Use its full registered name.'}
        names.update(norm(n) for n in terms.filter(pk__in=term_ids).values_list('name',flat=True))
        names.update(norm(n) for n in CatalogAlias.objects.filter(term_id__in=term_ids).values_list('name',flat=True))
    people={}; unresolved=set()
    for row in base.iterator(chunk_size=500):
        student=row.student; user=student.user
        if not _gender_matches(user.gender,gender): continue
        tags=getattr(row,'analytics_tags',None); inst=getattr(tags,'institution',None)
        country=_country(tags,inst); label=getattr(inst,'name',None) or row.institution
        if where=='country' and not country: unresolved.add(user.pk); continue
        if where=='country': match=country.pk in country_ids
        else: match=inst.pk in term_ids if inst and term_ids else norm(label) in names
        if not match: continue
        grade=student.family.grade
        entry=people.setdefault(user.pk,[user.names,grade.name,str(grade.start_academic_year_id),set()]); entry[3].add(label or 'Not recorded')
    total=len(people)
    if op=='group':
        # Separate same-named cohorts by their academic-year label, never expose IDs.
        grades={str(g.start_academic_year_id):str(g.start_academic_year) for g in Grade.objects.select_related('start_academic_year')}
        rows,_=_distribution((uid,f'{v[1]} ({grades.get(v[2],"Year unavailable")})') for uid,v in people.items())
    elif op=='list': rows=[{'label':v[0],'value':v[1]+' | '+', '.join(sorted(v[3]))} for v in sorted(people.values(),key=lambda x:x[0] or '')]
    else: rows=[{'label':target,'value':total}]
    if len(rows)>150: return {'mode':'live','message':f'{len(rows)} rows exceed the display limit. Ask for a narrower scope or count.'}
    title='Alumni education — '+target+(' — '+gender if gender else '')+(' — '+cohort if cohort else '')
    note=f'{total} distinct graduates match the recorded education filters. '+('Recorded enrolled status only; status may be stale.' if current else 'Enrolled, completed and withdrawn histories; deferred excluded.')+f' {len(unresolved)} distinct alumni in the filtered base have unresolved country records; these records are not guessed. Missing data may understate totals. Cohort comparison includes matching cohorts only, not zero-count cohorts.'
    data=result(title,rows,'Cohort / institution' if op=='list' else 'alumni',note,'registry.AlumniEducation / alumni_catalog','Recorded enrolled education' if current else 'Recorded study history')
    data['narrative']={'summary':note,'findings':[f'Distinct matching alumni: {total}.'],'recommendations':['Review missing catalogue links before drawing conclusions.'],'limitations':note}
    return data

# Phase 21.4.4 field projection
from .asyv_field_projection import parse as _field_parse, finish as _field_finish
_field_previous_plan=plan
_field_previous_report=report
def plan(text):
    fields=_field_parse(text,'alumni')
    return ('list','field_directory',fields) if fields else _field_previous_plan(text)
def report(p,result):
    if p[1]!='field_directory': return _field_previous_report(p,result)
    from registry.models import AlumniEducation, StudentProfile
    from django.utils import timezone
    fields=p[2]; people={}
    qs=StudentProfile.objects.filter(status='graduated').exclude(user__life_status__iexact='died').select_related('user','family__grade').order_by('user__names','pk')
    for s in qs.iterator(chunk_size=500):
        people[s.pk]=dict(name=s.user.names,gender=s.user.get_gender_display() or 'Not recorded',cohort=s.family.grade.name,institution=set(),country=set())
    if 'institution' in fields or 'country' in fields:
        edu=AlumniEducation.objects.filter(student_id__in=qs.values('pk'),status__in=['enrolled','completed','withdrawn']).select_related('analytics_tags__country','analytics_tags__institution__country')
        for e in edu.iterator(chunk_size=500):
            tags=getattr(e,'analytics_tags',None); inst=getattr(tags,'institution',None); country=_country(tags,inst); r=people[e.student_id]
            label=getattr(inst,'name',None) or e.institution
            if label: r['institution'].add(label)
            if country: r['country'].add(country.name)
    records=[{**r,'institution':'; '.join(sorted(r['institution'])) or 'Not recorded','country':'; '.join(sorted(r['country'])) or 'Not recorded / unresolved'} for r in people.values()]
    return _field_finish('Alumni directory',fields,records,'registry.StudentProfile / AlumniEducation / alumni_catalog',f'Current snapshot: {timezone.localdate()}','Graduated profiles excluding deceased users. Education histories include enrolled, completed and withdrawn records; countries are not inferred. Multiple institutions are combined per profile.',timezone.now().isoformat())
