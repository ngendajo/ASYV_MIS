"""Academic year choices for authenticated ASYV MIS users."""
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from registry.models import AcademicYear


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def academic_year_choices(request):
    today = timezone.localdate()
    years = list(AcademicYear.objects.all().order_by('-start_date', '-id'))
    current = next(
        (y for y in years if y.start_date and y.end_date and y.start_date <= today <= y.end_date),
        None,
    )
    return Response({
        'today': today.isoformat(),
        'current_id': current.pk if current else None,
        'results': [
            {
                'id': y.pk,
                'name': str(getattr(y, 'name', '') or y),
                'start_date': y.start_date.isoformat() if y.start_date else None,
                'end_date': y.end_date.isoformat() if y.end_date else None,
                'is_current': bool(current and y.pk == current.pk),
            }
            for y in years
        ],
    })
