"""Serienmails an Verteiler, mit Platzhaltern, Abmeldelink und Versandprotokoll."""

import uuid

from django.conf import settings
from django.db import models
from django.urls import reverse

from adressen.models import Person, Unternehmen, Verteiler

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
        "Interner Titel", max_length=150, help_text="Nur intern sichtbar, z. B. „Newsletter Januar“"
    )
    verteiler = models.ForeignKey(Verteiler, on_delete=models.PROTECT, related_name="serienmails")
    absender_name = models.CharField(max_length=120, default="Wirtschaftsförderung")
    absender_email = models.EmailField(default="info@wirtschaftsfoerderung.example")
    betreff = models.CharField(max_length=200)
    text = models.TextField(
        help_text="Platzhalter wie {{briefanrede}} werden für jede Person ersetzt. "
        "Der Abmeldelink wird automatisch angehängt."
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
