"""Legt Rollen, Reiter und die Systemfelder an. Kann gefahrlos mehrfach laufen:
Vorhandenes wird nicht überschrieben, nur Fehlendes ergänzt."""

from django.core.management.base import BaseCommand
from django.db import transaction

from konfiguration.models import FeldDefinition, Reiter, Rolle

REITER = {
    "unternehmen": [
        ("stammdaten", "Stammdaten", Reiter.TYP_FELDER, 10),
        ("kennzahlen", "Branche & Kennzahlen", Reiter.TYP_FELDER, 20),
        ("standorte", "Standorte", Reiter.TYP_STANDORTE, 30),
        ("kontakte", "Aktivitäten", Reiter.TYP_KONTAKTE, 15),
        ("ansprechpartner", "Ansprechpartner", Reiter.TYP_ANSPRECHPARTNER, 40),
        ("netzwerke", "Tags & Netzwerke", Reiter.TYP_FELDER, 50),
        ("weitere", "Weitere Angaben", Reiter.TYP_FELDER, 60),
        ("verlauf", "Änderungsverlauf", Reiter.TYP_VERLAUF, 90),
    ],
    "person": [
        ("kontakt", "Kontaktdaten", Reiter.TYP_FELDER, 10),
        ("unternehmen", "Unternehmen & Verteiler", Reiter.TYP_UNTERNEHMEN, 20),
        ("kontakte", "Aktivitäten", Reiter.TYP_KONTAKTE, 25),
        ("notizen", "Tags & Notizen", Reiter.TYP_FELDER, 30),
        ("verlauf", "Änderungsverlauf", Reiter.TYP_VERLAUF, 90),
    ],
}

# objekt, schluessel, bezeichnung, feldtyp, reiter, pflicht
SYSTEMFELDER = [
    ("unternehmen", "name", "Name", "text", "stammdaten", True),
    ("unternehmen", "rechtsform", "Rechtsform", "auswahl", "stammdaten", False),
    ("unternehmen", "handelsregister_nr", "Handelsregister-Nr.", "text", "stammdaten", False),
    ("unternehmen", "status", "Status", "auswahl", "stammdaten", False),
    ("unternehmen", "betreuer", "Betreuer/in", "auswahl", "stammdaten", False),
    ("unternehmen", "website", "Website", "text", "stammdaten", False),
    ("unternehmen", "email", "Allgemeine E-Mail", "text", "stammdaten", False),
    ("unternehmen", "telefon", "Telefon (Zentrale)", "text", "stammdaten", False),
    ("unternehmen", "gruendungsjahr", "Gründungsjahr", "zahl", "stammdaten", False),
    ("unternehmen", "beschreibung", "Beschreibung", "langtext", "stammdaten", False),
    ("unternehmen", "datenquelle", "Datenquelle", "text", "stammdaten", False),
    ("unternehmen", "serienmail_abgemeldet", "Allgemeine E-Mail von Serienmails abgemeldet", "janein", "stammdaten", False),
    ("unternehmen", "oeffentlich_sichtbar", "Auf öffentlicher Karte zeigen", "janein", "stammdaten", False),
    ("unternehmen", "wz_haupt", "Branche (WZ, Hauptcode)", "auswahl", "kennzahlen", False),
    ("unternehmen", "wz_neben", "Weitere Branchen (WZ)", "mehrfachauswahl", "kennzahlen", False),
    ("unternehmen", "beschaeftigte", "Beschäftigte", "zahl", "kennzahlen", False),
    ("unternehmen", "beschaeftigte_stand", "Beschäftigte, Stand", "datum", "kennzahlen", False),
    ("unternehmen", "groessenklasse", "Größenklasse", "auswahl", "kennzahlen", False),
    ("unternehmen", "tags", "Tags", "mehrfachauswahl", "netzwerke", False),
    ("person", "anrede", "Anrede", "auswahl", "kontakt", False),
    ("person", "titel", "Titel", "text", "kontakt", False),
    ("person", "vorname", "Vorname", "text", "kontakt", False),
    ("person", "nachname", "Nachname", "text", "kontakt", True),
    ("person", "email", "E-Mail", "text", "kontakt", False),
    ("person", "telefon", "Telefon", "text", "kontakt", False),
    ("person", "mobil", "Mobil", "text", "kontakt", False),
    ("person", "serienmail_abgemeldet", "Von Serienmails abgemeldet", "janein", "kontakt", False),
    ("person", "tags", "Tags", "mehrfachauswahl", "notizen", False),
    ("person", "bemerkung", "Bemerkung", "langtext", "notizen", False),
]

ROLLEN = [
    ("Administration", "Sieht alles und pflegt die Einstellungen.", True),
    ("Bestandspflege", "Betreut Unternehmen, pflegt Stammdaten und Kontakte.", False),
    ("Assistenz", "Pflegt Adressen und Verteiler, sieht keine internen Einschätzungen.", False),
]


class Command(BaseCommand):
    help = "Legt Rollen, Reiter und Systemfelder an (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        for name, beschreibung, admin in ROLLEN:
            Rolle.objects.get_or_create(name=name, defaults={"beschreibung": beschreibung, "ist_admin": admin})

        reiter = {}
        for objekt, liste in REITER.items():
            for schluessel, name, typ, reihenfolge in liste:
                r, _ = Reiter.objects.get_or_create(
                    objekt=objekt,
                    schluessel=schluessel,
                    defaults={"name": name, "typ": typ, "reihenfolge": reihenfolge},
                )
                reiter[(objekt, schluessel)] = r

        neu = 0
        for i, (objekt, schluessel, bezeichnung, feldtyp, reiter_key, pflicht) in enumerate(SYSTEMFELDER):
            _, angelegt = FeldDefinition.objects.get_or_create(
                objekt=objekt,
                schluessel=schluessel,
                defaults={
                    "bezeichnung": bezeichnung,
                    "art": FeldDefinition.ART_SYSTEM,
                    "feldtyp": feldtyp,
                    "reiter": reiter[(objekt, reiter_key)],
                    "reihenfolge": (i + 1) * 10,
                    "pflicht": pflicht,
                    "filterbar": False,
                },
            )
            neu += angelegt
        self.stdout.write(self.style.SUCCESS(f"Konfiguration bereit ({neu} Systemfelder neu angelegt)."))
