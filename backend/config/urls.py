from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse
urlpatterns=[
 path('admin/',admin.site.urls),
 path('api/health/',lambda request:JsonResponse({'status':'ok','application':'ASYV MIS Phase 1'})),
 path('api/',include('users.urls')),
 path("api/registry/", include("registry.urls")),
 path("api/alumni-catalog/", include("alumni_catalog.urls")),
 path("api/academics/", include("academics.urls")),
 path("api/lfhs-reports/", include("lfhs_reports.urls")),
]

from django.conf import settings
from django.conf.urls.static import static
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL,document_root=settings.MEDIA_ROOT)

# ASYV Programs Performance & Impact (weekly reports grouped in academic terms)
urlpatterns += [path('api/program-performance/', include('program_performance.urls'))]

urlpatterns += [path('api/residential-care/', include('residential_care.urls'))]

urlpatterns += [path('api/hr/', include('human_resources.urls'))]
