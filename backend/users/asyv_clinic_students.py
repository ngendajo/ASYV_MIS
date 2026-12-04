import re
from datetime import date

def plan(text, context=None):
    s=' '.join(text.casefold().strip().rstrip('?.!').split())
    if s in ('list them','show them','show their names','list their names','list the students','even list them','even liste them','count them'):
        if isinstance(context,dict) and context.get('scope')=='clinic_students':
            try:
                lo=date.fromisoformat(context['start']); hi=date.fromisoformat(context['end'])
                if 0 <= (hi-lo).days <= 730 and isinstance(context.get('current'),bool):
                    return ('count' if s=='count them' else 'list',f'from {lo} to {hi}',context['current'])
            except (KeyError,TypeError,ValueError): pass
        return None
    period=r'today|yesterday|(?:this|last|current|previous) (?:week|month|term|academic year)|last [1-9]\d{0,2} days|(?:academic year )?\d{4}[-/]\d{4}|(?:from|between) \d{4}-\d{2}-\d{2} (?:to|and) \d{4}-\d{2}-\d{2}'
    m=re.fullmatch(r'(how many|count|list|show|who are|who were)(?: the)? (current )?students(?: who)? (?:attended|visited|went to|have visited|have attended|attend|visiting) (?:the )?clinic(?: (?:in |during |for )?('+period+r'))?',s)
    if not m: return None
    return ('count' if m[1] in ('how many','count') else 'list',m[3] or 'current academic year',bool(m[2]))

def report(p):
    from django.utils import timezone
    from django.db.models import Count,Max
    from registry.models import AcademicYear
    from program_performance.models import OperationalEvent
    from .asyv_period import resolve
    from .asyv_structured import structured
    operation,spec,current=p
    today=timezone.localdate()
    if spec in ('current academic year','this academic year') and AcademicYear.objects.filter(start_date__lte=today,end_date__gte=today).count()!=1:
        raise ValueError('A unique current academic year is required.')
    lo,hi,_=resolve(spec,today)
    q=OperationalEvent.objects.filter(kind='clinic_visit',day__range=(lo,hi))
    unlinked=q.filter(student__isnull=True).count()
    q=q.filter(student__isnull=False)
    if current: q=q.filter(student__status='ongoing').exclude(student__user__life_status__iexact='died')
    n=q.order_by().values('student_id').distinct().count(); visits=q.count()
    title=('Current students' if current else 'Distinct students')+' with recorded clinic visits'
    summary=f'{n} distinct students made {visits} recorded clinic visits in the selected period.'
    note=f'Counts recorded clinic visits linked to a student; {unlinked} unlinked visit records excluded. Multiple visits by one student count once in the population. No diagnosis or clinical notes included. '+('Restricted to currently ongoing students.' if current else 'Includes students with recorded visits regardless of current enrollment status.')
    data=dict(mode='live',title=title,rows=[dict(label='Distinct students',value=n)],unit='students',message=summary,source='program_performance.OperationalEvent',period=f'{lo} to {hi}',as_of=timezone.now().isoformat(),output='table' if operation=='list' else 'all',narrative=dict(summary=summary,findings=[f'Recorded linked visits: {visits}.'],recommendations=[],limitations=note),conversation_context=dict(scope='clinic_students',start=str(lo),end=str(hi),current=current))
    if operation=='list':
        # Bound response size; never silently truncate a named report.
        if n>2000: raise ValueError('Too many students for one directory. Choose a shorter period.')
        records=[dict(name=x['student__user__names'],reg=x['student__user__reg_number'] or 'Not recorded',visits=x['visits'],last_visit=str(x['last_visit'])) for x in q.order_by().values('student_id','student__user__names','student__user__reg_number').annotate(visits=Count('pk'),last_visit=Max('day')).order_by('student__user__names','student_id')]
        data['structured_table']=structured([('name','Student name'),('reg','Registration number'),('visits','Recorded visits'),('last_visit','Last recorded visit')],records)
    return data
