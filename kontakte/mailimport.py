"""Bestehende Mails (.eml oder Outlook-.msg) einlesen und mit dem Bestand abgleichen."""

import email
import email.policy
import html
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from email.utils import getaddresses, parseaddr, parsedate_to_datetime

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone

from adressen.models import Person, Unternehmen

MAX_GROESSE = 15 * 1024 * 1024
INTERNE_DOMAIN = "wirtschaftsfoerderung.example"


class MailFehler(Exception):
    pass


@dataclass
class GeleseneMail:
    betreff: str = ""
    absender: tuple = ("", "")
    empfaenger: list = field(default_factory=list)  # [(name, adresse)]
    datum: datetime | None = None
    text: str = ""


def _ohne_html(text):
    text = re.sub(r"(?is)<(script|style).*?</\1>", "", text)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(re.sub(r"\n{3,}", "\n\n", text)).strip()


def _lies_eml(daten: bytes) -> GeleseneMail:
    msg = email.message_from_bytes(daten, policy=email.policy.default)
    teil = msg.get_body(preferencelist=("plain", "html"))
    text = ""
    if teil is not None:
        text = teil.get_content()
        if teil.get_content_type() == "text/html":
            text = _ohne_html(text)
    datum = None
    if msg["date"]:
        try:
            datum = parsedate_to_datetime(str(msg["date"]))
        except (TypeError, ValueError):
            datum = None
    adressen = getaddresses([str(msg.get(k, "")) for k in ("to", "cc")])
    return GeleseneMail(
        betreff=str(msg.get("subject", "")),
        absender=parseaddr(str(msg.get("from", ""))),
        empfaenger=[a for a in adressen if a[1]],
        datum=datum,
        text=text.strip(),
    )


def _lies_msg(daten: bytes) -> GeleseneMail:
    import extract_msg

    with tempfile.NamedTemporaryFile(suffix=".msg") as tmp:
        tmp.write(daten)
        tmp.flush()
        msg = extract_msg.openMsg(tmp.name)
        try:
            text = msg.body or ""
            if not text and getattr(msg, "htmlBody", None):
                text = _ohne_html(msg.htmlBody.decode("utf-8", "ignore"))
            adressen = getaddresses([msg.to or "", msg.cc or ""])
            return GeleseneMail(
                betreff=msg.subject or "",
                absender=parseaddr(msg.sender or ""),
                empfaenger=[a for a in adressen if a[1]],
                datum=msg.date if isinstance(msg.date, datetime) else None,
                text=text.strip(),
            )
        finally:
            msg.close()


def lies_mail(datei) -> GeleseneMail:
    if datei.size > MAX_GROESSE:
        raise MailFehler("Die Datei ist größer als 15 MB.")
    name = datei.name.lower()
    daten = datei.read()
    try:
        if name.endswith(".msg"):
            return _lies_msg(daten)
        if name.endswith(".eml"):
            return _lies_eml(daten)
    except MailFehler:
        raise
    except Exception as fehler:  # noqa: BLE001 - kaputte Dateien freundlich melden
        raise MailFehler(f"Die Mail konnte nicht gelesen werden ({fehler.__class__.__name__}).") from fehler
    raise MailFehler("Bitte eine .eml- oder .msg-Datei verwenden (Outlook: Mail auf den Desktop ziehen).")


def _intern(adresse):
    adresse = adresse.lower()
    if adresse.endswith("@" + INTERNE_DOMAIN):
        return True
    return get_user_model().objects.filter(email__iexact=adresse).exists()


def abgleich(mail: GeleseneMail):
    """Ordnet die Adressen der Mail bekannten Personen und Unternehmen zu.

    Gibt ein dict zurück mit: art (mail_ein/mail_aus), personen (bekannt), unbekannt (Adressen),
    unternehmen (Vorschlag oder None).
    """
    absender = mail.absender[1].lower()
    gesendet = bool(absender) and _intern(absender)
    alle = [(mail.absender[0], absender)] + [(n, a.lower()) for n, a in mail.empfaenger]
    extern = []
    for name, adresse in alle:
        if adresse and not _intern(adresse) and adresse not in [a for _, a in extern]:
            extern.append((name, adresse))
    personen, unbekannt = [], []
    for name, adresse in extern:
        person = Person.objects.filter(email__iexact=adresse).first()
        if person:
            personen.append(person)
        else:
            unbekannt.append((name, adresse))
    unternehmen = None
    for p in personen:
        z = p.zuordnungen.select_related("unternehmen").first()
        if z:
            unternehmen = z.unternehmen
            break
    if unternehmen is None:
        for _, adresse in extern:
            domain = adresse.split("@")[-1]
            unternehmen = Unternehmen.objects.filter(
                Q(email__iendswith="@" + domain) | Q(website__icontains=domain)
            ).first()
            if unternehmen:
                break
    return {
        "art": "mail_aus" if gesendet else "mail_ein",
        "personen": personen,
        "unbekannt": unbekannt,
        "unternehmen": unternehmen,
    }


def zeitpunkt(mail: GeleseneMail):
    if not mail.datum:
        return timezone.localtime().replace(second=0, microsecond=0)
    datum = mail.datum if timezone.is_aware(mail.datum) else timezone.make_aware(mail.datum)
    return timezone.localtime(datum).replace(second=0, microsecond=0)
