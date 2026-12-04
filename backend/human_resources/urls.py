from django.urls import path
from . import views
urlpatterns=[path('me/',views.me),path('staff/',views.directory),path('availability/',views.availability),path('leave/',views.leaves),path('leave/<uuid:reference>/decision/',views.decision),path('options/',views.options),path('register/',views.register),path('reporting-line/',views.reporting_line)]
urlpatterns += [path('catalog/<str:kind>/',views.catalog)]

urlpatterns += [path('staff/update/',views.update_staff_profile),path('leave/export/',views.leave_export)]
