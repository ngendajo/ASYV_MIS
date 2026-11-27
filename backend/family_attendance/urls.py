from django.urls import path
from . import views
urlpatterns = [
    path('scopes/',views.scopes),
    path('roster/',views.daily_roster),
    path('save/',views.save_attendance),
    path('summary/',views.daily_summary),
]
