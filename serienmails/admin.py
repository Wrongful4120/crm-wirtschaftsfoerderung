from django.contrib import admin

from .models import Empfang, Serienmail


class EmpfangInline(admin.TabularInline):
    model = Empfang
    extra = 0
    readonly_fields = ["person", "unternehmen", "email", "status", "hinweis", "zeitpunkt", "abgemeldet_am"]
    can_delete = False


@admin.register(Serienmail)
class SerienmailAdmin(admin.ModelAdmin):
    list_display = ["titel", "verteiler", "status", "versendet_am"]
    list_filter = ["status"]
    inlines = [EmpfangInline]
