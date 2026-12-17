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
    personen = models.ManyToManyField(
        Person, blank=True, related_name="kontakte", verbose_name="Gesprächspartner"
    )
    betreff = models.CharField(max_length=200)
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
    vertraulich = models.BooleanField(
        default=False,
        help_text="Notiz und Ergebnis sehen nur die erfassende Person, Beteiligte und die Administration.",
    )
    serienmail = models.ForeignKey(
        "serienmails.Serienmail", null=True, blank=True, on_delete=models.SET_NULL, related_name="kontakte"
    )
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

    def get_art_display(self):
        a = arten_dict().get(self.art)
        return a.name if a else dict(self.ARTEN).get(self.art, self.art)

    @property
    def symbol(self):
        a = arten_dict().get(self.art)
        return a.symbol if a else self.SYMBOLE.get(self.art, "•")

    @property
    def ist_zugeordnet(self):
        return self.unternehmen_id is not None or self.personen.exists()

    def darf_inhalt_sehen(self, user, admin=False):
        if not self.vertraulich or admin:
            return True
        if self.erfasst_von_id == user.pk:
            return True
        return self.beteiligte.filter(pk=user.pk).exists()
