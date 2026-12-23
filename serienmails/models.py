"""Serienmails an Verteiler, mit Platzhaltern, Abmeldelink und Versandprotokoll."""

import uuid

from django.conf import settings
from django.db import models
from django.urls import reverse

from adressen.models import Person, Unternehmen, Verteiler

from .zielgruppe import ADRESSATEN

PLATZHALTER = [
    ("{{briefanrede}}", "Sehr geehrte Frau Muster / Sehr geehrter Herr Muster"),
    ("{{vorname}}", "Vorname"),
    ("{{nachname}}", "Nachname"),
    ("{{unternehmen}}", "Name des Unternehmens"),
    ("{{funktion}}", "Funktion im Unternehmen"),
]


class Serienmail(models.Model):
    ENTWURF = "entwurf"
    VERSENDET = "versendet"
    STATUS = [(ENTWURF, "Entwurf"), (VERSENDET, "Versendet")]

    titel = models.CharField(
        "Arbeitstitel", max_length=150, help_text="Nur intern sichtbar, z. B. „Newsletter Januar“"
    )
    verteiler = models.ForeignKey(
        Verteiler, null=True, blank=True, on_delete=models.PROTECT, related_name="serienmails",
        help_text="Nur noch bei älteren Serienmails; neue setzen ihre Zielgruppe aus Bausteinen zusammen.",
    )
    zielgruppe = models.JSONField(default=dict, blank=True, help_text="Bausteine der Zielgruppe (plus/minus)")
    adressat = models.CharField(
        "Wer bekommt die Mail?", max_length=40, default="hauptkontakt_sonst_unternehmen",
        choices=[(k, n) for k, n, _ in ADRESSATEN],
    )
    funktion_enthaelt = models.CharField(
        "Nur Personen mit Funktion", max_length=120, blank=True, help_text="Optional, z. B. „Geschäftsführung“"
    )
    absender_name = models.CharField(max_length=120, default="Wirtschaftsförderung")
    absender_email = models.EmailField(default="info@wirtschaftsfoerderung.example")
    betreff = models.CharField(max_length=200, blank=True)
    text = models.TextField(
        blank=True,
        help_text="Platzhalter wie {{briefanrede}} werden für jede Person ersetzt. "
        "Der Abmeldelink wird automatisch angehängt."
    )
    inhalt_html = models.TextField("Inhalt", blank=True, help_text="Formatierter Text oder eingefügtes HTML")
    editor_modus = models.CharField(
        max_length=10, default="editor", choices=[("editor", "Editor"), ("html", "HTML")]
    )
    status = models.CharField(max_length=12, choices=STATUS, default=ENTWURF)
    erstellt_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="serienmails"
    )
    erstellt_am = models.DateTimeField(auto_now_add=True)
    versendet_am = models.DateTimeField(null=True, blank=True)
    versendet_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "Serienmail"
        verbose_name_plural = "Serienmails"
        ordering = ["-erstellt_am"]

    def __str__(self):
        return self.titel

    def get_absolute_url(self):
        return reverse("serienmails:detail", args=[self.pk])

    @property
    def zielgruppe_kurz(self):
        """Kurzbeschreibung für Listen, z. B. „Tag Digitalisierung, ohne Musterbau GmbH“."""
        z = self.zielgruppe or {}
        if "filter" in z or "liste" in z:
            from .zielgruppe import filter_text

            return "; ".join(filter_text(self)) or "–"
        teile = []
        for b in z.get("bausteine", []):
            teile.append(("ohne " if b.get("modus") == "minus" else "") + str(b.get("text") or b.get("wert")))
        if not teile and self.verteiler_id:
            teile.append(str(self.verteiler))
        return ", ".join(teile) or "–"

    @property
    def hat_inhalt(self):
        return bool(self.betreff and (self.inhalt_html.strip() or self.text.strip()))

    @property
    def hat_zielgruppe(self):
        z = self.zielgruppe or {}
        return bool(z.get("filter") or z.get("liste") or z.get("bausteine") or self.verteiler_id)

    @property
    def ist_entwurf(self):
        return self.status == self.ENTWURF


class Empfang(models.Model):
    """Ein Empfänger einer versendeten Serienmail."""

    GESENDET = "gesendet"
    UEBERSPRUNGEN = "uebersprungen"
    FEHLER = "fehler"
    STATUS = [(GESENDET, "Gesendet"), (UEBERSPRUNGEN, "Übersprungen"), (FEHLER, "Fehler")]

    serienmail = models.ForeignKey(Serienmail, on_delete=models.CASCADE, related_name="empfaenge")
    person = models.ForeignKey(Person, null=True, on_delete=models.SET_NULL, related_name="empfaenge")
    unternehmen = models.ForeignKey(Unternehmen, null=True, blank=True, on_delete=models.SET_NULL)
    email = models.EmailField()
    status = models.CharField(max_length=15, choices=STATUS)
    hinweis = models.CharField(max_length=255, blank=True)
    abmelde_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    zeitpunkt = models.DateTimeField(auto_now_add=True)
    abgemeldet_am = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Empfang"
        verbose_name_plural = "Empfänge"
        ordering = ["email"]

    def __str__(self):
        return f"{self.email} ({self.get_status_display()})"
