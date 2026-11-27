from django.urls import path
from .account_security import AccountList, SetActive, BulkActivate, ResetPassword, ChangeMyPassword, StudentChoices, ClassRoster
urlpatterns = [
    path('students/choices/', StudentChoices.as_view()),
    path('class-roster/', ClassRoster.as_view()),
    path('accounts/', AccountList.as_view()),
    path('accounts/set-active/', SetActive.as_view()),
    path('accounts/bulk-activate/', BulkActivate.as_view()),
    path('accounts/reset-password/', ResetPassword.as_view()),
    path('accounts/change-my-password/', ChangeMyPassword.as_view()),
]
