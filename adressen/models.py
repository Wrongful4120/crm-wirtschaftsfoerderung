"""Adressverwaltung: Unternehmen, Standorte, Personen, Branchen, Tags, Verteiler."""

from django.conf import settings
from django.db import models
from django.urls import reverse
from simple_history.models import HistoricalRecords


class WZKlasse(models.Model):
    """Ein Eintrag der Klassifikation der Wirtschaftszweige (WZ 2025, Basis NACE Rev. 2.1).

    Die Hierarchie ist Abschnitt > Abteilung > Gruppe > Klasse > Unterklasse.
    `pfad` enthält alle übergeordneten Codes, z. B. "C/10/10.1/10.11", damit
    sich auf jeder Ebene mit einem einfachen "beginnt mit" filtern lässt.
    """

    EBENEN = [
        ("abschnitt", "Abschnitt"),
        ("abteilung", "Abteilung"),
        ("gruppe", "Gruppe"),
        ("klasse", "Klasse"),
        ("unterklasse", "Unterklasse"),
    ]

    code = models.CharField(max_length=12)
    bezeichnung = models.CharField(max_length=400)
    ebene = models.CharField(max_length=12, choices=EBENEN)
    uebergeordnet = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.CASCADE, related_name="untergeordnet"
    )
    pfad = models.CharField(max_length=80, db_index=True)
    version = models.CharField(max_length=20, default="WZ 2025")

    class Meta:
        verbose_name = "Wirtschaftszweig (WZ)"
        verbose_name_plural = "Wirtschaftszweige (WZ)"
        ordering = ["pfad"]
        constraints = [
            models.UniqueConstraint(fields=["version", "code"], name="wz_code_eindeutig")
        ]

    def __str__(self):
        return f"{self.code} {self.bezeichnung}"

    def abschnitt(self):
        return self.pfad.split("/")[0]


class TagGruppe(models.Model):
    name = models.CharField(max_length=100, unique=True)
    reihenfolge = models.PositiveIntegerField(default=100)

    class Meta:
        verbose_name = "Tag-Gruppe"
        verbose_name_plural = "Tag-Gruppen"
        ordering = ["reihenfolge", "name"]

    def __str__(self):
        return self.name


class Tag(models.Model):
    FARBEN = [
        ("primary", "Blau"),
        ("success", "Grün"),
        ("warning", "Gelb"),
        ("danger", "Rot"),
        ("info", "Türkis"),
        ("secondary", "Grau"),
        ("dark", "Schwarz"),
    ]
    name = models.CharField(max_length=100)
    gruppe = models.ForeignKey(
        TagGruppe, null=True, blank=True, on_delete=models.SET_NULL, related_name="tags"
    )
    farbe = models.CharField(max_length=12, choices=FARBEN, default="primary")

    class Meta:
        verbose_name = "Tag"
        verbose_name_plural = "Tags"
        ordering = ["gruppe__reihenfolge", "gruppe__name", "name"]
        constraints = [models.UniqueConstraint(fields=["gruppe", "name"], name="tag_eindeutig")]

    def __str__(self):
        return f"{self.gruppe}: {self.name}" if self.gruppe else self.name


class Unternehmen(models.Model):
    RECHTSFORMEN = [
        ("", "–"),
        ("einzelunternehmen", "Einzelunternehmen"),
        ("gbr", "GbR"),
        ("ohg", "OHG"),
        ("kg", "KG"),
        ("gmbh", "GmbH"),
        ("ug", "UG (haftungsbeschränkt)"),
        ("gmbh_co_kg", "GmbH & Co. KG"),
        ("ag", "AG"),
        ("eg", "eG"),
        ("ev", "e. V."),
        ("sonstige", "Sonstige"),
    ]
    STATUS = [
        ("aktiv", "Aktiv"),
        ("inaktiv", "Inaktiv"),
        ("aufgeloest", "Aufgelöst"),
    ]
    GROESSENKLASSEN = [
        ("kleinst", "Kleinstunternehmen (bis 9)"),
        ("klein", "Kleines Unternehmen (10–49)"),
        ("mittel", "Mittleres Unternehmen (50–249)"),
        ("gross", "Großunternehmen (ab 250)"),
    ]

    name = models.CharField("Name", max_length=255, db_index=True)
    rechtsform = models.CharField(max_length=20, choices=RECHTSFORMEN, blank=True)
    handelsregister_nr = models.CharField("Handelsregister-Nr.", max_length=50, blank=True)
    website = models.URLField(blank=True)
    email = models.EmailField("Allgemeine E-Mail", blank=True)
    telefon = models.CharField("Telefon (Zentrale)", max_length=50, blank=True)
    gruendungsjahr = models.PositiveIntegerField("Gründungsjahr", null=True, blank=True)
    beschaeftigte = models.PositiveIntegerField("Beschäftigte", null=True, blank=True)
    beschaeftigte_stand = models.DateField("Beschäftigte, Stand", null=True, blank=True)
    groessenklasse = models.CharField(
        "Größenklasse", max_length=10, choices=GROESSENKLASSEN, blank=True, editable=False
    )
    status = models.CharField(max_length=12, choices=STATUS, default="aktiv")
    betreuer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="Betreuer/in",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="betreute_unternehmen",
    )
    beschreibung = models.TextField(blank=True)
    datenquelle = models.CharField(max_length=120, blank=True)
    wz_haupt = models.ForeignKey(
        WZKlasse,
        verbose_name="Branche (WZ, Hauptcode)",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="unternehmen_haupt",
    )
    wz_neben = models.ManyToManyField(
        WZKlasse, verbose_name="Weitere Branchen (WZ)", blank=True, related_name="unternehmen_neben"
    )
    tags = models.ManyToManyField(Tag, blank=True, related_name="unternehmen")
    serienmail_abgemeldet = models.BooleanField(
        "Allgemeine E-Mail von Serienmails abgemeldet",
        default=False,
        help_text="Dann geht an die allgemeine Adresse des Unternehmens keine Serienmail mehr.",
    )
    oeffentlich_sichtbar = models.BooleanField(
        "Auf öffentlicher Karte zeigen",
        default=False,
        help_text="Nur freigegebene Unternehmen erscheinen später auf öffentlichen Karten.",
    )
    zusatzfelder = models.JSONField(default=dict, blank=True)
    erstellt_am = models.DateTimeField(auto_now_add=True)
    geaendert_am = models.DateTimeField(auto_now=True)

    history = HistoricalRecords(excluded_fields=["geaendert_am"])

    class Meta:
        verbose_name = "Unternehmen"
        verbose_name_plural = "Unternehmen"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("adressen:unternehmen_detail", args=[self.pk])

    @staticmethod
    def berechne_groessenklasse(beschaeftigte):
        """Größenklasse nach EU-Definition, nur nach Beschäftigtenzahl."""
        if beschaeftigte is None:
            return ""
        if beschaeftigte < 10:
            return "kleinst"
        if beschaeftigte < 50:
            return "klein"
        if beschaeftigte < 250:
            return "mittel"
        return "gross"

    def save(self, *args, **kwargs):
        self.groessenklasse = self.berechne_groessenklasse(self.beschaeftigte)
        super().save(*args, **kwargs)

    @property
    def hauptstandort(self):
        standorte = list(self.standorte.all())
        for s in standorte:
            if s.art == "hauptsitz":
                return s
        return standorte[0] if standorte else None


class Standort(models.Model):
    ARTEN = [
        ("hauptsitz", "Hauptsitz"),
        ("niederlassung", "Niederlassung"),
        ("werk", "Werk / Produktion"),
        ("lager", "Lager"),
        ("sonstiges", "Sonstiges"),
    ]
    unternehmen = models.ForeignKey(Unternehmen, on_delete=models.CASCADE, related_name="standorte")
    art = models.CharField(max_length=20, choices=ARTEN, default="hauptsitz")
    bezeichnung = models.CharField(max_length=120, blank=True)
    strasse = models.CharField("Straße", max_length=200, blank=True)
    hausnummer = models.CharField("Hausnr.", max_length=20, blank=True)
    plz = models.CharField("PLZ", max_length=10, blank=True, db_index=True)
    ort = models.CharField(max_length=120, blank=True, db_index=True)
    ortsteil = models.CharField(
        "Ortsteil / Gewerbegebiet", max_length=120, blank=True, db_index=True
    )
    land = models.CharField(max_length=60, default="Deutschland")
    breitengrad = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    laengengrad = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Standort"
        verbose_name_plural = "Standorte"
        ordering = ["unternehmen", "art"]

    def __str__(self):
        return f"{self.strasse} {self.hausnummer}, {self.plz} {self.ort}".strip(", ")

    @property
    def einzeilig(self):
        teile = [f"{self.strasse} {self.hausnummer}".strip(), f"{self.plz} {self.ort}".strip()]
        return ", ".join(t for t in teile if t)


class Person(models.Model):
    ANREDEN = [("", "–"), ("frau", "Frau"), ("herr", "Herr"), ("divers", "Divers / keine")]

    anrede = models.CharField(max_length=10, choices=ANREDEN, blank=True)
    titel = models.CharField(max_length=40, blank=True)
    vorname = models.CharField(max_length=100, blank=True)
    nachname = models.CharField(max_length=100, db_index=True)
    email = models.EmailField("E-Mail", blank=True, db_index=True)
    telefon = models.CharField(max_length=50, blank=True)
    mobil = models.CharField(max_length=50, blank=True)
    bemerkung = models.TextField(blank=True)
    tags = models.ManyToManyField(Tag, blank=True, related_name="personen")
    serienmail_abgemeldet = models.BooleanField(
        "Von Serienmails abgemeldet",
        default=False,
        help_text="Abgemeldete Personen werden bei Serienmails immer ausgeschlossen.",
    )
    zusatzfelder = models.JSONField(default=dict, blank=True)
    unternehmen = models.ManyToManyField(
        Unternehmen, through="Zuordnung", related_name="personen", blank=True
    )
    erstellt_am = models.DateTimeField(auto_now_add=True)
    geaendert_am = models.DateTimeField(auto_now=True)

    history = HistoricalRecords(excluded_fields=["geaendert_am"])

    class Meta:
        verbose_name = "Person"
        verbose_name_plural = "Personen"
        ordering = ["nachname", "vorname"]

    def __str__(self):
        return self.voller_name

    def get_absolute_url(self):
        return reverse("adressen:person_detail", args=[self.pk])

    @property
    def voller_name(self):
        return " ".join(t for t in [self.titel, self.vorname, self.nachname] if t)

    @property
    def briefanrede(self):
        if self.anrede == "frau":
            return f"Sehr geehrte Frau {' '.join(t for t in [self.titel, self.nachname] if t)}"
        if self.anrede == "herr":
            return f"Sehr geehrter Herr {' '.join(t for t in [self.titel, self.nachname] if t)}"
        return f"Guten Tag {self.voller_name}"


class Zuordnung(models.Model):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="zuordnungen")
    unternehmen = models.ForeignKey(
        Unternehmen, on_delete=models.CASCADE, related_name="zuordnungen"
    )
    funktion = models.CharField(max_length=120, blank=True, help_text="z. B. Geschäftsführung")
    abteilung = models.CharField(max_length=120, blank=True)
    hauptkontakt = models.BooleanField(default=False)
    von = models.DateField(null=True, blank=True)
    bis = models.DateField(null=True, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Zuordnung Person–Unternehmen"
        verbose_name_plural = "Zuordnungen Person–Unternehmen"
        ordering = ["-hauptkontakt", "person__nachname"]

    def __str__(self):
        return f"{self.person} – {self.unternehmen} ({self.funktion})"


class GespeicherterFilter(models.Model):
    name = models.CharField(max_length=120)
    besitzer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="filter"
    )
    fuer_alle = models.BooleanField("Für alle sichtbar", default=False)
    parameter = models.TextField(help_text="Filterbedingungen als URL-Parameter")
    erstellt_am = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Gespeicherter Filter"
        verbose_name_plural = "Gespeicherte Filter"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("adressen:unternehmen_liste") + "?" + self.parameter


class Verteiler(models.Model):
    ART_FEST = "fest"
    ART_DYNAMISCH = "dynamisch"
    ARTEN = [
        (ART_FEST, "Fest (handverlesene Personen)"),
        (ART_DYNAMISCH, "Dynamisch (aus gespeichertem Filter)"),
    ]
    EMPFAENGER = [
        ("hauptkontakte", "Nur Hauptkontakte der Unternehmen"),
        ("alle", "Alle Ansprechpartner der Unternehmen"),
    ]

    name = models.CharField(max_length=120, unique=True)
    zweck = models.TextField(blank=True)
    art = models.CharField(max_length=12, choices=ARTEN, default=ART_FEST)
    verantwortlich = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    personen = models.ManyToManyField(Person, blank=True, related_name="verteiler")
    filter = models.ForeignKey(
        GespeicherterFilter,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        help_text="Nur bei dynamischen Verteilern",
    )
    empfaenger = models.CharField(
        "Empfänger bei dynamischen Verteilern",
        max_length=20,
        choices=EMPFAENGER,
        default="hauptkontakte",
    )
    funktion_enthaelt = models.CharField(
        "Nur Funktion enthält",
        max_length=120,
        blank=True,
        help_text="Optional, z. B. 'Geschäftsführung'",
    )

    class Meta:
        verbose_name = "Verteiler"
        verbose_name_plural = "Verteiler"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("adressen:verteiler_detail", args=[self.pk])


class ListenAnsicht(models.Model):
    """Welche Spalten die Unternehmensliste zeigt.

    Ein Eintrag ohne Nutzer ist der Standard für alle (legt die Administration fest);
    Einträge mit Nutzer sind persönliche Einstellungen.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="listen_ansicht"
    )
    spalten = models.JSONField(default=list)

    class Meta:
        verbose_name = "Spaltenauswahl der Unternehmensliste"
        verbose_name_plural = "Spaltenauswahl der Unternehmensliste"

    def __str__(self):
        return f"Spalten für {self.user or 'alle (Standard)'}"
