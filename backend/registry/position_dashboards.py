"""Scoped, authenticated dashboard grants from current staff position assignments.

Dashboard permissions and attendance writes rely on active assignments; a displayed
button never serves as authorization. Superusers retain the original full dashboard.
"""
import re
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import StaffAssignment


def canonical(text):
    return re.sub(r'[^a-z0-9]+', ' ', (text or '').casefold()).strip()

ROLE_NAMES = {
    'school_leadership': {
        'school administrator', 'school admin', 'school administration officer',
        'school principal', 'principal', 'head of school', 'headteacher', 'head teacher',
    },
    'student_support': {
                'psychosocial worker', 'psycho social worker', 'psycho social officer',
        'psychosocial counselor', 'psychosocial counsellor', 'psychosocial officer',
    },
    'health_living_director': {'health and living director', 'healthy living director', 'director of healthy living', 'director of health and living'},
    'student_life_director': {'student life director', 'director of student life'},
    'program_director': {'program director', 'programme director', 'director of programs', 'director of programmes'},
    'ceo': {'ceo', 'chief executive officer', 'executive director'},
    'health_nurse': {'health nurse', 'school nurse', 'nurse'},
    'public_health_officer': {'public health officer', 'school public health officer'},
    'leap_coordinator': {'leap coordinator', 'ep coordinator', 'enrichment programs coordinator', 'enrichment programme coordinator', 'head of leap'},
    'crc_lead': {'crc lead', 'career resources center lead', 'career resources centre lead', 'career officer', 'college counselor', 'college counsellor', 'crc staff'},
}
ROLE_LABELS = {
    'school_leadership': 'School Leadership',
    'student_support': 'Student Life & Psychosocial',
    'health_living_director': 'Health and Living Director',
    'student_life_director': 'Student Life Director',
    'program_director': 'Program Director',
    'ceo': 'CEO',
    'health_nurse': 'Health Nurse',
    'public_health_officer': 'Public Health Officer',
    'leap_coordinator': 'LEAP Coordinator',
    'crc_lead': 'Career Resources Centre',
}


def active_dashboard_roles(user):
    if not user.is_authenticated or not user.is_active or canonical(getattr(user, 'life_status', '')) == 'died':
        return []
    today = timezone.localdate()
    assignments = (StaffAssignment.objects.filter(user=user)
                   .select_related('department', 'position')
                   .order_by('-is_primary', 'position__name'))
    roles = []
    for item in assignments:
        if item.start_date and item.start_date > today:
            continue
        if item.end_date and item.end_date < today:
            continue
        normalized = canonical(item.position.name)
        for role, aliases in ROLE_NAMES.items():
            if normalized in aliases and role not in [r['key'] for r in roles]:
                roles.append({'key': role, 'label': ROLE_LABELS[role],
                              'position': item.position.name, 'department': item.department.name,
                              'is_primary': item.is_primary})
                break
    return roles


def has_dashboard_role(user, *keys):
    return bool(user.is_authenticated and user.is_active and (
        user.is_superuser or any(r['key'] in keys for r in active_dashboard_roles(user))
    ))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_position_dashboards(request):
    person = request.user
    if not person.is_active or canonical(person.life_status) == 'died':
        return Response({'detail': 'Account is not eligible for staff dashboards.'}, status=403)
    roles = active_dashboard_roles(person)
    return Response({
        'is_superuser': person.is_superuser,
        'roles': roles if not person.is_superuser else [],
        'default_role': roles[0]['key'] if roles and not person.is_superuser else None,
        'can_view_directory': has_program_oversight(person),
        'can_manage_people': person.is_superuser,
        'can_manage_school': person.is_superuser or person.groups.filter(
            name__in=('School Administrators', 'System Administrators')).exists(),
    })


# CEO and Program Director are the same program-oversight permission tier.
# Superuser is an additional, unrestricted system-administration tier.
OVERSIGHT_ROLES = frozenset({'ceo', 'program_director'})

def has_program_oversight(user):
    return bool(user and user.is_authenticated and user.is_active
                and canonical(getattr(user, 'life_status', '')) != 'died'
                and (user.is_superuser or any(
                    entry['key'] in OVERSIGHT_ROLES for entry in active_dashboard_roles(user))))
