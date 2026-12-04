"""Reporting eligibility, deliberately separate from authentication and access."""

def care_department(department):
    name=department.name.strip().casefold()
    if name in ('parental & wellness','parental and wellness'):
        return True
    if name != 'parental form':
        return False
    seen=set()
    parent=department.parent
    while parent and parent.pk not in seen:
        if parent.name.strip().casefold() in ('student life','student life department'):
            return True
        seen.add(parent.pk)
        parent=parent.parent
    return False


def assignment_valid(a, today):
    return bool(a and a.user_id and a.position_id and a.department_id
        and a.user.life_status != 'died'
        and a.position.name.strip().casefold() in ('mama','family mother')
        and (a.start_date is None or a.start_date <= today)
        and (a.end_date is None or a.end_date >= today)
        and care_department(a.department))


def current_mama_ids():
    from registry.models import Family, StaffAssignment
    from django.utils import timezone
    linked=Family.objects.filter(students__status='ongoing',mama__isnull=False).order_by().values('mama_id').distinct()
    assignments=StaffAssignment.objects.filter(pk__in=linked).select_related('user','position','department__parent')
    today=timezone.localdate()
    return {a.pk for a in assignments if assignment_valid(a,today)}


def eligible_family_mama(a):
    # Preserve ordinary reporting eligibility, supplement with current family evidence.
    from registry.models import eligible_family_mama as original
    return original(a) or bool(a and a.pk in current_mama_ids())
