from datetime import timedelta

from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import DailyVisitor, OnlinePresence, User
from .views import directory_flags


class OnlineUsers(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        if user.must_change_password or user.life_status == 'died' or not request.auth:
            raise PermissionDenied()
        now = timezone.now()
        OnlinePresence.objects.update_or_create(token=request.auth, defaults={'last_seen': now})
        DailyVisitor.objects.get_or_create(day=timezone.localdate(now), user=user,
                                           school_code=user.school_code)
        users = User.objects.filter(
            is_active=True, must_change_password=False,
            auth_token__onlinepresence__last_seen__gte=now - timedelta(seconds=90),
        ).exclude(life_status='died')
        if not user.is_superuser:
            users = users.filter(school_code=user.school_code)
        data = {'school': None if user.is_superuser else user.school_code}
        if request.data.get('details') is True:
            if not directory_flags(user)['can_view_directory']:
                raise PermissionDenied()
            data['users'] = list(users.order_by('school_code', 'names', 'pk')
                                 .values('names', 'school_code'))
            data['count'] = len(data['users'])
        else:
            data['count'] = users.count()
        response = Response(data)
        add_never_cache_headers(response)
        return response
