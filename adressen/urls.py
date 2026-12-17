from django.urls import path

from . import views

app_name = "adressen"

urlpatterns = [
    path("", views.unternehmen_liste, name="unternehmen_liste"),
    path("vorschlaege/", views.vorschlaege, name="vorschlaege"),
    path("export/", views.unternehmen_export, name="unternehmen_export"),
    path("neu/", views.unternehmen_neu, name="unternehmen_neu"),
    path("<int:pk>/", views.unternehmen_detail, name="unternehmen_detail"),
    path("<int:pk>/loeschen/", views.unternehmen_loeschen, name="unternehmen_loeschen"),
    path(
        "<int:pk>/reiter/<slug:schluessel>/",
        views.unternehmen_reiter_bearbeiten,
        name="unternehmen_reiter_bearbeiten",
    ),
    path("<int:pk>/standort/neu/", views.standort_bearbeiten, name="standort_neu"),
    path("<int:pk>/standort/<int:standort_pk>/", views.standort_bearbeiten, name="standort_bearbeiten"),
    path(
        "<int:pk>/standort/<int:standort_pk>/loeschen/",
        views.standort_loeschen,
        name="standort_loeschen",
    ),
    path("<int:pk>/ansprechpartner/neu/", views.ansprechpartner_neu, name="ansprechpartner_neu"),
    path(
        "<int:pk>/ansprechpartner/verknuepfen/",
        views.ansprechpartner_verknuepfen,
        name="ansprechpartner_verknuepfen",
    ),
    path("zuordnung/<int:zuordnung_pk>/", views.zuordnung_bearbeiten, name="zuordnung_bearbeiten"),
    path("personen/", views.person_liste, name="person_liste"),
    path("personen/neu/", views.person_neu, name="person_neu"),
    path("personen/<int:pk>/", views.person_detail, name="person_detail"),
    path(
        "personen/<int:pk>/reiter/<slug:schluessel>/",
        views.person_reiter_bearbeiten,
        name="person_reiter_bearbeiten",
    ),
    path("personen/<int:pk>/verteiler/", views.person_zu_verteiler, name="person_zu_verteiler"),
    path("filter/speichern/", views.filter_speichern, name="filter_speichern"),
    path("filter/<int:pk>/loeschen/", views.filter_loeschen, name="filter_loeschen"),
    path("spalten/", views.spalten_speichern, name="spalten_speichern"),
    path("serienmail/", views.serienmail_aus_auswahl, name="serienmail_aus_auswahl"),
    path("filter/in-verteiler/", views.ergebnis_in_verteiler, name="ergebnis_in_verteiler"),
    path("verteiler/", views.verteiler_liste, name="verteiler_liste"),
    path("verteiler/neu/", views.verteiler_bearbeiten, name="verteiler_neu"),
    path("verteiler/<int:pk>/", views.verteiler_detail, name="verteiler_detail"),
    path("verteiler/<int:pk>/bearbeiten/", views.verteiler_bearbeiten, name="verteiler_bearbeiten"),
    path(
        "verteiler/<int:pk>/entfernen/<int:person_pk>/",
        views.verteiler_person_entfernen,
        name="verteiler_person_entfernen",
    ),
    path("import/", views.excel_import, name="excel_import"),
]
