"""Strict date parsing; no generated SQL or external AI."""
import re
from datetime import date, timedelta

DATED = {'attendance','family','clinic','public_health','leap_attendance','crc',
         'lfhs_coverage','lfhs_activities','lfhs_assessments','lfhs_notebooks','lfhs_hod'}
PATTERN = r'(?:for |during |in )?(?:the )?(?P<period>today|yesterday|(?:this|last|current|previous) (?:week|month|term|academic year)|last [1-9]\d{0,2} days|term [123](?: of \d{4}[-/]\d{4})?|(?:academic year )?\d{4}[-/]\d{4}|(?:between|from) \d{4}-\d{2}-\d{2} (?:and|to) \d{4}-\d{2}-\d{2})$'

# Phase 13.3 numbered academic weeks
_WEEK_SPEC = r'week\s+(\d{1,2})\s+(?:of\s+)?((?:this|current|last|previous)\s+term|term\s+[123](?:\s+of\s+\d{4}[-/]\d{4})?)'

def _split_numbered_week(text):
    text = ' '.join(text.strip().rstrip('?.! ').casefold().split())
    m = re.search(r'(?:^|\s)(?:for |during |in )?(?P<week>'+_WEEK_SPEC+r')$', text)
    if m:
        return text[:m.start()].strip(), m.group('week')
    return None

def _numbered_week_range(spec, today, term_resolver):
    m = re.fullmatch(_WEEK_SPEC, spec, re.I)
    if not m:
        return None
    number = int(m.group(1))
    if number < 1:
        raise ValueError('Academic weeks start at week 1.')
    term_start, term_end, _ = term_resolver(m.group(2), today)
    monday = term_start - timedelta(days=term_start.weekday())
    start = max(term_start, monday + timedelta(weeks=number-1))
    end = min(term_end, today, monday + timedelta(weeks=number-1, days=6))
    if start > end:
        raise ValueError('That academic week is outside the term or has not started yet.')
    return start, end, spec

def split(text):
    numbered = _split_numbered_week(text)
    if numbered is not None: return numbered
    # Phase 8 routing normalization fix
    text = " ".join(text.strip().rstrip("?!. ").casefold().split())
    m=re.search(r'(?:^|\s)'+PATTERN,text,re.I)
    return (text[:m.start()].strip(),m.group('period').lower()) if m else (text,None)

def match(text,prompts):
    base,spec=split(text)
    if not spec: return None,None
    for key,prompt in prompts.items():
        pbase,_=split(prompt.lower())
        if base==pbase: return key,spec
    return None,spec

def resolve(spec,today=None):
    from django.utils import timezone
    from registry.models import AcademicYear,Term
    today=today or timezone.localdate()
    numbered = _numbered_week_range(spec, today, resolve)
    if numbered is not None: return numbered
    day=timedelta(days=1)
    year=None
    if spec=='today': lo=hi=today
    elif spec=='yesterday': lo=hi=today-day
    elif spec in ('this week','current week','last week','previous week'):
        lo=today-timedelta(days=today.weekday())
        if spec.startswith(('last','previous')): lo-=timedelta(days=7)
        hi=min(today,lo+timedelta(days=6))
    elif spec in ('this month','current month','last month','previous month'):
        lo=today.replace(day=1)
        if spec.startswith(('last','previous')): hi=lo-day; lo=hi.replace(day=1)
        else: hi=today
    elif re.fullmatch(r'last [1-9]\d{0,2} days',spec):
        n=int(spec.split()[1]); lo=today-timedelta(days=n-1); hi=today
    elif spec.startswith(('between ','from ')):
        lo,hi=map(date.fromisoformat,re.findall(r'\d{4}-\d{2}-\d{2}',spec))
    else:
        current=AcademicYear.objects.filter(start_date__lte=today,end_date__gte=today).order_by('-start_date','pk').first()
        ym=re.search(r'(\d{4})[-/](\d{4})',spec)
        if ym:
            a,b=ym.groups(); year=AcademicYear.objects.filter(name__in=[a+'-'+b,a+'/'+b]).first()
        elif spec in ('last academic year','previous academic year'):
            year=AcademicYear.objects.filter(end_date__lt=current.start_date if current else today).order_by('-end_date','pk').first()
        else: year=current
        if spec in ('last term','previous term'):
            current_term=Term.objects.filter(start_date__lte=today,end_date__gte=today).first()
            term=Term.objects.filter(end_date__lt=current_term.start_date if current_term else today).order_by('-end_date','pk').first()
            if not term: raise ValueError('No previous term is configured.')
            year=term.academic_year; lo,hi=term.start_date,term.end_date
        elif not year: raise ValueError('Requested academic year is not configured.')
        elif 'term' in spec:
            tm=re.search(r'term ([123])',spec)
            qs=Term.objects.filter(academic_year=year)
            term=(qs.filter(number=int(tm.group(1))) if tm else qs.filter(start_date__lte=today,end_date__gte=today)).first()
            if not term: raise ValueError('Requested term is not configured.')
            lo,hi=term.start_date,min(today,term.end_date)
        else: lo,hi=year.start_date,min(today,year.end_date)
    if lo>hi or hi>today: raise ValueError('Choose a valid reporting range ending no later than today.')
    if (hi-lo).days>730: raise ValueError('Choose a reporting range of at most two years.')
    return lo,hi,spec
