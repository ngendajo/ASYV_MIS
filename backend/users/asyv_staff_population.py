"""Staff snapshots and LFHS teaching roster. All queries are predefined ORM queries."""
import re

# ASYV staff positions V2

# Phase 17.3 dynamic position matching
from difflib import SequenceMatcher

def normalize_position(value):
    return ' '.join(re.findall(r"[a-z0-9]+", value.casefold().replace('&',' and ')))

def resolve_position(query, titles):
    key=normalize_position(query)
    exact=[(pk,name) for pk,name in titles if normalize_position(name)==key]
    if exact: return exact if len(exact)==1 else []
    aliases={'chief executive officer':'ceo','ceo':'chief executive officer','principal':'school principal'}
    exact=[(pk,name) for pk,name in titles if normalize_position(name)==aliases.get(key,'')]
    if exact: return exact if len(exact)==1 else []
    if len(key)<5: return []
    scores=sorted([(SequenceMatcher(None,key,normalize_position(name),autojunk=False).ratio(),pk,name) for pk,name in titles if abs(len(key)-len(normalize_position(name)))<=3],reverse=True)
    if scores and scores[0][0]>=0.86 and (len(scores)==1 or scores[0][0]-scores[1][0]>=0.09):
        return [(scores[0][1],scores[0][2])]
    return []


# Phase 18.1 totals and names
def name_tokens(value):
    return re.findall(r"[^\W_]+", str(value or '').casefold(), flags=re.UNICODE)

# Phase 18.4 initials
def person_matches(query, name):
    wanted=name_tokens(query); actual=name_tokens(name)
    if not wanted: return False
    if all(w in actual for w in wanted): return True
    if len(wanted)==1 and 2<=len(wanted[0])<=4 and wanted[0].isalpha():
        initials=''.join(w[0] for w in actual)
        return wanted[0] in initials
    return False

def plan(text):
    text = ' '.join(text.casefold().strip().rstrip('?.!\\ ').split())
    # Phase 17.3 bounded question corrections
    text = re.sub(r'^(?:whis|whois|who\s+si|whos|who\'s)\s+', 'who is ', text)
    text = re.sub(r'^(?:who r|whoare)\s+', 'who are ', text)
    text = re.sub(r'\b(?:directers|diretors|dirctors)\b','directors',text)
    explicit = re.fullmatch(r'(?:who (?:is|are)|list|show|display) (?:the )?(?:current )?(?:staff (?:with|holding) (?:the )?)?(?:position|role|job title)(?: of)?\s*[:=]?\s*(.{1,100})',text)
    if explicit and not re.search(r'\b(?:last|previous|next|during|since|between|year|month|week)\b',explicit[1]):
        return 'leadership:'+explicit[1]
    # Phase 17.2 leadership directory
    text = re.sub(r'^whis\s+', 'who is ', text)
    leadership = re.fullmatch(r'(?:who (?:is|are)|list|show|display|give me) (?:the )?(?:names? of )?(?:all )?(?:current |active )?(.{1,100})', text)
    if leadership:
        name = leadership[1].strip()
        if name in ('ceo','chief executive officer'):
            return 'leadership:ceo'
        if name in ('director','directors'):
            return 'leadership:directors'
        if name in ('principal','school principal'):
            return 'leadership:school principal'
        if name.endswith(' director') or name in ('librarian','program coordinator','psychosocial worker'):
            return 'leadership:'+name
        explicit = re.fullmatch(r'(?:staff|employees|people) (?:with (?:the )?(?:position|role|job title)(?: of)?|whose position is)\s*[:=]?\s*(.{1,80})', name)
        if explicit and not re.search(r'\b(?:last|previous|during|since|between|next|year|month)\b', explicit[1]):
            return 'leadership:'+explicit[1].strip(' "\'')
    # Phase 17.1 staff directory
    role = re.fullmatch(r'(?:who (?:are|is)|list|show|give me|display) (?:the )?(?:names? of )?(?:all )?(?:current |active )?(mamas?|family mothers?|teachers?)(?: do we have| at (?:lfhs|asyv)| in lfhs)?', text)
    if role:
        if role[1].startswith('teacher'):
            return 'teacher_directory'
        return 'mama_directory'
    noun = r'(?:staff(?: members)?|employees|workers|personnel)'
    if re.fullmatch(r'(?:how many |(?:show |give me |what is )?(?:the )?(?:total |number of |total number of )?)'+noun+r'(?: do we have| are enrolled| are employed| are registered| are active| are there| work at asyv)?', text):
        return 'total'
    if re.fullmatch(r'(?:show |list |give me |how many |categorize |categorise |group |classify |break down )?(?:current |active )?'+noun+r'(?: count| population)? (?:by|per|in each) departments?', text):
        return 'department'
    if re.fullmatch(r'(?:show |give me |categorize |categorise |group )?(?:current |active )?'+noun+r' (?:count |population )?by gender|how many (?:male and female|female and male) (?:staff|employees)(?: do we have)?', text):
        return 'gender'
    if re.fullmatch(r'(?:show |list |give me |categorize |categorise |group |classify |break down )?(?:current |active )?'+noun+r'(?: count| population)? (?:by|per|in each) (?:positions?|roles?|job titles?)(?: they have)?', text):
        return 'position'
    if re.fullmatch(r'(?:how many |(?:show |give me )?(?:the )?(?:total |number of |total number of )?)(?:active |current )?teachers?(?: do we have| are there| (?:work |are )?(?:at|in) lfhs| do we have at lfhs)?',text):
        return 'teachers'
    if re.fullmatch(r'(?:how many |(?:show |give me )?(?:the )?(?:total |number of |total number of )?)(?:active |current )?(?:mamas?|family mothers?)(?: do we have| are there| are enrolled| at asyv)?',text):
        return 'mamas'
    m=re.fullmatch(r'(?:how many |count |show (?:the )?number of )'+noun+r' (?:with (?:the )?(?:position|role|job title)(?: of)?|whose position is)\s*[:=]?\s*(.{1,120})',text)
    if m and not re.search(r'\b(?:last|this|previous|between|during|since|next)\b',m[1]):
        return 'position:'+m[1].strip(' "\'')
    # Phase 18.3 explicit profile lookup
    profile=re.fullmatch(r'(?:show (?:the )?profile of|profile of|find profile of|tell me about)\s+(.{1,100})',text)
    if profile:
        tokens=name_tokens(profile[1])
        if 1<=len(tokens)<=6 and not set(tokens)&{'and','or','last','year','week','month','term','in','at','with','from','them','their','him','her','his','today','yesterday'}:
            return 'people:profile:'+ ' '.join(tokens)
    # Phase 18.2 universal people search
    lookup=re.fullmatch(r'(?:find|list|show) (?:all )?(?:current )?(student(?:s)?|alumn(?:i|us|a|ae)|staff(?: members?)?|employees?|people|persons?) (?:named|called)\s+(.{1,100})',text)
    if not lookup:
        lookup=re.fullmatch(r'who (?:is|are) (?:the )?(?:current )?(students?|alumn(?:i|us|a|ae)|staff(?: members?)?|employees?|people|persons?) (?:named|called)\s+(.{1,100})',text)
    if lookup:
        category=lookup[1]
        scope='student' if category.startswith('student') else 'alumni' if category.startswith('alumn') else 'staff' if category.startswith(('staff','employee')) else 'all'
        name=name_tokens(lookup[2])
        if 1<=len(name)<=6 and not any(w in {'last','previous','year','week','month','term','during','between','since','today','yesterday','tomorrow','from','with','in','at','and','or'} for w in name):
            return 'people:'+scope+':'+ ' '.join(name)
    # Phase 18.1 name lookup, after existing role routes
    m=re.fullmatch(r'(?:who is|who are|find staff named|find employee named|find staff member named)\s+(.{1,100})',text)
    if m:
        parts=name_tokens(m[1]); reserved={'student','students','staff','employees','teachers','teacher','mama','mamas','family','families','there','absent','present','last','previous','next','year','week','month','term','today','yesterday','tomorrow','the','in','at','of','on','and','with','their','them','what','who','position','director','directors','principal','ceo','submit','submitted','report','reports','weekly','teaches','teach','did','didn','who','are','is','how','many'}
        explicit=text.startswith('find ')
        if 1<=len(parts)<=4 and not any(p in reserved for p in parts) :
            return 'person:'+ ' '.join(parts)
    return None

def directory_result(title, rows, total, note, source, today):
    from django.utils import timezone
    summary = f'{total} distinct people match this request.'
    return {'mode':'live','title':title,'rows':rows,'unit':'Position / department',
            'message':summary,'source':source,'period':f'Current snapshot: {today}',
            'as_of':timezone.now().isoformat(),'output':'table',
            'narrative':{'summary':summary,'findings':[f'Total distinct people: {total}.'],
                         'recommendations':[],'limitations':note}}

def report(kind, result):
    from django.db.models import Q, Count
    from django.utils import timezone
    from registry.models import StaffAssignment, AcademicYear, Position
    from .asyv_employment import current_mama_ids
    # Phase 13.9 employment evidence
    today=timezone.localdate()
    active=Q(end_date__isnull=True)|Q(end_date__gte=today)
    q=(StaffAssignment.objects.filter(Q(user__is_active=True)|Q(pk__in=current_mama_ids()))
       .exclude(user__life_status__iexact='died')
       .filter(Q(start_date__isnull=True)|Q(start_date__lte=today)).filter(active))
    note='Distinct staff with effective appointments and enabled accounts, plus eligible Mama/Family Mother appointments linked to ongoing students, irrespective of login status. Deceased users excluded. Undated historical inactive appointments without current family evidence are excluded. This is a provisional reporting roster, not verified payroll.'
    source='registry.StaffAssignment / users.User'
    title={'total':'Current staff population','gender':'Current staff by gender','department':'Current staff by department','position':'Current staff by position','mamas':'Current Mamas / Family Mothers','teachers':'Current LFHS teachers'}.get(kind,'Current staff by selected position')
    unit='staff'; field=None
    if kind.startswith('fields:staff:'):
        fields=kind.split(':',2)[2].split(','); people={}
        for a in q.select_related('user','position','department').order_by('user__names','user_id','pk'):
            entry=people.setdefault(a.user_id,dict(name=a.user.names,gender=a.user.get_gender_display() or 'Not recorded',position=set(),department=set()))
            if 'reg' in fields: entry['reg']=str(a.user.reg_number or '').strip() or 'Not recorded'
            if 'email' in fields: entry['email']=str(a.user.email or '').strip() or 'Not recorded'
            if 'phone' in fields:
                from .asyv_field_projection import staff_phone
                entry['phone']=staff_phone(a.user)
            entry['position'].add(a.position.name); entry['department'].add(a.department.name)
        records=[{**r,'position':'; '.join(sorted(r['position'])),'department':'; '.join(sorted(r['department']))} for r in people.values()]
        return _field_finish('Current staff directory',fields,records,source,f'Current snapshot: {today}',note,timezone.now().isoformat())
    if kind in ('teachers','teacher_directory','teacher_contacts') or kind.startswith('fields:teachers:'):
        from academics.models import TeachingAssignment, SubSubjectAssignment
        from lfhs_reports.models import LFHSDepartmentMember
        year=AcademicYear.objects.filter(start_date__lte=today,end_date__gte=today).order_by('-start_date','pk').first()
        if not year: return {'mode':'live','message':'No current academic year is configured; no teacher total calculated.'}
        ids=set()
        for model,extra in ((LFHSDepartmentMember,{}),(TeachingAssignment,{'class_subject__academic_class__academic_year':year}),(SubSubjectAssignment,{'class_sub_subject__class_subject__academic_class__academic_year':year})):
            qs=model.objects.filter(start_date__lte=today,teacher__is_active=True,**extra).exclude(teacher__life_status__iexact='died').filter(active)
            ids.update(qs.values_list('teacher_id',flat=True))
        total=len(ids); unit='teachers'
        rows=[{'label':'LFHS teachers','value':total}]
        note='Distinct active teachers with current LFHS departmental membership or current-year teaching/sub-subject assignments effective today; deceased users excluded. This follows the academic reporting roster definition, not all LFHS staff positions.'
        source='LFHSDepartmentMember / TeachingAssignment / SubSubjectAssignment'
        if kind.startswith('fields:teachers:'):
            from django.contrib.auth import get_user_model
            fields=kind.split(':',2)[2].split(','); U=get_user_model()
            concrete={f.name for f in U._meta.concrete_fields}
            phone_fields=[f for f in ('phone_number','phone','mobile_number','mobile','telephone','telephone_number') if f in concrete] if 'phone' in fields else []
            records=[]
            for u in U.objects.filter(pk__in=ids).order_by('names','pk'):
                r={'name':u.names}
                if 'email' in fields: r['email']=str(u.email or '').strip() or 'Not recorded'
                if 'phone' in fields:
                    r['phone']='; '.join(dict.fromkeys(str(getattr(u,f) or '').strip() for f in phone_fields if str(getattr(u,f) or '').strip())) or ('Not recorded' if phone_fields else 'No registered phone field')
                records.append(r)
            return _field_finish('Current LFHS teacher directory',fields,records,source+' / users.User',f'Current snapshot: {today}',note+' Registered contacts are not independently verified.',timezone.now().isoformat())
        if kind=='teacher_contacts':
            from django.contrib.auth import get_user_model
            User=get_user_model()
            # Only actual concrete contact fields on the registered user model.
            fields={f.name for f in User._meta.concrete_fields}
            phone_fields=[f for f in ('phone_number','phone','mobile_number','mobile','telephone','telephone_number') if f in fields]
            people=User.objects.filter(pk__in=ids).order_by('names','pk')
            records=[]
            for u in people:
                email=str(u.email or '').strip() or 'Not recorded'
                phones=list(dict.fromkeys(str(getattr(u,f) or '').strip() for f in phone_fields if str(getattr(u,f) or '').strip()))
                records.append({'name':u.names,'email':email,'phone':'; '.join(phones) if phones else ('Not recorded' if phone_fields else 'No registered phone field')})
            note += ' Contact details are registered user account contacts; their work/personal status and accuracy are not verified.'
            if not phone_fields: note += ' No supported phone field exists on the User model; no numbers have been inferred or retrieved from other tables.'
            data=directory_result('Current LFHS teacher contact directory',[{'label':r['name'],'value':r['email']+' / '+r['phone']} for r in records],len(records),note,source+' / users.User',today)
            data['structured_table']={'columns':[{'key':'name','label':'Teacher'},{'key':'email','label':'Registered email'},{'key':'phone','label':'Registered phone'}],'records':records}
            data['unit']='Contact details'
            return data
        if kind=='teacher_directory':
            from django.contrib.auth import get_user_model
            people=get_user_model().objects.filter(pk__in=ids).order_by('names','pk')
            rows=[{'label':u.names or 'Unnamed teacher','value':'LFHS teacher'} for u in people]
            return directory_result('Current LFHS teachers',rows,len(ids),note,source,today)
        summary=f'LFHS has {total} distinct teachers in its current academic reporting roster.'
    else:
        if kind.startswith(('person:','people:')):
            from .asyv_people_directory import report_people
            if kind.startswith('person:'):
                scope,query='all',kind.split(':',1)[1]
            else:
                _,scope,query=kind.split(':',2)
            return report_people(scope,query,q,today,person_matches)
        if kind.startswith('leadership:'):
            name=kind.split(':',1)[1]
            if name=='ceo':
                q=q.filter(Q(position__name__iexact='CEO')|Q(position__name__iexact='Chief Executive Officer'))
                title='Current CEO'
            elif name=='directors':
                q=q.filter(position__name__iregex=r'(^|[^a-zA-Z])director([^a-zA-Z]|$)')
                title='Current directors'
            else:
                matches=resolve_position(name,list(Position.objects.values_list('pk','name')))
                if not matches: return {'mode':'live','message':'No unique registered position matched. Use the exact title from Show staff by position.'}
                q=q.filter(position_id=matches[0][0])
                title='Current position holders — '+matches[0][1]
            people={}
            for a in q.select_related('user','position','department').order_by('user__names','user_id','pk'):
                entry=people.setdefault(a.user_id,[a.user.names or 'Unnamed staff',set()])
                entry[1].add(f'{a.position.name} / {a.department.name}')
            rows=[{'label':person,'value':'; '.join(sorted(roles))} for person,roles in people.values()]
            return directory_result(title,rows,len(people),note+' Directors are registered titles containing the word director; CEO is a separate role unless also appointed as director.',source,today)
        if kind=='mama_directory':
            people={}
            for a in q.filter(Q(position__name__iexact='Mama')|Q(position__name__iexact='Family Mother')).select_related('user','position','department').order_by('user__names','user_id','pk'):
                entry=people.setdefault(a.user_id, [a.user.names or 'Unnamed staff',set()])
                entry[1].add(f'{a.position.name} / {a.department.name}')
            rows=[{'label':name,'value':'; '.join(sorted(roles))} for name,roles in people.values()]
            return directory_result('Current Mamas / Family Mothers',rows,len(people),note,source,today)
        if kind=='mamas':
            q=q.filter(Q(position__name__iexact='Mama')|Q(position__name__iexact='Family Mother'))
        elif kind.startswith('position:'):
            name=kind.split(':',1)[1]
            matches=resolve_position(name,list(Position.objects.values_list('pk','name')))
            if len(matches)!=1: return {'mode':'live','message':'No unique registered position matches that name. Use the exact title from Show staff by position.'}
            q=q.filter(position_id=matches[0][0]); title='Current staff — '+matches[0][1]
        total=q.values('user_id').distinct().count()
        field={'gender':'user__gender','department':'department__name','position':'position__name'}.get(kind)
        rows=([{'label':str(r[field] or 'Unknown'),'value':r['n']} for r in q.order_by().values(field).annotate(n=Count('user_id',distinct=True)).order_by(field)] if field else [{'label':title,'value':total}])
        if kind in ('department','position'): note+=' Staff may belong to multiple categories; do not sum category counts to obtain unique staff.'
        if kind=='mamas': note+=' Includes Mama or Family Mother positions, including eligible current family-linked appointments with disabled logins.'
        summary=f'{total} distinct staff members match this request.'
    data=result(title,rows,unit,note,source,f'Current snapshot: {today}')
    if 'title' in data:
        data['narrative']={'summary':summary,'findings':[f'Total distinct {unit}: {total}.'],'recommendations':['Verify appointment dates and roster completeness when reconciling totals.'],'limitations':note}
    return data

def tests():
    cases={'categorize staff by positions they have':'position','Show staff by position':'position','how many teachers at LFHS':'teachers','How many teachers do we have?':'teachers','how many mama do we have \\?':'mamas','How many family mothers?':'mamas','How many staff with position Librarian?':'position:librarian','How many staff are enrolled?':'total','Show staff by department':'department','Show staff by gender':'gender','How many students do we have?':None,'How many teachers last year?':None,'How many staff in Clinic?':None,'List staff names':None,'Compare staff last month and this month':None}
    for text,want in cases.items(): assert plan(text)==want,(text,plan(text),want)
    print(f'{len(cases)}/{len(cases)} staff routing checks passed.')
if __name__=='__main__': tests()


# Teacher contact directory V1
_teacher_contact_previous_plan = plan

def teacher_contact_plan(text):
    text = ' '.join(text.casefold().strip().rstrip('?.!').split())
    if re.fullmatch(r'(?:list(?: of)?|show|give me|display|provide|find)?\s*(?:the )?(?:all )?(?:current |active )?(?:lfhs )?teachers(?: at lfhs)? (?:and|with|including) (?:their )?(?:emails?(?: addresses)?|phone numbers?|contacts?|contact details)(?:(?:,\s*| and | & )(?:their )?(?:emails?(?: addresses)?|phone numbers?))?', text):
        return 'teacher_contacts'
    if re.fullmatch(r'(?:list|show|give me) (?:the )?(?:emails?(?: addresses)?|phone numbers?|contact details)(?: and (?:emails?|phone numbers?))? (?:of|for) (?:all )?(?:lfhs )?teachers', text):
        return 'teacher_contacts'
    return None

def plan(text):
    return teacher_contact_plan(text) or _teacher_contact_previous_plan(text)


# Phase 21.4.4 field projection
from .asyv_field_projection import parse as _field_parse, finish as _field_finish
_field_previous_plan=plan
def plan(text):
    for entity in ('teachers','staff'):
        fields=_field_parse(text,entity)
        if fields: return 'fields:'+entity+':'+','.join(fields)
    return _field_previous_plan(text)

# Phase 21.4.4.1 staff contact fields

# Phase 21.4.4.2 staff phone fields
