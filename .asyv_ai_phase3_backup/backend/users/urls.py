from .ai_demo import AIDemoView
from django.urls import path
from .views import LoginView,GoogleLoginView,LogoutView,MeView,UserListCreateView,UserDetailView
urlpatterns=[
 path("ai/demo/", AIDemoView.as_view()),
 path('auth/login/',LoginView.as_view()),
 path('auth/google/',GoogleLoginView.as_view()),
 path('auth/logout/',LogoutView.as_view()),
 path('auth/me/',MeView.as_view()),
 path('users/',UserListCreateView.as_view()),
 path('users/<int:pk>/',UserDetailView.as_view()),
]
