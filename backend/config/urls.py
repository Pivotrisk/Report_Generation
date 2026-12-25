"""
URL configuration for config project.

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
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

#for importing frontend_home view
from django.views.static import serve
from .views import frontend_home

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('reports.urls')),  # Include the reports app URLs
    
    path("", frontend_home, name="frontend_home"),
    path(
        "style/<path:path>",
        serve,
        {"document_root": str(settings.BASE_DIR.parent / "style")},
    ),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
