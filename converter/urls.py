"""URL routes for the converter app."""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("api/convert/", views.convert_api, name="convert_api"),
    path("history/", views.history, name="history"),
    path("favorites/", views.favorites, name="favorites"),
    path("favorite/<int:pk>/toggle/", views.toggle_favorite, name="toggle_favorite"),
]
