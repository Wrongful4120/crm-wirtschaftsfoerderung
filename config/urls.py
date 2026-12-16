from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from django.views.generic import RedirectView

admin.site.site_header = "CRM Wirtschaftsförderung: Einstellungen"
admin.site.site_title = "Einstellungen"
admin.site.index_title = "Einstellungen"

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="adressen:unternehmen_liste"), name="start"),
    path("anmelden/", auth_views.LoginView.as_view(), name="login"),
    path("abmelden/", auth_views.LogoutView.as_view(), name="logout"),
    path("unternehmen/", include("adressen.urls")),
    path("einstellungen/", include("konfiguration.urls")),
    path("einstellungen/verwaltung/", admin.site.urls),
]
