"""Zielgruppe einer Serienmail aus Bausteinen zusammensetzen.

Eine Zielgruppe besteht aus Bausteinen, die entweder hinzufügen („plus“) oder
ausschließen („minus“). Jeder Baustein liefert Unternehmen und/oder Personen:

- filter        aktuelle Auswahl aus der Unternehmensliste (URL-Parameter)
- gespeichert   ein gespeicherter Filter
- verteiler     ein Verteiler (fest: Personen, dynamisch: Unternehmen aus dem Filter)
- tag           Unternehmen mit einem Tag
- wz            Unternehmen einer Branche (WZ-Code, auch Abschnitt wie „C“)
- unternehmen   ein einzelnes Unternehmen
- person        eine einzelne Person

Danach legt der „Adressat“ fest, wer bei jedem Unternehmen die Mail bekommt:
die allgemeine Adresse, der Hauptkontakt, alle Ansprechpartner oder der Hauptkontakt
und ersatzweise die allgemeine Adresse.
"""

from collections import Counter
from dataclasses import dataclass

from django.http import QueryDict

from adressen.models import GespeicherterFilter, Person, Tag, Unternehmen, Verteiler, WZKlasse, Zuordnung

TYPEN = [
    ("filter", "Auswahl aus der Unternehmensliste"),
    ("gespeichert", "Gespeicherter Filter"),
    ("verteiler", "Verteiler"),
    ("tag", "Unternehmen mit Tag"),
    ("wz", "Unternehmen einer Branche"),
    ("unternehmen", "Einzelnes Unternehmen"),
    ("person", "Einzelne Person"),
]
SYMBOLE = {
    "filter": "bi-funnel",
    "gespeichert": "bi-bookmark",
    "verteiler": "bi-people",
    "tag": "bi-tag",
    "wz": "bi-diagram-3",
    "unternehmen": "bi-building",
    "person": "bi-person",
}

UNTERNEHMEN = "unternehmen"
HAUPTKONTAKT = "hauptkontakt"
ALLE = "alle"
HAUPT_SONST_UNTERNEHMEN = "hauptkontakt_sonst_unternehmen"
ADRESSATEN = [
    (HAUPT_SONST_UNTERNEHMEN, "Hauptansprechpartner, sonst allgemeine Adresse",
     "Pro Unternehmen eine Mail. Ist kein Hauptkontakt mit Mailadresse hinterlegt, geht sie an die allgemeine Adresse (info@ …)."),
    (HAUPTKONTAKT, "Nur Hauptansprechpartner",
     "Pro Unternehmen eine Mail an die als Hauptkontakt markierte Person. Unternehmen ohne Hauptkontakt fallen heraus."),
    (ALLE, "Alle Ansprechpartner",
     "Jede Person, die beim Unternehmen hinterlegt ist, bekommt die Mail. Gut für Einladungen."),
    (UNTERNEHMEN, "Nur allgemeine Unternehmensadresse",
     "Die Mail geht an die allgemeine Adresse des Unternehmens, nicht an Personen."),
]


@dataclass
class Empfaenger:
    person: Person | None
    unternehmen: Unternehmen | None
    funktion: str
    email: str

    @property
    def name(self):
        if self.person:
            return self.person.voller_name
        return f"{self.unternehmen} (allgemein)" if self.unternehmen else self.email


def typ_name(typ):
    return dict(TYPEN).get(typ, typ)


def beschreibung(typ, wert):
    """Lesbarer Text zu einem Baustein, z. B. „Tag: Digitalisierung“."""
    try:
        if typ == "gespeichert":
            return str(GespeicherterFilter.objects.get(pk=wert))
        if typ == "verteiler":
            return str(Verteiler.objects.get(pk=wert))
        if typ == "tag":
            return Tag.objects.get(pk=wert).name
        if typ == "wz":
            k = WZKlasse.objects.filter(code=wert).first()
            return f"{wert} {k.bezeichnung}" if k else str(wert)
        if typ == "unternehmen":
            return Unternehmen.objects.get(pk=wert).name
        if typ == "person":
            return Person.objects.get(pk=wert).voller_name
    except (GespeicherterFilter.DoesNotExist, Verteiler.DoesNotExist, Tag.DoesNotExist,
            Unternehmen.DoesNotExist, Person.DoesNotExist, ValueError):
        return "(nicht mehr vorhanden)"
    return str(wert)


def _aus_filter(parameter, user):
    from adressen.filter import UnternehmensFilter

    return set(UnternehmensFilter(QueryDict(parameter), user).queryset().values_list("pk", flat=True))


def baustein_menge(baustein, user):
    """(Unternehmens-IDs, Personen-IDs) eines Bausteins."""
    typ, wert = baustein.get("typ"), baustein.get("wert")
    try:
        if typ == "filter":
            return _aus_filter(wert or "", user), set()
        if typ == "gespeichert":
            f = GespeicherterFilter.objects.filter(pk=wert).first()
            return (_aus_filter(f.parameter, user) if f else set()), set()
        if typ == "verteiler":
            v = Verteiler.objects.filter(pk=wert).first()
            if v is None:
                return set(), set()
            if v.art == Verteiler.ART_FEST:
                return set(), set(v.personen.values_list("pk", flat=True))
            return (_aus_filter(v.filter.parameter, user) if v.filter else set()), set()
        if typ == "tag":
            return set(Unternehmen.objects.filter(tags__id=wert).values_list("pk", flat=True)), set()
        if typ == "wz":
            q = QueryDict(mutable=True)
            q["wz"] = str(wert)
            return _aus_filter(q.urlencode(), user), set()
        if typ == "unternehmen":
            return set(Unternehmen.objects.filter(pk=wert).values_list("pk", flat=True)), set()
        if typ == "person":
            return set(), set(Person.objects.filter(pk=wert).values_list("pk", flat=True))
    except (ValueError, TypeError):
        pass
    return set(), set()


def bausteine(serienmail):
    """Bausteine der Serienmail; ältere Entwürfe mit Verteiler werden als ein Baustein gelesen."""
    liste = list((serienmail.zielgruppe or {}).get("bausteine", []))
    if not liste and serienmail.verteiler_id:
        liste = [{"modus": "plus", "typ": "verteiler", "wert": serienmail.verteiler_id}]
    for b in liste:
        b.setdefault("text", beschreibung(b.get("typ"), b.get("wert")))
        b["typ_name"] = typ_name(b.get("typ"))
        b["symbol"] = SYMBOLE.get(b.get("typ"), "bi-dot")
    return liste


def mengen(serienmail, user):
    """Unternehmens- und Personen-IDs nach Plus- und Minus-Bausteinen."""
    firmen, personen, ohne_firmen, ohne_personen = set(), set(), set(), set()
    for b in bausteine(serienmail):
        u, p = baustein_menge(b, user)
        if b.get("modus") == "minus":
            ohne_firmen |= u
            ohne_personen |= p
        else:
            firmen |= u
            personen |= p
    return firmen - ohne_firmen, personen - ohne_personen, ohne_firmen, ohne_personen


def berechnen(serienmail, user):
    """Empfängerliste: (aktiv, ausgeschlossen, kennzahlen).

    aktiv: [Empfaenger], ausgeschlossen: [(Empfaenger, Grund)].
    """
    firmen_ids, personen_ids, ohne_firmen, ohne_personen = mengen(serienmail, user)
    adressat = serienmail.adressat or HAUPT_SONST_UNTERNEHMEN
    funktion = (serienmail.funktion_enthaelt or "").strip().lower()

    kandidaten, ausgeschlossen = [], []
    firmen = Unternehmen.objects.filter(pk__in=firmen_ids).prefetch_related("zuordnungen__person").order_by("name")
    for u in firmen:
        zuordnungen = [z for z in u.zuordnungen.all() if z.person_id not in ohne_personen]
        if funktion:
            zuordnungen = [z for z in zuordnungen if funktion in (z.funktion or "").lower()]
        allgemein = Empfaenger(None, u, "", u.email)
        if adressat == UNTERNEHMEN:
            kandidaten.append(allgemein)
            continue
        if adressat == ALLE:
            if zuordnungen:
                kandidaten.extend(Empfaenger(z.person, u, z.funktion, z.person.email) for z in zuordnungen)
            else:
                ausgeschlossen.append((allgemein, "keine passenden Ansprechpartner"))
            continue
        haupt = [z for z in zuordnungen if z.hauptkontakt]
        nutzbar = [z for z in haupt if z.person.email and not z.person.serienmail_abgemeldet]
        if nutzbar:
            kandidaten.append(Empfaenger(nutzbar[0].person, u, nutzbar[0].funktion, nutzbar[0].person.email))
        elif adressat == HAUPT_SONST_UNTERNEHMEN:
            kandidaten.append(allgemein)
        elif haupt:
            z = haupt[0]
            kandidaten.append(Empfaenger(z.person, u, z.funktion, z.person.email))
        else:
            ausgeschlossen.append((allgemein, "kein Hauptkontakt hinterlegt"))

    # Einzeln gewählte Personen (Baustein „Person“ oder fester Verteiler)
    einzeln = Person.objects.filter(pk__in=personen_ids).prefetch_related("zuordnungen__unternehmen")
    for p in einzeln:
        z = next((z for z in p.zuordnungen.all() if z.unternehmen_id not in ohne_firmen), None)
        if z is None and p.zuordnungen.exists():
            continue  # Unternehmen ist ausgeschlossen
        kandidaten.append(Empfaenger(p, z.unternehmen if z else None, z.funktion if z else "", p.email))

    aktiv, gesehen = [], set()
    for e in kandidaten:
        if e.person and e.person.serienmail_abgemeldet:
            ausgeschlossen.append((e, "abgemeldet"))
        elif e.person is None and e.unternehmen and e.unternehmen.serienmail_abgemeldet:
            ausgeschlossen.append((e, "allgemeine Adresse abgemeldet"))
        elif not e.email:
            ausgeschlossen.append((e, "keine E-Mail-Adresse" if e.person else "keine allgemeine E-Mail-Adresse"))
        elif e.email.lower() in gesehen:
            continue  # dieselbe Adresse nur einmal anschreiben
        else:
            gesehen.add(e.email.lower())
            aktiv.append(e)
    kennzahlen = {
        "unternehmen": len(firmen_ids),
        "personen_einzeln": len(personen_ids),
        "gruende": Counter(g for _, g in ausgeschlossen).most_common(),
    }
    return aktiv, ausgeschlossen, kennzahlen
