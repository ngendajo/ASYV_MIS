from datetime import timedelta

from django.db.models import Count, F
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from .models import DailyVisitor, SiteLoads
from .views import directory_flags


class LoadThrottle(AnonRateThrottle):
    scope = 'site_load'
    rate = '120/min'


class RecordLoad(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [LoadThrottle]

    def post(self, request):
        today = timezone.localdate()
        SiteLoads.objects.get_or_create(day=today)
        SiteLoads.objects.filter(day=today).update(total=F('total') + 1)
        return Response(status=204)


class VisitStatistics(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        if user.must_change_password or not directory_flags(user)['can_view_directory']:
            raise PermissionDenied()
        span = request.query_params.get('days', '30')
        if span not in ('7', '30', '90'):
            raise ValidationError('Choose 7, 30 or 90 days.')
        end = timezone.localdate()
        start = end - timedelta(days=int(span)-1)
        visitors = DailyVisitor.objects.filter(day__range=(start, end))
        if not user.is_superuser:
            visitors = visitors.filter(school_code=user.school_code)
        counts = dict(visitors.values('day').annotate(n=Count('user', distinct=True))
                      .values_list('day', 'n'))
        people = visitors.values('user_id').annotate(days=Count('day', distinct=True))
        days = [{'day': start + timedelta(days=i),
                 'visitors': counts.get(start + timedelta(days=i), 0)} for i in range(int(span))]
        data = {'school': None if user.is_superuser else user.school_code,
                'unique': people.count(), 'returning': people.filter(days__gt=1).count(),
                'days': days}
        if user.is_superuser:
            loads = dict(SiteLoads.objects.filter(day__range=(start, end)).values_list('day', 'total'))
            for row in days:
                row['loads'] = loads.get(row['day'], 0)
            data['loads'] = sum(loads.values())
        response = Response(data)
        add_never_cache_headers(response)
        return response
