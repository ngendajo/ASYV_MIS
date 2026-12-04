from django.urls import path
from . import views

urlpatterns = [
    path('options/', views.options),
    path('activities/', views.activities),
    path('summary/', views.summary),
    path('targets/', views.residential_targets),
]
