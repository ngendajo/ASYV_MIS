from django.urls import path
from .admin_api import RegistryManage, FamilyMamaOptions
from .api import CategoryList,ReferenceOptions,PersonRegistration,BulkImport,DownloadTemplate,InitialPasswordChange
urlpatterns=[
    path('manage/family-mamas/', FamilyMamaOptions.as_view()),
    path('manage/<str:category>/', RegistryManage.as_view()),
    path('manage/<str:category>/<int:pk>/', RegistryManage.as_view()),
    path('directory/',CategoryList.as_view()),
    path('references/',ReferenceOptions.as_view()),
    path('people/',PersonRegistration.as_view()),
    path('people/<int:pk>/',PersonRegistration.as_view()),
    path('bulk/',BulkImport.as_view()),
    path('templates/<str:category>/<str:mode>/',DownloadTemplate.as_view()),
    path('auth/change-password/',InitialPasswordChange.as_view()),
]


# Additive administrator account security endpoints (ASYV MIS).
from django.urls import include as _asyv_include, path as _asyv_path
urlpatterns += [_asyv_path('account-security/', _asyv_include('registry.account_security_urls'))]

# Read-only student names and class placement listings (ASYV MIS).
from django.urls import include as _asyv_include, path as _asyv_path
urlpatterns += [_asyv_path('placement-directory/', _asyv_include('registry.placement_directory_urls'))]

from .position_dashboards import my_position_dashboards
urlpatterns += [path('my-position-dashboards/', my_position_dashboards)]

from django.urls import include as attendance_include
urlpatterns += [path('attendance/', attendance_include('family_attendance.urls'))]

# ASYV_MAMA_URLS_V1
from . import mama_dashboard as _mama
urlpatterns += [
    path('mama-dashboard/', _mama.dashboard),
    path('mama-dashboard/<int:family_id>/members/', _mama.members),
    path('mama-dashboard/<int:family_id>/students/<int:student_id>/', _mama.student),
    path('mama-dashboard/<int:family_id>/attendance/', _mama.attendance),
]

# ASYV_MAMA_REPORTS_V1
urlpatterns += [path('mama-dashboard/<int:family_id>/attendance-reports/', _mama.attendance_reports)]
