from pathlib import Path

from django.conf import settings

from .rechte import ist_admin

_VERSION_DATEI = Path(settings.BASE_DIR) / "VERSION"
VERSION = _VERSION_DATEI.read_text(encoding="utf-8").strip() if _VERSION_DATEI.exists() else "Entwicklungsstand"


def _bereich(request):
    match = getattr(request, "resolver_match", None)
    if not match:
        return ""
    name = match.url_name or ""
    if match.namespace == "konfiguration" or name == "excel_import" or request.path.startswith("/einstellungen/"):
        return "einstellungen"
    if match.namespace in ("kontakte", "serienmails"):
        return match.namespace
    if name.startswith("person") or name == "zuordnung_bearbeiten":
        return "personen"
    if name.startswith("verteiler"):
        return "verteiler"
    return "unternehmen"


def benutzerrechte(request):
    return {
        "ist_admin": ist_admin(request.user) if hasattr(request, "user") else False,
        "bereich": _bereich(request),
        "crm_version": VERSION,
    }
