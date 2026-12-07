"""
URL configuration for smart_dzimbabwe project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
import os

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.db import connection
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.urls import include, path, re_path
from django.views.static import serve as serve_file


def healthz(request):
    """For the host's health check: the app is up and can reach its database."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return JsonResponse({"status": "error", "database": False}, status=503)
    return JsonResponse({"status": "ok"})


def service_worker_view(request):
    sw_path = os.path.join(settings.BASE_DIR, 'core', 'static', 'core', 'sw.js')
    if os.path.exists(sw_path):
        with open(sw_path, 'r', encoding='utf-8') as f:
            content = f.read()
        response = HttpResponse(content, content_type='application/javascript')
        response['Service-Worker-Allowed'] = '/'
        return response
    return HttpResponse('// sw not found', content_type='application/javascript')

def get_apps(request):
    """/apps/: the latest traveler and partner APKs."""
    return HttpResponseRedirect(settings.APPS_DOWNLOAD_URL)


urlpatterns = [
    path('healthz/', healthz, name='healthz'),
    path('apps/', get_apps, name='get_apps'),
    path('admin/', admin.site.urls),
    path('sw.js', service_worker_view, name='service-worker'),
    path('i18n/', include('django.conf.urls.i18n')),
    path('api/', include('core.urls')),
    path('', include('core.frontend_urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif settings.SERVE_MEDIA:
    urlpatterns.insert(0, re_path(r'^media/(?P<path>.*)$', serve_file, {'document_root': settings.MEDIA_ROOT}))

handler404 = 'core.frontend_views.custom_404'
