"""Versand von Serienmails.

Im Prototyp gehen alle Mails an das lokale Testpostfach (Mailpit). Zusätzlich
werden nur Adressen auf ".example" beliefert (SERIENMAIL_NUR_EXAMPLE).
"""

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape, linebreaks

from adressen.dienste import verteiler_empfaenger
from kontakte.models import Kontakt

from .models import Empfang, Serienmail


class VersandFehler(Exception):
    pass


def personalisieren(text, person, unternehmen, funktion):
    werte = {
        "{{briefanrede}}": person.briefanrede if person else "Sehr geehrte Damen und Herren",
        "{{vorname}}": person.vorname if person else "",
        "{{nachname}}": person.nachname if person else "",
        "{{unternehmen}}": str(unternehmen) if unternehmen else "",
        "{{funktion}}": funktion or "",
    }
    for platzhalter, wert in werte.items():
        text = text.replace(platzhalter, wert)
    return text


def abmeldelink(token):
    return settings.CRM_BASIS_URL.rstrip("/") + reverse("newsletter_abmelden", args=[token])


def baue_nachricht(serienmail, person, unternehmen, funktion, an, token=None, test=False):
    betreff = personalisieren(serienmail.betreff, person, unternehmen, funktion)
    text = personalisieren(serienmail.text, person, unternehmen, funktion)
    link = abmeldelink(token) if token else settings.CRM_BASIS_URL.rstrip("/") + "/newsletter/abmelden/(Beispiel)/"
    fuss = f"\n\n--\nSie erhalten diese Nachricht von {serienmail.absender_name}.\nAbmelden: {link}"
    html = (
        linebreaks(escape(text))
        + f'<hr><p style="font-size:12px;color:#666">Sie erhalten diese Nachricht von {escape(serienmail.absender_name)}. '
        f'<a href="{link}">Vom Verteiler abmelden</a></p>'
    )
    nachricht = EmailMultiAlternatives(
        subject=("[TEST] " if test else "") + betreff,
        body=text + fuss,
        from_email=f"{serienmail.absender_name} <{serienmail.absender_email}>",
        to=[an],
        headers={"List-Unsubscribe": f"<{link}>"},
    )
    nachricht.attach_alternative(html, "text/html")
    return nachricht


def empfaenger(serienmail, user):
    return verteiler_empfaenger(serienmail.verteiler, user)


def adresse_erlaubt(email):
    return not settings.SERIENMAIL_NUR_EXAMPLE or email.lower().endswith(".example")


def testmail(serienmail, user, an):
    aktiv, _ = empfaenger(serienmail, user)
    person, unternehmen, funktion = aktiv[0] if aktiv else (None, None, "")
    if not adresse_erlaubt(an):
        raise VersandFehler("Im Prototyp gehen Mails nur an Adressen, die auf .example enden.")
    baue_nachricht(serienmail, person, unternehmen, funktion, an, test=True).send()


def versenden(serienmail: Serienmail, user):
    """Versendet eine Serienmail genau einmal und protokolliert jeden Empfang."""
    verbindung = get_connection()
    try:
        verbindung.open()
    except Exception as fehler:  # noqa: BLE001
        raise VersandFehler(f"Mailserver nicht erreichbar ({fehler}). Es wurde nichts versendet.") from fehler

    with transaction.atomic():
        gesperrt = Serienmail.objects.select_for_update().get(pk=serienmail.pk)
        if gesperrt.status != Serienmail.ENTWURF:
            verbindung.close()
            raise VersandFehler("Diese Serienmail wurde bereits versendet.")
        gesperrt.status = Serienmail.VERSENDET
        gesperrt.versendet_am = timezone.now()
        gesperrt.versendet_von = user
        gesperrt.save()

    aktiv, _ = empfaenger(serienmail, user)
    ergebnis = {"gesendet": 0, "uebersprungen": 0, "fehler": 0}
    try:
        for person, unternehmen, funktion in aktiv:
            empfang = Empfang(serienmail=gesperrt, person=person, unternehmen=unternehmen, email=person.email)
            if not adresse_erlaubt(person.email):
                empfang.status = Empfang.UEBERSPRUNGEN
                empfang.hinweis = "Prototyp: nur .example-Adressen"
                empfang.save()
                ergebnis["uebersprungen"] += 1
                continue
            empfang.save()
            try:
                nachricht = baue_nachricht(
                    gesperrt, person, unternehmen, funktion, person.email, token=empfang.abmelde_token
                )
                nachricht.connection = verbindung
                nachricht.send()
                empfang.status = Empfang.GESENDET
                ergebnis["gesendet"] += 1
                kontakt = Kontakt.objects.create(
                    art=Kontakt.SERIENMAIL,
                    zeitpunkt=gesperrt.versendet_am,
                    unternehmen=unternehmen,
                    betreff=f"Serienmail: {gesperrt.betreff}",
                    erfasst_von=user,
                    serienmail=gesperrt,
                )
                kontakt.personen.add(person)
            except Exception as fehler:  # noqa: BLE001 - jeder Fehler wird protokolliert
                empfang.status = Empfang.FEHLER
                empfang.hinweis = str(fehler)[:250]
                ergebnis["fehler"] += 1
            empfang.save()
    finally:
        verbindung.close()
    return ergebnis
