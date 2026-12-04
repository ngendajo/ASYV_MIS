"""Read-only, administrator-scoped, named class enrollments for ASYV MIS UI.
No model/schema changes. Primary keys are returned only for form submissions.
"""
from django.db.models import Q
from rest_framework.response import Response
from rest_framework.views import APIView
from users.views import IsSystemAdministrator
from academics.models import ClassEnrollment


class NamedPlacements(APIView):
    permission_classes = [IsSystemAdministrator]

    def get(self, request):
        try:
            page = max(1, int(request.query_params.get('page', 1)))
            year_id = int(request.query_params['academic_year'])
        except (ValueError, TypeError, KeyError):
            return Response({'detail': 'Valid academic_year and page required'}, status=400)
        q = request.query_params.get('q', '').strip()[:100]
        active_only = request.query_params.get('active_only') == '1'
        qs = (ClassEnrollment.objects
              .filter(academic_class__academic_year_id=year_id)
              .select_related('student__user', 'academic_class__level_combination__level',
                              'academic_class__level_combination__combination', 'academic_class__grade')
              .order_by('student__user__names', 'pk'))
        if active_only:
            qs = qs.filter(status='active', exited_on__isnull=True)
        if q:
            qs = qs.filter(Q(student__user__names__icontains=q)
                           | Q(student__user__reg_number__icontains=q)
                           | Q(academic_class__level_combination__combination__name__icontains=q))
        total = qs.count()
        data = []
        for e in qs[(page - 1) * 30:page * 30]:
            c = e.academic_class
            lc = c.level_combination
            class_name = ' '.join(filter(None, [lc.level.name, (lc.combination.name if lc.combination_id else ''), c.section]))
            data.append({'id': e.pk, 'student_name': e.student.user.names,
                         'registration_number': e.student.user.reg_number,
                         'class_name': class_name, 'grade_name': c.grade.name if c.grade_id else '',
                         'enrolled_on': e.enrolled_on, 'exited_on': e.exited_on,
                         'status': e.status})
        return Response({'count': total, 'page': page, 'results': data})
