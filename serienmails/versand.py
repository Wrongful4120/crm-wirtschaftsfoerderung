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

from kontakte.models import Kontakt

from . import zielgruppe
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


def personalisieren_html(html, person, unternehmen, funktion):
    """Wie personalisieren, aber die eingesetzten Werte werden für HTML maskiert."""
    werte = {
        "{{briefanrede}}": person.briefanrede if person else "Sehr geehrte Damen und Herren",
        "{{vorname}}": person.vorname if person else "",
        "{{nachname}}": person.nachname if person else "",
        "{{unternehmen}}": str(unternehmen) if unternehmen else "",
        "{{funktion}}": funktion or "",
    }
    for platzhalter, wert in werte.items():
        html = html.replace(platzhalter, escape(wert))
    return html


def html_zu_text(html):
    """Einfache Textfassung einer HTML-Mail (für Mailprogramme ohne HTML)."""
    import re
    from html import unescape

    text = re.sub(r"(?is)<(script|style).*?</\1>", "", html)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h[1-6]>|</li>|</tr>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = unescape(text)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(z.strip() for z in text.splitlines())).strip()


def beispiel_empfaenger():
    """Beispieldaten für die Vorschau, solange keine Zielgruppe gewählt ist."""
    from adressen.models import Person, Unternehmen

    from .zielgruppe import Empfaenger

    person = Person(anrede="frau", vorname="Erika", nachname="Musterfrau", email="erika.musterfrau@beispiel.example")
    return Empfaenger(person, Unternehmen(name="Muster GmbH"), "Geschäftsführung", person.email)


def inhalt(serienmail, person, unternehmen, funktion):
    """(betreff, text, html_inhalt) für einen Empfänger, ohne Abmelde-Fuß."""
    betreff = personalisieren(serienmail.betreff, person, unternehmen, funktion)
    if serienmail.inhalt_html.strip():
        html = personalisieren_html(serienmail.inhalt_html, person, unternehmen, funktion)
        return betreff, html_zu_text(html), html
    text = personalisieren(serienmail.text, person, unternehmen, funktion)
    return betreff, text, linebreaks(escape(text))


def abmeldelink(token):
    return settings.CRM_BASIS_URL.rstrip("/") + reverse("newsletter_abmelden", args=[token])


def baue_nachricht(serienmail, person, unternehmen, funktion, an, token=None, test=False):
    betreff, text, html_inhalt = inhalt(serienmail, person, unternehmen, funktion)
    link = abmeldelink(token) if token else settings.CRM_BASIS_URL.rstrip("/") + "/newsletter/abmelden/(Beispiel)/"
    fuss = f"\n\n--\nSie erhalten diese Nachricht von {serienmail.absender_name}.\nAbmelden: {link}"
    html = (
        html_inhalt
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
    """(aktiv, ausgeschlossen, kennzahlen) – siehe zielgruppe.berechnen."""
    return zielgruppe.berechnen(serienmail, user)


def adresse_erlaubt(email):
    return not settings.SERIENMAIL_NUR_EXAMPLE or email.lower().endswith(".example")


def testmail(serienmail, user, an):
    aktiv, _, _ = empfaenger(serienmail, user)
    e = aktiv[0] if aktiv else zielgruppe.Empfaenger(None, None, "", an)
    person, unternehmen, funktion = e.person, e.unternehmen, e.funktion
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

    aktiv, _, _ = empfaenger(serienmail, user)
    ergebnis = {"gesendet": 0, "uebersprungen": 0, "fehler": 0}
    # Eine Aktivität „Serienmail“ je Unternehmen (bzw. je Person ohne Unternehmen), als Breitenaktion
    aktivitaeten = {}
    try:
        for e in aktiv:
            empfang = Empfang(serienmail=gesperrt, person=e.person, unternehmen=e.unternehmen, email=e.email)
            if not adresse_erlaubt(e.email):
                empfang.status = Empfang.UEBERSPRUNGEN
                empfang.hinweis = "Prototyp: nur .example-Adressen"
                empfang.save()
                ergebnis["uebersprungen"] += 1
                continue
            empfang.save()
            try:
                nachricht = baue_nachricht(
                    gesperrt, e.person, e.unternehmen, e.funktion, e.email, token=empfang.abmelde_token
                )
                nachricht.connection = verbindung
                nachricht.send()
                empfang.status = Empfang.GESENDET
                ergebnis["gesendet"] += 1
                schluessel = ("u", e.unternehmen.pk) if e.unternehmen else ("p", e.person.pk)
                kontakt = aktivitaeten.get(schluessel)
                if kontakt is None:
                    kontakt = Kontakt.objects.create(
                        art=Kontakt.SERIENMAIL,
                        zeitpunkt=gesperrt.versendet_am,
                        unternehmen=e.unternehmen,
                        betreff=f"Serienmail: {gesperrt.betreff}",
                        erfasst_von=user,
                        serienmail=gesperrt,
                    )
                    aktivitaeten[schluessel] = kontakt
                if e.person:
                    kontakt.personen.add(e.person)
            except Exception as fehler:  # noqa: BLE001 - jeder Fehler wird protokolliert
                empfang.status = Empfang.FEHLER
                empfang.hinweis = str(fehler)[:250]
                ergebnis["fehler"] += 1
            empfang.save()
    finally:
        verbindung.close()
    return ergebnis
