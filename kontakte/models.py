"""Aktivitäten: Telefonate, Vor-Ort-Besuche, Mails, Notizen und Serienmails.

Intern heißt das Modell weiterhin ``Kontakt``; auf der Oberfläche heißt es „Aktivität“.
"""

from django.conf import settings
from django.core.cache import cache
from django.db import models
from django.urls import reverse
from simple_history.models import HistoricalRecords

from adressen.models import Person, Unternehmen


class Thema(models.Model):
    """Anlass oder Thema eines Kontakts, z. B. Fördermittel oder Flächensuche.
    Die Liste pflegt die Administration."""

    name = models.CharField(max_length=100, unique=True)
    reihenfolge = models.PositiveIntegerField(default=100)
    aktiv = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Thema"
        verbose_name_plural = "Themen"
        ordering = ["reihenfolge", "name"]

    def __str__(self):
        return self.name


class Aktivitaetsart(models.Model):
    """Art einer Aktivität, z. B. Telefonat oder Vor-Ort-Besuch. Pflegt die Administration."""

    schluessel = models.SlugField(
        max_length=20, unique=True, help_text="Technischer Name, nach dem Anlegen nicht mehr ändern"
    )
    name = models.CharField(max_length=60)
    symbol = models.CharField(max_length=4, default="•", help_text="Ein Emoji, z. B. ☎ oder 🏭")
    reihenfolge = models.PositiveIntegerField(default=100)
    aktiv = models.BooleanField(default=True, help_text="Inaktive Arten kann man nicht mehr neu wählen")
    mit_dauer = models.BooleanField("Feld Dauer anzeigen", default=True)
    mit_ort = models.BooleanField("Feld Ort anzeigen", default=False)
    ist_system = models.BooleanField(
        default=False, editable=False, help_text="Wird vom Programm gesetzt (z. B. Serienmail)"
    )

    class Meta:
        verbose_name = "Aktivitätsart"
        verbose_name_plural = "Aktivitätsarten"
        ordering = ["reihenfolge", "name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        cache.delete(CACHE_ARTEN)

    def delete(self, *args, **kwargs):
        super().delete(*args, **kwargs)
        cache.delete(CACHE_ARTEN)


class AktivitaetsFeld(models.Model):
    """Eigenes Eingabefeld, das nur bei einer bestimmten Aktivitätsart erscheint."""

    TEXT, LANGTEXT, ZAHL, DATUM, JANEIN, AUSWAHL = "text", "langtext", "zahl", "datum", "janein", "auswahl"
    TYPEN = [
        (TEXT, "Text (eine Zeile)"),
        (LANGTEXT, "Text (mehrere Zeilen)"),
        (ZAHL, "Zahl"),
        (DATUM, "Datum"),
        (JANEIN, "Ja/Nein"),
        (AUSWAHL, "Auswahl aus Liste"),
    ]

    art = models.ForeignKey(Aktivitaetsart, on_delete=models.CASCADE, related_name="felder")
    bezeichnung = models.CharField(max_length=80)
    schluessel = models.SlugField(max_length=40, help_text="Technischer Name, z. B. teilnehmerzahl")
    feldtyp = models.CharField(max_length=10, choices=TYPEN, default=TEXT)
    auswahl = models.TextField(blank=True, help_text="Nur bei „Auswahl aus Liste“: ein Eintrag pro Zeile")
    pflicht = models.BooleanField(default=False)
    reihenfolge = models.PositiveIntegerField(default=100)

    class Meta:
        verbose_name = "Eigenes Feld"
        verbose_name_plural = "Eigene Felder für diese Art"
        ordering = ["reihenfolge", "bezeichnung"]
        unique_together = [("art", "schluessel")]

    def __str__(self):
        return self.bezeichnung

    @property
    def auswahl_liste(self):
        return [z.strip() for z in self.auswahl.splitlines() if z.strip()]


CACHE_ARTEN = "kontakte:aktivitaetsarten"


def arten_dict():
    """{schluessel: Aktivitaetsart} mit kurzem Zwischenspeicher."""
    arten = cache.get(CACHE_ARTEN)
    if arten is None:
        arten = {a.schluessel: a for a in Aktivitaetsart.objects.all()}
        cache.set(CACHE_ARTEN, arten, 30)
    return arten


class Kontakt(models.Model):
    TELEFONAT = "telefonat"
    BESUCH = "besuch"
    MAIL_AUS = "mail_aus"
    MAIL_EIN = "mail_ein"
    TERMIN = "termin"
    NOTIZ = "notiz"
    SERIENMAIL = "serienmail"
    # Grundausstattung; die gültigen Arten stehen in Aktivitaetsart (konfigurierbar).
    ARTEN = [
        (TELEFONAT, "Telefonat"),
        (BESUCH, "Vor-Ort-Besuch"),
        (TERMIN, "Termin / Gespräch im Haus"),
        (MAIL_AUS, "Mail gesendet"),
        (MAIL_EIN, "Mail erhalten"),
        (NOTIZ, "Notiz"),
        (SERIENMAIL, "Serienmail"),
    ]
    # Aktionen, die gleichzeitig an viele Unternehmen gehen (getrennt von direkten Aktivitäten)
    BREITENAKTIONEN = {SERIENMAIL}
    SYMBOLE = {
        TELEFONAT: "☎",
        BESUCH: "🏭",
        TERMIN: "🤝",
        MAIL_AUS: "✉",
        MAIL_EIN: "📥",
        NOTIZ: "📝",
        SERIENMAIL: "📣",
    }

    art = models.CharField("Art", max_length=20, default=TELEFONAT)
    zeitpunkt = models.DateTimeField("Datum und Uhrzeit")
    dauer_minuten = models.PositiveIntegerField("Dauer (Minuten)", null=True, blank=True)
    unternehmen = models.ForeignKey(
        Unternehmen, null=True, blank=True, on_delete=models.CASCADE, related_name="kontakte"
    )
    firmen = models.ManyToManyField(
        Unternehmen,
        blank=True,
        related_name="aktivitaeten",
        verbose_name="Beteiligte Unternehmen",
        help_text="Alle Unternehmen, bei denen die Aktivität erscheint (das erste steht zusätzlich in „unternehmen“).",
    )
    personen = models.ManyToManyField(
        Person, blank=True, related_name="kontakte", verbose_name="Teilnehmende"
    )
    betreff = models.CharField("Titel", max_length=200)
    notiz = models.TextField("Gesprächsnotiz", blank=True)
    ergebnis = models.TextField("Ergebnis / nächste Schritte", blank=True)
    themen = models.ManyToManyField(Thema, blank=True, related_name="kontakte")
    ort = models.CharField(max_length=200, blank=True, help_text="Bei Besuchen oder Terminen")
    erfasst_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="erfasste_kontakte"
    )
    beteiligte = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="kontakte_beteiligt",
        verbose_name="Beteiligte Kolleginnen und Kollegen",
    )
    wiedervorlage = models.DateField(
        null=True, blank=True, help_text="Erinnerung, wann das Thema wieder aufgegriffen werden soll"
    )
    wiedervorlage_erledigt = models.BooleanField(default=False)
    serienmail = models.ForeignKey(
        "serienmails.Serienmail", null=True, blank=True, on_delete=models.SET_NULL, related_name="kontakte"
    )
    zusatzfelder = models.JSONField(default=dict, blank=True, help_text="Werte der eigenen Felder der Aktivitätsart")
    erstellt_am = models.DateTimeField(auto_now_add=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Aktivität"
        verbose_name_plural = "Aktivitäten"
        ordering = ["-zeitpunkt"]
        indexes = [models.Index(fields=["unternehmen", "-zeitpunkt"])]

    def __str__(self):
        return f"{self.get_art_display()}: {self.betreff}"

    def get_absolute_url(self):
        return reverse("kontakte:detail", args=[self.pk])

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.unternehmen_id:
            self.firmen.add(self.unternehmen_id)

    def get_art_display(self):
        a = arten_dict().get(self.art)
        return a.name if a else dict(self.ARTEN).get(self.art, self.art)

    @property
    def symbol(self):
        a = arten_dict().get(self.art)
        return a.symbol if a else self.SYMBOLE.get(self.art, "•")

    @property
    def ist_zugeordnet(self):
        return self.unternehmen_id is not None or self.firmen.exists() or self.personen.exists()

    def zusatzwerte(self):
        """[(Bezeichnung, Wert)] der eigenen Felder, in der eingestellten Reihenfolge."""
        if not self.zusatzfelder:
            return []
        ergebnis = []
        for f in AktivitaetsFeld.objects.filter(art__schluessel=self.art):
            wert = self.zusatzfelder.get(f.schluessel)
            if wert in (None, ""):
                continue
            if f.feldtyp == AktivitaetsFeld.JANEIN:
                wert = "ja" if wert else "nein"
            elif f.feldtyp == AktivitaetsFeld.DATUM:
                wert = ".".join(reversed(str(wert).split("-")))
            ergebnis.append((f.bezeichnung, wert))
        return ergebnis

    @property
    def ist_breitenaktion(self):
        return self.art in self.BREITENAKTIONEN

    def firmen_setzen(self, unternehmen_liste):
        """Beteiligte Unternehmen setzen; das erste wird Hauptunternehmen."""
        liste = [u for u in unternehmen_liste if u is not None]
        self.unternehmen = liste[0] if liste else None
        self.save(update_fields=["unternehmen"])
        self.firmen.set(liste)


class Aufgabe(models.Model):
    """Aufgabe an eine Kollegin oder einen Kollegen, meist aus einer Aktivität heraus."""

    titel = models.CharField("Was ist zu tun?", max_length=200)
    beschreibung = models.TextField(blank=True)
    faellig_am = models.DateField("Bis wann?", null=True, blank=True)
    zugewiesen_an = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="aufgaben", verbose_name="Für wen?"
    )
    erstellt_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="vergebene_aufgaben"
    )
    kontakt = models.ForeignKey(Kontakt, null=True, blank=True, on_delete=models.SET_NULL, related_name="aufgaben")
    unternehmen = models.ForeignKey(
        Unternehmen, null=True, blank=True, on_delete=models.CASCADE, related_name="aufgaben"
    )
    erledigt = models.BooleanField(default=False)
    erledigt_am = models.DateTimeField(null=True, blank=True)
    erstellt_am = models.DateTimeField(auto_now_add=True)
    benachrichtigt = models.BooleanField(default=False, editable=False)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Aufgabe"
        verbose_name_plural = "Aufgaben"
        ordering = ["erledigt", "faellig_am", "-erstellt_am"]

    def __str__(self):
        return self.titel

    def get_absolute_url(self):
        return reverse("kontakte:aufgaben") + f"#aufgabe-{self.pk}"
