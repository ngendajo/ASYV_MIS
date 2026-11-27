from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from registry.position_dashboards import has_program_oversight
from program_performance.views import may
from .models import HealthProblem


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def health_problem_choices(request):
    """Search names only; never return student or clinical case information."""
    u = request.user
    if not (u.is_superuser or has_program_oversight(u) or may(u, 'clinic', write=True)):
        return Response({'detail': 'Not authorized.'}, status=403)
    query = request.query_params.get('q', '').strip()[:180]
    queryset = HealthProblem.objects.filter(is_active=True)
    if query:
        queryset = queryset.filter(name__icontains=query)
    return Response({'results': list(queryset.values('id', 'name')[:100])})
