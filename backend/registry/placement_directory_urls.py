from django.urls import path
from .placement_directory import NamedPlacements
urlpatterns = [path('named-placements/', NamedPlacements.as_view())]
