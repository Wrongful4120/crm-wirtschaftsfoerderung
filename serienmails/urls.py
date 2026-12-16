from django.urls import path

from . import views

app_name = "serienmails"

urlpatterns = [
    path("", views.liste, name="liste"),
    path("neu/", views.bearbeiten, name="neu"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/bearbeiten/", views.bearbeiten, name="bearbeiten"),
    path("<int:pk>/testmail/", views.testmail, name="testmail"),
    path("<int:pk>/versenden/", views.versenden, name="versenden"),
    path("<int:pk>/kopieren/", views.kopieren, name="kopieren"),
    path("<int:pk>/loeschen/", views.loeschen, name="loeschen"),
]
