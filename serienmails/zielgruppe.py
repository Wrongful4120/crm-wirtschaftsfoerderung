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
    (HAUPT_SONST_UNTERNEHMEN, "Hauptkontakt, sonst Unternehmen",
     "Pro Unternehmen eine Mail an den Hauptkontakt; fehlt er, an die allgemeine Adresse."),
    (HAUPTKONTAKT, "Nur Hauptkontakt", "Pro Unternehmen eine Mail an den Hauptkontakt."),
    (ALLE, "Alle Kontakte", "Alle hinterlegten Ansprechpartner."),
    (UNTERNEHMEN, "Unternehmen (allgemeine Adresse)", "Nur die allgemeine Mailadresse des Unternehmens."),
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


# Einfache Zielgruppe (ab Version 2.7): wenige Filter, als URL-Parameter gespeichert
FILTER_FELDER = ["wz", "ma_min", "ma_max", "ort", "tag", "verteiler"]


def filter_params(serienmail):
    return QueryDict((serienmail.zielgruppe or {}).get("filter", ""))


def filter_text(serienmail):
    """Lesbare Beschreibung der Zielgruppe, z. B. ["Branche: C", "Ort: Musterstadt"]."""
    z = serienmail.zielgruppe or {}
    p = filter_params(serienmail)
    teile = []
    if z.get("liste_text"):
        teile.append(f"Aus der Unternehmensliste: {z['liste_text']}")
    if p.getlist("wz"):
        teile.append("Branche: " + ", ".join(p.getlist("wz")))
    if p.get("ma_min") or p.get("ma_max"):
        teile.append(f"Beschäftigte: {p.get('ma_min') or '0'} bis {p.get('ma_max') or 'beliebig'}")
    if p.get("ort"):
        teile.append(f"Ort: {p['ort']}")
    if p.getlist("tag"):
        teile.append("Tags: " + ", ".join(Tag.objects.filter(pk__in=[t for t in p.getlist("tag") if t.isdigit()]).values_list("name", flat=True)))
    if p.getlist("verteiler"):
        teile.append("Verteiler: " + ", ".join(Verteiler.objects.filter(pk__in=[v for v in p.getlist("verteiler") if v.isdigit()]).values_list("name", flat=True)))
    return teile


def _verteiler_personen(ids, user):
    from adressen.dienste import verteiler_empfaenger

    personen = set()
    for v in Verteiler.objects.filter(pk__in=ids):
        aktiv, ausgeschlossen = verteiler_empfaenger(v, user)
        personen |= {z[0].pk for z in aktiv} | {z[0].pk for z in ausgeschlossen}
    return personen


def _mengen_filter(serienmail, user):
    from adressen.filter import UnternehmensFilter

    z = serienmail.zielgruppe or {}
    params = filter_params(serienmail).copy()
    verteiler = [v for v in params.getlist("verteiler") if v.isdigit()]
    params.pop("verteiler", None)
    if z.get("liste"):
        for k, werte in QueryDict(z["liste"]).lists():
            for w in werte:
                params.appendlist(k, w)
    hat_firmenfilter = any(w for _, werte in params.lists() for w in werte)
    if not hat_firmenfilter and not verteiler:
        return set(), set(), set(), set()
    firmen = set(UnternehmensFilter(params, user).queryset().values_list("pk", flat=True)) if hat_firmenfilter else None
    if verteiler:
        personen = _verteiler_personen(verteiler, user)
        if firmen is not None:
            personen = set(Zuordnung.objects.filter(person_id__in=personen, unternehmen_id__in=firmen).values_list("person_id", flat=True))
        return set(), personen, set(), set()
    return firmen, set(), set(), set()


def mengen(serienmail, user):
    """Unternehmens- und Personen-IDs der Zielgruppe."""
    z = serienmail.zielgruppe or {}
    if "filter" in z or "liste" in z:
        return _mengen_filter(serienmail, user)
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
