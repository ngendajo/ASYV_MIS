"""Current active family directory, using the registered Mama relationship."""
import re

def plan(text):
    s=' '.join(text.casefold().strip().rstrip('?.!').split())
    patterns=(
        r'(?:list|show|give me|display) (?:the )?(?:name[s]? of )?(?:all )?famil(?:y|ies) (?:and|with) (?:their |the )?(?:mamas?|family mothers?)',
        r'(?:list|show|give me|display) (?:all )?(?:mamas?|family mothers?) (?:and|with) (?:their |the )?famil(?:y|ies)',
        r'who (?:are|is) the (?:mamas?|family mothers?) (?:of|for) (?:all |the )?famil(?:y|ies)',
        r'(?:list|show) (?:the )?famil(?:y|ies) (?:directory|mama assignments)',
    )
    return any(re.fullmatch(p,s) for p in patterns)

def allowed(user, keys):
    from registry.position_dashboards import has_program_oversight, active_dashboard_roles
    return bool(has_program_oversight(user) or ('family' in keys and any(r['key']=='student_life_director' for r in active_dashboard_roles(user))))

def report():
    from django.utils import timezone
    from registry.models import Family
    from .asyv_employment import eligible_family_mama
    q=Family.objects.filter(is_active=True).select_related('grade','mama__user','mama__position','mama__department__parent').order_by('grade__name','grade__start_academic_year__start_date','name','pk')
    rows=[]; valid=0; missing=0; invalid=0
    for family in q:
        a=family.mama
        if not a:
            name='Not assigned'; missing+=1
        elif not eligible_family_mama(a):
            name=(a.user.names or 'Unnamed staff')+' (assignment needs review)'; invalid+=1
        else:
            name=a.user.names or 'Unnamed staff'; valid+=1
        rows.append({'label':f'{family.name} ({family.grade.name})','value':name})
    note='Includes all families marked active in the registry, including any active historical cohorts. Mama is the directly linked staff assignment; expired or otherwise unsupported assignments are marked for review; disabled login alone is not a warning for valid current family links. No student details are returned.'
    summary=f'{len(rows)} active families: {valid} with eligible Mama assignments, {missing} unassigned, {invalid} assignments requiring review.'
    return {'mode':'live','title':'Family and Mama directory','rows':rows,'unit':'Mama','message':summary,'source':'registry.Family → StaffAssignment → User','period':f'Current snapshot: {timezone.localdate()}','as_of':timezone.now().isoformat(),'output':'table','narrative':{'summary':summary,'findings':[f'Families: {len(rows)}',f'Eligible assignments: {valid}',f'Unassigned: {missing}',f'Needs review: {invalid}'],'recommendations':['Review unassigned or ineligible Mama assignments in the family registry.'] if missing or invalid else [],'limitations':note}}

def tests():
    yes=['list the name of family and their mama','List families and their Mamas','Show families with their family mothers','List Mamas and their families','Who are the Mamas for all families?','Show family directory']
    no=['How many Mamas do we have?','Show family attendance last week','List families and their Mamas last year','List absent students in family','Show staff by department']
    for q in yes: assert plan(q),q
    for q in no: assert not plan(q),q
    print(f'{len(yes)+len(no)}/{len(yes)+len(no)} family directory routing checks passed.')
if __name__=='__main__': tests()


# Phase 13.8: explicit scope and operations
_legacy_plan = plan
_legacy_report = report

def plan(text):
    s = ' '.join(text.casefold().strip().rstrip('?.!').split())
    if re.fullmatch(r'(?:list|show|display|give me) (?:the )?(?:names? of )?(?:all )?(?:the )?current famil(?:y|ies)(?: (?:and|with) (?:their |the )?(?:mamas?|family mothers?))?', s):
        return 'current_names' if not re.search(r'mama|mother',s) else 'current_directory'
    if re.fullmatch(r'(?:how many current families(?: do we have| are there)?|(?:show )?(?:the )?total number of current families)',s):
        return 'current_count'
    if re.fullmatch(r'(?:how many students are in each family|(?:show|count|list) (?:current )?students (?:by|per|in each) family)',s):
        return 'current_students'
    if re.fullmatch(r'(?:show|list|display) (?:all )?current families without (?:a )?(?:mamas?|family mothers?)',s):
        return 'current_missing'
    if re.fullmatch(r'(?:list|show|display) (?:the )?(?:names? of )?all famil(?:y|ies) (?:and|with) (?:their |the )?(?:mamas?|family mothers?)',s):
        return 'all_directory'
    return 'active_directory' if _legacy_plan(s) else None

def report(operation='active_directory'):
    if operation == 'active_directory':
        return _legacy_report()
    from django.utils import timezone
    from django.db.models import Count, Q
    from registry.models import Family
    from .asyv_employment import eligible_family_mama
    q=Family.objects.all().select_related('grade','mama__user','mama__position','mama__department__parent')
    q=q.annotate(current_students=Count('students',filter=Q(students__status='ongoing'),distinct=True))
    if operation != 'all_directory':
        q=q.filter(current_students__gt=0)
    q=q.order_by('grade__name','grade__start_academic_year__start_date','name','pk')
    # Phase 18 structured tables
    records=[]
    rows=[]; missing=invalid=valid=0
    for f in q:
        label=f'{f.name} ({f.grade.name})'
        a=f.mama
        if not a:
            name='Not assigned'; missing+=1
        elif not eligible_family_mama(a):
            name=(a.user.names or 'Unnamed staff')+' (assignment needs review)'; invalid+=1
        else:
            name=a.user.names or 'Unnamed staff'; valid+=1
        if operation=='current_directory':
            from .asyv_structured import gender_counts
            # Use the same ongoing-student population as the existing family report.
            counts=gender_counts(f.students.filter(status='ongoing').values_list('pk','user__gender').distinct())
            records.append(dict(family=f.name,cohort=f.grade.name,mama=name,**counts))
        if operation=='current_missing' and a: continue
        value=f.current_students if operation=='current_students' else ('Current family' if operation=='current_names' else name)
        rows.append({'label':label,'value':value})
    total=valid+missing+invalid
    if operation=='current_count': rows=[{'label':'Current families','value':total}]
    title={'current_names':'Current families','current_count':'Current family count','current_students':'Current students by family','current_missing':'Current families without Mamas','current_directory':'Current families and their Mamas','all_directory':'All registered families and their Mamas'}[operation]
    summary=f'{total} families in scope: {valid} eligible Mama assignments, {missing} unassigned, {invalid} requiring review.'
    if operation=='current_students': summary=f'{sum(r["value"] for r in rows)} ongoing students across {total} families.'
    note='Current means at least one StudentProfile with status ongoing, irrespective of the family active flag. All registered families includes historical and inactive families. Disabled login alone does not invalidate a current family-linked Mama appointment. No student identities returned.'
    from .asyv_structured import structured
    table=structured([('family','Family'),('cohort','Cohort'),('mama','Mama'),('boys','Boys'),('girls','Girls'),('unknown','Unspecified gender'),('total','Total')],records) if operation=='current_directory' else None
    from .asyv_structured import append_total, family_totals
    if table is not None: append_total(table, family_totals(records), 'family')
    return {'structured_table':table,'mode':'live','title':title,'rows':rows,'unit': 'students' if operation=='current_students' else ('families' if operation=='current_count' else ('Status' if operation=='current_names' else 'Mama')),'message':summary,'source':'registry.Family / StudentProfile / StaffAssignment','period':f'Current snapshot: {timezone.localdate()}','as_of':timezone.now().isoformat(),'output':'table','narrative':{'summary':summary,'findings':[f'Families: {total}',f'Unassigned: {missing}',f'Assignments requiring review: {invalid}'],'recommendations':['Review family assignments.'] if missing or invalid else [],'limitations':note}}

# Phase 14: compositional roster queries, using existing family authorization.
_phase14_plan = plan
_phase14_report = report
def plan(text):
    from .asyv_query_planner import plan as query_plan
    p=query_plan(text)
    return p if p is not None else _phase14_plan(text)
def report(operation='active_directory'):
    if isinstance(operation,tuple):
        from .asyv_query_planner import report as query_report
        return query_report(operation)
    return _phase14_report(operation)

# Phase 21.4.4 field projection
from .asyv_field_projection import parse as _field_parse, finish as _field_finish
_field_previous_plan=plan
_field_previous_report=report
def plan(text):
    fields=_field_parse(text,'families')
    return 'fields:'+','.join(fields) if fields else _field_previous_plan(text)
def report(operation='active_directory'):
    if not isinstance(operation,str) or not operation.startswith('fields:'): return _field_previous_report(operation)
    fields=operation.split(':',1)[1].split(','); data=_field_previous_report('current_directory')
    t=data.get('structured_table')
    if not isinstance(t,dict): return {'mode':'live','message':'Current family structured report unavailable. No substitute report executed.'}
    records=t.get('records',[])
    return _field_finish('Current family directory',fields,records,data.get('source','registry.Family'),data.get('period','Current snapshot'),'Current family roster; linked Mama is a registered assignment, not independent employment verification. Totals follow the existing family report.',data.get('as_of'))
