from django.urls import path

from . import views

app_name = "kontakte"

urlpatterns = [
    path("", views.liste, name="liste"),
    path("neu/", views.neu, name="neu"),
    path("personen-auswahl/", views.personen_auswahl, name="personen_auswahl"),
    path("aufgaben/", views.aufgaben, name="aufgaben"),
    path("aufgaben/neu/", views.aufgabe_neu, name="aufgabe_neu"),
    path("aufgaben/<int:pk>/erledigt/", views.aufgabe_erledigt, name="aufgabe_erledigt"),
    path("mail-import/", views.mail_import, name="mail_import"),
    path("zeitstrahl/", views.zeitstrahl, name="zeitstrahl"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/bearbeiten/", views.bearbeiten, name="bearbeiten"),
    path("<int:pk>/erledigt/", views.wiedervorlage_erledigt, name="wiedervorlage_erledigt"),
]
