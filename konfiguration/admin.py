from django.contrib import admin

from .models import FeldDefinition, FeldRecht, Reiter, Rolle
from .rechte import ist_admin

admin.site.has_permission = lambda request: request.user.is_active and ist_admin(request.user)


@admin.register(Rolle)
class RolleAdmin(admin.ModelAdmin):
    list_display = ["name", "ist_admin", "anzahl_benutzer"]
    filter_horizontal = ["benutzer"]

    @admin.display(description="Benutzer")
    def anzahl_benutzer(self, obj):
        return obj.benutzer.count()


@admin.register(Reiter)
class ReiterAdmin(admin.ModelAdmin):
    list_display = ["name", "objekt", "typ", "reihenfolge", "sichtbar"]
    list_filter = ["objekt", "typ"]
    list_editable = ["reihenfolge"]
    filter_horizontal = ["sichtbar_fuer"]
    prepopulated_fields = {"schluessel": ["name"]}

    @admin.display(description="Sichtbar für")
    def sichtbar(self, obj):
        rollen = ", ".join(r.name for r in obj.sichtbar_fuer.all())
        return rollen or "alle"


class FeldRechtInline(admin.TabularInline):
    model = FeldRecht
    extra = 0


@admin.register(FeldDefinition)
class FeldDefinitionAdmin(admin.ModelAdmin):
    list_display = ["bezeichnung", "objekt", "reiter", "feldtyp", "art", "reihenfolge", "aktiv"]
    list_filter = ["objekt", "art", "reiter", "feldtyp"]
    list_editable = ["reihenfolge", "aktiv"]
    search_fields = ["bezeichnung", "schluessel"]
    inlines = [FeldRechtInline]
    fieldsets = [
        (None, {"fields": ["objekt", "bezeichnung", "schluessel", "reiter", "reihenfolge"]}),
        ("Feldtyp", {"fields": ["feldtyp", "auswahlwerte", "pflicht", "filterbar", "hilfetext", "aktiv"]}),
    ]

    def get_readonly_fields(self, request, obj=None):
        # Systemfelder: Typ und Schlüssel sind durch das Programm festgelegt.
        if obj and obj.art == FeldDefinition.ART_SYSTEM:
            return ["objekt", "schluessel", "feldtyp", "auswahlwerte"]
        return []

    def has_delete_permission(self, request, obj=None):
        if obj and obj.art == FeldDefinition.ART_SYSTEM:
            return False
        return super().has_delete_permission(request, obj)

    def save_model(self, request, obj, form, change):
        if not change:
            obj.art = FeldDefinition.ART_ZUSATZ
        super().save_model(request, obj, form, change)
