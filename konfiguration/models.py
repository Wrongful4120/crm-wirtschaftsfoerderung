"""Konfiguration: Rollen, Reiter, Felder und Feldrechte.

Grundidee: Jedes Feld, das auf einer Detailseite erscheint, hat eine FeldDefinition,
egal ob es fest im System steckt (z. B. "Name") oder von der Administration als
Zusatzfeld angelegt wurde. Jedes Feld liegt auf einem Reiter. Pro Rolle lässt sich
einstellen, welche Reiter sichtbar sind und ob ein Feld ausgeblendet, nur lesbar
oder bearbeitbar ist.
"""

from django.conf import settings
from django.db import models

OBJEKTE = [
    ("unternehmen", "Unternehmen"),
    ("person", "Person"),
]


class Rolle(models.Model):
    name = models.CharField(max_length=100, unique=True)
    beschreibung = models.TextField(blank=True)
    ist_admin = models.BooleanField(
        "Administration",
        default=False,
        help_text="Admins sehen alles und haben Zugriff auf die Einstellungen.",
    )
    darf_serienmails_versenden = models.BooleanField(
        "Darf Serienmails versenden",
        default=True,
        help_text="Entwürfe dürfen alle anlegen; versenden nur Rollen mit diesem Haken.",
    )
    benutzer = models.ManyToManyField(
        settings.AUTH_USER_MODEL, related_name="rollen", blank=True
    )

    class Meta:
        verbose_name = "Rolle"
        verbose_name_plural = "Rollen"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Reiter(models.Model):
    TYP_FELDER = "felder"
    TYP_STANDORTE = "standorte"
    TYP_ANSPRECHPARTNER = "ansprechpartner"
    TYP_UNTERNEHMEN = "unternehmen"
    TYP_VERLAUF = "verlauf"
    TYP_KONTAKTE = "kontakte"
    TYPEN = [
        (TYP_FELDER, "Felder"),
        (TYP_STANDORTE, "Liste: Standorte"),
        (TYP_ANSPRECHPARTNER, "Liste: Ansprechpartner"),
        (TYP_UNTERNEHMEN, "Liste: Unternehmen einer Person"),
        (TYP_KONTAKTE, "Kontakthistorie"),
        (TYP_VERLAUF, "Änderungsverlauf"),
    ]

    objekt = models.CharField(max_length=20, choices=OBJEKTE)
    schluessel = models.SlugField(max_length=50)
    name = models.CharField(max_length=100)
    typ = models.CharField(max_length=20, choices=TYPEN, default=TYP_FELDER)
    reihenfolge = models.PositiveIntegerField(default=100)
    sichtbar_fuer = models.ManyToManyField(
        Rolle,
        blank=True,
        related_name="reiter",
        verbose_name="Sichtbar für Rollen",
        help_text="Leer lassen = für alle Rollen sichtbar.",
    )

    class Meta:
        verbose_name = "Reiter"
        verbose_name_plural = "Reiter"
        ordering = ["objekt", "reihenfolge", "name"]
        constraints = [
            models.UniqueConstraint(fields=["objekt", "schluessel"], name="reiter_eindeutig")
        ]

    def __str__(self):
        return f"{self.get_objekt_display()}: {self.name}"


class FeldDefinition(models.Model):
    ART_SYSTEM = "system"
    ART_ZUSATZ = "zusatz"
    ARTEN = [(ART_SYSTEM, "Systemfeld"), (ART_ZUSATZ, "Zusatzfeld")]

    TEXT = "text"
    LANGTEXT = "langtext"
    ZAHL = "zahl"
    DATUM = "datum"
    JANEIN = "janein"
    AUSWAHL = "auswahl"
    MEHRFACH = "mehrfachauswahl"
    FELDTYPEN = [
        (TEXT, "Text"),
        (LANGTEXT, "Langer Text"),
        (ZAHL, "Zahl"),
        (DATUM, "Datum"),
        (JANEIN, "Ja/Nein"),
        (AUSWAHL, "Auswahl"),
        (MEHRFACH, "Mehrfachauswahl"),
    ]

    objekt = models.CharField(max_length=20, choices=OBJEKTE)
    schluessel = models.SlugField(
        max_length=60,
        help_text="Technischer Name, nur Kleinbuchstaben, Zahlen und Unterstriche.",
    )
    bezeichnung = models.CharField(max_length=120)
    art = models.CharField(max_length=10, choices=ARTEN, default=ART_ZUSATZ)
    feldtyp = models.CharField(max_length=20, choices=FELDTYPEN, default=TEXT)
    auswahlwerte = models.TextField(
        blank=True, help_text="Nur bei Auswahlfeldern: ein Wert pro Zeile."
    )
    reiter = models.ForeignKey(
        Reiter, on_delete=models.PROTECT, related_name="felder", limit_choices_to={"typ": "felder"}
    )
    reihenfolge = models.PositiveIntegerField(default=100)
    pflicht = models.BooleanField(default=False)
    filterbar = models.BooleanField(
        default=True, help_text="Erscheint als Filter in der Unternehmensliste."
    )
    hilfetext = models.CharField(max_length=255, blank=True)
    aktiv = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Feld"
        verbose_name_plural = "Felder"
        ordering = ["objekt", "reiter__reihenfolge", "reihenfolge", "bezeichnung"]
        constraints = [
            models.UniqueConstraint(fields=["objekt", "schluessel"], name="feld_eindeutig")
        ]

    def __str__(self):
        return f"{self.bezeichnung} ({self.get_objekt_display()})"

    @property
    def ist_zusatz(self):
        return self.art == self.ART_ZUSATZ

    def auswahl_liste(self):
        return [w.strip() for w in self.auswahlwerte.splitlines() if w.strip()]


class FeldRecht(models.Model):
    AUS = "aus"
    LESEN = "lesen"
    BEARBEITEN = "bearbeiten"
    STUFEN = [(AUS, "Ausgeblendet"), (LESEN, "Nur lesen"), (BEARBEITEN, "Bearbeiten")]
    RANG = {AUS: 0, LESEN: 1, BEARBEITEN: 2}

    feld = models.ForeignKey(FeldDefinition, on_delete=models.CASCADE, related_name="rechte")
    rolle = models.ForeignKey(Rolle, on_delete=models.CASCADE, related_name="feldrechte")
    zugriff = models.CharField(max_length=12, choices=STUFEN, default=BEARBEITEN)

    class Meta:
        verbose_name = "Feldrecht"
        verbose_name_plural = "Feldrechte"
        constraints = [
            models.UniqueConstraint(fields=["feld", "rolle"], name="feldrecht_eindeutig")
        ]

    def __str__(self):
        return f"{self.rolle}: {self.feld.bezeichnung} = {self.get_zugriff_display()}"
