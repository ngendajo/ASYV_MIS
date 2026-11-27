from django.urls import path
from .api import Catalog,Countries,History,TagHistory,Analytics
urlpatterns=[
    path('terms/',Catalog.as_view()),
    path('countries/',Countries.as_view()),
    path('history/',History.as_view()),
    path('history/<str:history_type>/<int:pk>/',TagHistory.as_view()),
    path('analytics/',Analytics.as_view()),
]
