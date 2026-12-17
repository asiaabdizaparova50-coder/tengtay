"""Корневые маршруты проекта."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    path("manifest.webmanifest", TemplateView.as_view(template_name="pwa/manifest.webmanifest", content_type="application/manifest+json"), name="pwa_manifest"),
    path("sw.js", TemplateView.as_view(template_name="pwa/sw.js", content_type="application/javascript"), name="pwa_sw"),
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("", include("apps.expenses.urls")),
    path("games/", include("apps.games.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler403 = "apps.expenses.views.error_403"
handler404 = "apps.expenses.views.error_404"
handler500 = "apps.expenses.views.error_500"
