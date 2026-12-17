from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Aktivitaetsart, Kontakt, Thema


@admin.register(Thema)
class ThemaAdmin(admin.ModelAdmin):
    list_display = ["name", "reihenfolge", "aktiv"]
    list_editable = ["reihenfolge", "aktiv"]


@admin.register(Aktivitaetsart)
class AktivitaetsartAdmin(admin.ModelAdmin):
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
