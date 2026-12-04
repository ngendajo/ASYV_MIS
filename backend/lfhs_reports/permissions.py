from rest_framework.permissions import BasePermission
from .models import LFHSDepartmentLeader, LFHSDepartmentMember

MANAGEMENT = {'superadmin','school_admin','school administrator','school principal','principal','system administrator'}
CRC_NAMES = {'crc officer','careers officer','career officer','college counselor','college counsellor','crc staff'}
LIB_NAMES = {'librarian','library officer','library staff'}

def role_names(user):
    if not user or not user.is_authenticated: return set()
    roles = set()
    if user.is_superuser: roles.add('superadmin')
    # Organizational roles are derived from registry assignments, NOT Django is_staff.
    try:
        from registry.models import StaffAssignment
        for assignment in StaffAssignment.objects.filter(user=user).select_related('position'):
            pos = assignment.position
            roles.add(str(getattr(pos,'name',getattr(pos,'position_name',''))).strip().lower())
    except (ImportError,AttributeError):
        pass
    try:
        roles |= {name.lower() for name in user.groups.values_list('name',flat=True)}
    except AttributeError: pass
    return roles

def management(user): return bool(role_names(user) & MANAGEMENT)
def crc_staff(user):
    from registry.position_dashboards import active_dashboard_roles, has_program_oversight
    if not user or not user.is_authenticated or not user.is_active or getattr(user, 'life_status', '') == 'died':
        return False
    return has_program_oversight(user) or any(r['key'] in ('crc_lead', 'school_leadership') for r in active_dashboard_roles(user))
def librarian(user):
    from registry.position_dashboards import active_dashboard_roles, has_program_oversight, canonical
    if not user or not user.is_authenticated or not user.is_active or canonical(getattr(user,'life_status',''))=='died':
        return False
    return has_program_oversight(user) or any(r['key'] in {'lfhs_librarian','school_leadership'} for r in active_dashboard_roles(user)) or user.groups.filter(name__in=['School Administrators','System Administrators']).exists()

def hod_departments(user): return LFHSDepartmentLeader.objects.filter(teacher=user,end_date__isnull=True).values_list('department_id',flat=True)
def is_hod(user): return management(user) or LFHSDepartmentLeader.objects.filter(teacher=user,end_date__isnull=True).exists()
def teacher(user):
    if management(user): return True
    try:
        from academics.models import TeachingAssignment
        if TeachingAssignment.objects.filter(teacher=user).exists(): return True
    except (ImportError,AttributeError): pass
    return bool(role_names(user)&{'teacher','hod','head of department'}) or LFHSDepartmentMember.objects.filter(teacher=user,end_date__isnull=True).exists()

class OperationalPermission(BasePermission):
    def has_permission(self,request,view):
        if not request.user or not request.user.is_authenticated: return False
        area=getattr(view,'area','')
        if area=='library': return librarian(request.user)
        if area=='crc': return crc_staff(request.user)
        if area=='school': return management(request.user)
        if area=='department': return is_hod(request.user)
        if area=='staffing': return management(request.user) if request.method not in ('GET','HEAD','OPTIONS') else (management(request.user) or is_hod(request.user))
        if area=='teacher': return teacher(request.user) or is_hod(request.user)
        return False
