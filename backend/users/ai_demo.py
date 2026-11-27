from rest_framework.views import APIView
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from registry.position_dashboards import has_program_oversight, active_dashboard_roles, canonical

ALL_KEYS = {'attendance','gender','curriculum','department','clinic','leap','alumni'}

def allowed_keys(user):
    if not user.is_authenticated or not user.is_active or canonical(getattr(user, 'life_status', '')) == 'died' or getattr(user, 'must_change_password', False):
        return set()
    if has_program_oversight(user):
        return ALL_KEYS.copy()
    keys = set()
    for role in active_dashboard_roles(user):
        if role['key'] == 'school_leadership' and canonical(role['position']) in {'school principal','principal','head of school','headteacher','head teacher'}:
            keys.update({'attendance','gender','curriculum','alumni'})
        elif role['key'] == 'health_living_director':
            keys.add('clinic')
        elif role['key'] == 'student_life_director':
            keys.add('leap')
    return keys

class AIExecutivePermission(BasePermission):
    def has_permission(self, request, view):
        return bool(allowed_keys(request.user))

# Fictional presentation fixtures only. No database analytics or model calls.
DATA = {
 'attendance': ('Attendance by academic level', ['EY','S4','S5','S6'], [96,94,97,98], '%'),
 'gender': ('Student population by gender', ['Female','Male'], [245,255], ' students'),
 'curriculum': ('Curriculum completion', ['EY','S4','S5','S6'], [74,82,79,88], '%'),
 'department': ('Departmental target completion', ['School','Healthy Living','Student Life'], [82,91,86], '%'),
 'clinic': ('Monthly clinic activity', ['September','October','November'], [48,63,51], ' visits'),
 'leap': ('LEAP participation', ['Sport','Club','EP Art','EP Science'], [120,85,64,72], ' participants'),
 'alumni': ('Alumni employment outcomes', ['Employed','Self-employed','Seeking work'], [160,75,35], ' alumni'),
}
class AIDemoView(APIView):
    permission_classes = [AIExecutivePermission]
    def get(self, request):
        return Response({'enabled': True, 'mode': 'demo', 'topics': sorted(allowed_keys(request.user))})
    def post(self, request):
        q = request.data.get('question')
        if not isinstance(q, str) or not q.strip() or len(q) > 1000:
            return Response({'detail': 'Enter a question of 1–1000 characters.'}, status=400)
        text = q.lower()
        aliases = [('attendance', ('attendance','absen')), ('gender', ('gender','population','boys','girls')), ('curriculum', ('curriculum','completion of subjects')), ('department', ('department','target')), ('clinic', ('clinic','health')), ('leap', ('leap','participation')), ('alumni', ('alumni','employment'))]
        key = next((k for k, terms in aliases if any(t in text for t in terms)), None)
        if key and key not in allowed_keys(request.user):
            return Response({'mode':'demo','message':'This topic is outside your authorized AI analytics scope.'})
        if not key:
            return Response({'mode':'demo','message':'Choose one of the suggested questions for your authorized department. Live AI is not connected yet.'})
        title, labels, values, unit = DATA[key]
        return Response({'mode':'demo','message':'Illustrative figures only, not ASYV records. '+labels[values.index(max(values))]+' has the highest value in this example.','title':title,'unit':unit,'rows':[{'label':l,'value':v} for l,v in zip(labels,values)]})
