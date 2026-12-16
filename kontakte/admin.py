from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Kontakt, Thema


@admin.register(Thema)
class ThemaAdmin(admin.ModelAdmin):
    list_display = ["name", "reihenfolge", "aktiv"]
    list_editable = ["reihenfolge", "aktiv"]


@admin.register(Kontakt)
class KontaktAdmin(SimpleHistoryAdmin):
    list_display = ["zeitpunkt", "art", "betreff", "unternehmen", "erfasst_von"]
    list_filter = ["art", "themen"]
    search_fields = ["betreff", "unternehmen__name"]
    raw_id_fields = ["unternehmen", "personen", "serienmail"]
