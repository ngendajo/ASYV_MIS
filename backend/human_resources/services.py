from datetime import timedelta
from decimal import Decimal
from django.db.models import Q
from django.utils import timezone
from registry.models import StaffAssignment
from .models import SupervisorAssignment, PublicHoliday, LeaveRequest

def appointments():
    today=timezone.localdate()
    return StaffAssignment.objects.filter(Q(start_date__isnull=True)|Q(start_date__lte=today), Q(end_date__isnull=True)|Q(end_date__gte=today), department__is_active=True).exclude(user__life_status__iexact='died').select_related('user','department','position')

def norm(s): return ' '.join(s.casefold().replace('&','and').replace('-',' ').split())
def roles(u): return {norm(a.position.name) for a in appointments().filter(user=u)}
def is_hr(u): return u.is_superuser or bool(roles(u)&{'human resources manager','human resource manager','hr manager','human resources director','human resource director','hr director','human resources officer','human resource officer','hr officer','head of human resources'}) or u.groups.filter(name='HR Management').exists()
def executive(u): return u.is_superuser or bool(roles(u)&{'ceo','program director'})
def active_login(u): return u.is_active and u.life_status!='died' and not u.must_change_password

def current_family_mama(u):
    from registry.models import StudentProfile
    mama_ids = [a.pk for a in appointments().filter(user=u)
                if norm(a.position.name) in {'mama', 'family mother'}]
    return StudentProfile.objects.filter(
        family__mama_id__in=mama_ids, family__is_active=True, status='ongoing'
    ).exclude(user__life_status__iexact='died').exists()

def supervisor_for(u):
    # Directors' reporting lines take precedence over department assignment.
    r=roles(u)
    if 'ceo' in r: return None
    if 'program director' in r: target='ceo'
    elif r&{'school principal','student life director','health and living director'}: target='program director'
    elif current_family_mama(u):
        target = 'student life director'
    else:
        assignments=list(appointments().filter(user=u))
        primary=[a for a in assignments if a.is_primary]
        targets=set()
        for a in primary or assignments:
            d=a.department; seen=set(); names=set()
            while d and d.pk not in seen:
                seen.add(d.pk);names.add(norm(d.name));d=d.parent
            if names&{'school','school department','lfhs','liquidnet family high school','crc','career resource center','career resource centre','academics'}: targets.add('school principal')
            if names&{'student life','student life department','parental and wellness','parental wholeness','parental form','residential care','leap'}: targets.add('student life director')
            if names&{'healthy living','health and living','healthy living department','clinic','public health'}: targets.add('health and living director')
        if len(targets)!=1:
            override=SupervisorAssignment.objects.filter(employee=u).select_related('supervisor').first()
            if override:
                v=override.supervisor
                return v if v.pk!=u.pk and appointments().filter(user=v).exists() else None
            return None
        target=targets.pop()
    candidates={a.user_id:a.user for a in appointments().exclude(user=u) if norm(a.position.name)==target}
    return next(iter(candidates.values())) if len(candidates)==1 else None

def leave_days(start,end,leave_type,fraction):
    # All leave categories use working days, regardless of legacy calendar_days.
    if end < start or (end-start).days > 366:
        raise ValueError('Choose a valid date range of at most 367 days.')
    if fraction not in ('full','am','pm') or (fraction != 'full' and start != end):
        raise ValueError('Half-day leave must be on one date.')
    holidays = set(PublicHoliday.objects.filter(date__range=(start,end)).values_list('date',flat=True))
    days = [start+timedelta(days=i) for i in range((end-start).days+1)]
    n = sum(d.weekday() < 5 and d not in holidays for d in days)
    if not n:
        raise ValueError('No working days in this range (weekends and public holidays excluded).')
    return Decimal(n) if fraction == 'full' else Decimal('0.5')

def overlaps(user,start,end,statuses=('pending','approved')):
    return LeaveRequest.objects.filter(employee=user,status__in=statuses,start_date__lte=end,end_date__gte=start)
