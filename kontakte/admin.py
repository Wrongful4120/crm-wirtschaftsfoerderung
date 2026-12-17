from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import AktivitaetsFeld, Aktivitaetsart, Aufgabe, Kontakt, Thema


@admin.register(Thema)
class ThemaAdmin(admin.ModelAdmin):
    list_display = ["name", "reihenfolge", "aktiv"]
    list_editable = ["reihenfolge", "aktiv"]


class AktivitaetsFeldInline(admin.TabularInline):
    model = AktivitaetsFeld
    extra = 1
    fields = ["bezeichnung", "schluessel", "feldtyp", "auswahl", "pflicht", "reihenfolge"]
    prepopulated_fields = {"schluessel": ["bezeichnung"]}


@admin.register(Aufgabe)
class AufgabeAdmin(SimpleHistoryAdmin):
    list_display = ["titel", "zugewiesen_an", "faellig_am", "erledigt", "unternehmen"]
    list_filter = ["erledigt"]
    raw_id_fields = ["kontakt", "unternehmen"]


@admin.register(Aktivitaetsart)
class AktivitaetsartAdmin(admin.ModelAdmin):
    inlines = [AktivitaetsFeldInline]
    list_display = ["symbol", "name", "reihenfolge", "aktiv", "mit_dauer", "mit_ort", "ist_system"]
    list_display_links = ["name"]
    list_editable = ["reihenfolge", "aktiv", "mit_dauer", "mit_ort"]

    def get_readonly_fields(self, request, obj=None):
        return ["schluessel"] if obj else []

    def has_delete_permission(self, request, obj=None):
        # Löschen nur, wenn die Art nie benutzt wurde; sonst deaktivieren.
        if obj is None:
            return True
        return not obj.ist_system and not Kontakt.objects.filter(art=obj.schluessel).exists()


@admin.register(Kontakt)
class KontaktAdmin(SimpleHistoryAdmin):
    list_display = ["zeitpunkt", "art", "betreff", "unternehmen", "erfasst_von"]
    list_filter = ["art", "themen"]
    search_fields = ["betreff", "unternehmen__name"]
    raw_id_fields = ["unternehmen", "personen", "serienmail"]
