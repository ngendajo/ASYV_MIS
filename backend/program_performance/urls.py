from .people_popup import people_popup
from . import kpi_detail
from django.urls import path
from . import views
from health_catalog.views import health_problem_choices
urlpatterns = [
    path('people-popup/', people_popup),
    path('attendance-details/', views.attendance_details),
    path('terms/', views.terms),
    path('breakdown/', views.weekly_breakdown),
    path('dashboard/', views.dashboard),
    path('targets/', views.update_target),
    path('events/', views.events),
    path('health-problems/', health_problem_choices),
    path('kpi-detail/', kpi_detail.kpi_detail),
    path('students/', views.student_choices),
    path('leap-roster/', views.leap_roster),
    path('leap-save/', views.save_leap),
    path('actions/', views.actions),
    path('action-staff/', views.action_staff_options),
]
