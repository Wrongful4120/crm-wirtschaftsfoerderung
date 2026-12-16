from django.urls import path

from . import views

app_name = "konfiguration"

urlpatterns = [
    path("", views.uebersicht, name="uebersicht"),
    path("sichtbarkeit/<str:objekt>/", views.sichtbarkeit, name="sichtbarkeit"),
]
