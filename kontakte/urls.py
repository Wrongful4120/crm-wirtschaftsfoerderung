from django.urls import path

from . import views

app_name = "kontakte"

urlpatterns = [
    path("", views.liste, name="liste"),
    path("neu/", views.neu, name="neu"),
    path("personen-auswahl/", views.personen_auswahl, name="personen_auswahl"),
    path("zeitstrahl/", views.zeitstrahl, name="zeitstrahl"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/bearbeiten/", views.bearbeiten, name="bearbeiten"),
    path("<int:pk>/erledigt/", views.wiedervorlage_erledigt, name="wiedervorlage_erledigt"),
]
