"""Project-level URL configuration.

Everything except the Django admin is delegated to the converter app.
"""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("converter.urls")),
]
admin.site.site_header = "Kana Studio Admin"
admin.site.site_title = "Kana Studio"
admin.site.index_title = "Manage conversions & overrides"