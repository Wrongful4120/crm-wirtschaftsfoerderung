"""Aufgaben an Kolleginnen und Kollegen und die Benachrichtigung per Mail."""

from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse

from serienmails.versand import adresse_erlaubt

from .models import Aufgabe


def _name(user):
    return (user.get_full_name() or user.username) if user else "Jemand"


def benachrichtigen(aufgabe: Aufgabe):
    """Schickt der zugewiesenen Person eine Mail. Im Prototyp nur an .example-Adressen (Testpostfach).

    Gibt True zurück, wenn eine Mail verschickt wurde.
    """
    empfaenger = aufgabe.zugewiesen_an
    if not empfaenger.email or not adresse_erlaubt(empfaenger.email):
        return False
    if aufgabe.erstellt_von_id == empfaenger.pk:
        return False  # eigene Aufgaben brauchen keine Mail
    link = settings.CRM_BASIS_URL.rstrip("/") + reverse("kontakte:aufgaben")
    zeilen = [
        f"Hallo {empfaenger.first_name or empfaenger.username},",
        "",
        f"{_name(aufgabe.erstellt_von)} hat dir im CRM eine Aufgabe gegeben:",
        "",
        f"  {aufgabe.titel}",
    ]
    if aufgabe.unternehmen:
        zeilen.append(f"  Unternehmen: {aufgabe.unternehmen.name}")
    if aufgabe.faellig_am:
        zeilen.append(f"  Bis: {aufgabe.faellig_am:%d.%m.%Y}")
    if aufgabe.beschreibung:
        zeilen += ["", aufgabe.beschreibung]
    if aufgabe.kontakt:
        zeilen += ["", f"Aus der Aktivität: {aufgabe.kontakt.betreff}"]
    zeilen += ["", f"Deine Aufgaben: {link}"]
    try:
        send_mail(
            f"Neue Aufgabe: {aufgabe.titel}",
            "\n".join(zeilen),
            settings.DEFAULT_FROM_EMAIL,
            [empfaenger.email],
        )
    except OSError:
        return False  # Testpostfach nicht erreichbar: Aufgabe bleibt trotzdem bestehen
    aufgabe.benachrichtigt = True
    aufgabe.save(update_fields=["benachrichtigt"])
    return True
