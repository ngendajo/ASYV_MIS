from .ai_live import AILiveView
from django.urls import path
from .presence import OnlineUsers
from .visits import RecordLoad, VisitStatistics
from .views import LoginView,GoogleLoginView,LogoutView,MeView,UserListCreateView,UserDetailView
urlpatterns=[
 path('visits/load/',RecordLoad.as_view()),
 path('visits/statistics/',VisitStatistics.as_view()),
 path('auth/online/',OnlineUsers.as_view()),
 path("ai/live/", AILiveView.as_view()),
 path('auth/login/',LoginView.as_view()),
 path('auth/google/',GoogleLoginView.as_view()),
 path('auth/logout/',LogoutView.as_view()),
 path('auth/me/',MeView.as_view()),
 path('users/',UserListCreateView.as_view()),
 path('users/<int:pk>/',UserDetailView.as_view()),
]

from .asyv_learning_api import LearningReviewView
urlpatterns += [path("ai/learning/", LearningReviewView.as_view())]
