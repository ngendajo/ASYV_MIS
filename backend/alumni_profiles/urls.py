from django.urls import path
from .api import ReferenceDirectory, AlumniPostSchoolHistory

urlpatterns = [
    path('references/<str:kind>/', ReferenceDirectory.as_view(), name='alumni-postschool-references'),
    path('history/<int:user_id>/', AlumniPostSchoolHistory.as_view(), name='alumni-postschool-history'),
]
