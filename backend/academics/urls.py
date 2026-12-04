from django.urls import path
from . import api
urlpatterns = [
    path('named-teacher-history/', api.named_teacher_assignment_history),

    path('choices/<slug:resource>/', api.search_choices),
    path('records/<slug:resource>/', api.RecordViewSet.as_view({'get':'list', 'post':'create'})),
    path('records/<slug:resource>/<int:pk>/', api.RecordViewSet.as_view({'get':'retrieve', 'patch':'partial_update', 'delete':'destroy'})),
    path('generate-classes/', api.generate_classes),
    path('place-student/', api.place_student),
    path('close-enrollment/', api.close_enrollment),
    path('transfer-student/', api.transfer_student),
    path('student-history/<int:student_id>/', api.student_academic_history),
    path('assign-teacher/', api.assignment_change),
    path('end-assignment/', api.end_assignment),
    path('record-activity/', api.record_activity),
    path('update-progress/', api.update_progress),
    path('coverage/', api.coverage),
    path('units-topics/<int:class_subject_id>/', api.topic_detail),
]

# Additive sub-subject routes (do not remove existing academic routes).
from . import subsubjects_api as sub
urlpatterns += [
    path('sub-subjects/', sub.catalogue),
    path('sub-subjects/create/', sub.create_sub_subject),
    path('sub-subjects/activate/', sub.activate_sub_subject),
    path('sub-subjects/class-list/', sub.class_sub_subjects),
    path('sub-subjects/class-roster/', sub.class_subject_roster),
    path('sub-subjects/allocate/', sub.allocate_topics),
    path('sub-subjects/assign/', sub.assign_sub_teacher),
    path('sub-subjects/end-assignment/', sub.end_sub_teacher),
    path('sub-subjects/progress/', sub.update_sub_progress),
    path('sub-subjects/activity/', sub.record_sub_activity),
    path('sub-subjects/coverage/', sub.sub_coverage),
    path('sub-subjects/parent-coverage/', sub.parent_coverage),
]

# ASYV_HISTORICAL_REPORTS_V1
from . import historical_reports as historical
urlpatterns += [
    path('historical-records/<int:student_id>/', historical.academic_records),
    path('historical-records/user/<int:user_id>/', historical.academic_records),
    path('historical-records/<int:student_id>/<int:enrollment_id>/pdf/', historical.academic_pdf),
    path('historical-records/<int:student_id>/transcript/pdf/', historical.academic_pdf),
]

from .historical_analytics import analytics as historical_analytics
urlpatterns += [path('historical-analytics/', historical_analytics)]
