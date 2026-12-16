from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import (
    GespeicherterFilter,
    Person,
    Standort,
    Tag,
    TagGruppe,
    Unternehmen,
    Verteiler,
    WZKlasse,
    Zuordnung,
)


class TagInline(admin.TabularInline):
    model = Tag
    extra = 1


@admin.register(TagGruppe)
class TagGruppeAdmin(admin.ModelAdmin):
    list_display = ["name", "reihenfolge"]
    list_editable = ["reihenfolge"]
    inlines = [TagInline]


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ["name", "gruppe", "farbe"]
    list_filter = ["gruppe"]
    search_fields = ["name"]


@admin.register(WZKlasse)
class WZKlasseAdmin(admin.ModelAdmin):
    list_display = ["code", "bezeichnung", "ebene", "version"]
    list_filter = ["ebene", "version"]
    search_fields = ["code", "bezeichnung"]


class StandortInline(admin.StackedInline):
    model = Standort
    extra = 0


class ZuordnungInline(admin.TabularInline):
    model = Zuordnung
    extra = 0
    autocomplete_fields = ["person"]


@admin.register(Unternehmen)
class UnternehmenAdmin(SimpleHistoryAdmin):
    list_display = ["name", "status", "beschaeftigte", "wz_haupt"]
    list_filter = ["status", "groessenklasse"]
    search_fields = ["name"]
    autocomplete_fields = ["wz_haupt"]
    filter_horizontal = ["tags", "wz_neben"]
    inlines = [StandortInline, ZuordnungInline]


@admin.register(Person)
class PersonAdmin(SimpleHistoryAdmin):
    list_display = ["nachname", "vorname", "email", "serienmail_abgemeldet"]
    search_fields = ["nachname", "vorname", "email"]
    filter_horizontal = ["tags"]


@admin.register(Verteiler)
class VerteilerAdmin(admin.ModelAdmin):
    list_display = ["name", "art", "verantwortlich"]
    filter_horizontal = ["personen"]


@admin.register(GespeicherterFilter)
class GespeicherterFilterAdmin(admin.ModelAdmin):
    list_display = ["name", "besitzer", "fuer_alle"]
