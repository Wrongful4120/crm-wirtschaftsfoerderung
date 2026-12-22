"""Kennzahlen zur Kontakthistorie für die Übersicht oben auf Unternehmens- und Personenseiten."""

from django.utils import timezone

from .models import Kontakt


def uebersicht(kontakte):
    """kontakte: QuerySet aller Kontakte eines Unternehmens oder einer Person."""
    persoenlich = kontakte.exclude(art__in=Kontakt.BREITENAKTIONEN).select_related("erfasst_von").order_by("-zeitpunkt")
    masse = kontakte.filter(art__in=Kontakt.BREITENAKTIONEN).select_related("serienmail").order_by("-zeitpunkt")
    letzter = persoenlich.first()
    return {
        "letzter_persoenlich": letzter,
        "tage_seit_persoenlich": (timezone.now() - letzter.zeitpunkt).days if letzter else None,
        "letzte_serienmail": masse.first(),
        "anzahl_persoenlich": persoenlich.count(),
        "anzahl_masse": masse.count(),
        "offene_wiedervorlagen": persoenlich.filter(
            wiedervorlage__isnull=False, wiedervorlage_erledigt=False
        ).order_by("wiedervorlage")[:3],
    }
