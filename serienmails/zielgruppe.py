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


# Zielgruppe ab Version 2.8: Unternehmens- und Kontaktkriterien, die ineinandergreifen.
#
# zielgruppe = {
#   "filter": "wz=C&ma_min=10&ort=…&tag=3&funktion=…&verteiler=2&hauptkontakt=1",
#   "liste": "<Parameter aus der Unternehmensliste>", "liste_text": "…",
#   "modus": "kontakte" | "unternehmen",   # was angeschrieben wird
#   "ersatz": True | False,                # Ersatzadresse nutzen, wenn die eigentliche fehlt
# }
UNTERNEHMENS_FELDER = ["wz", "ma_min", "ma_max", "ort", "tag"]
KONTAKT_FELDER = ["funktion", "verteiler", "hauptkontakt"]
FILTER_FELDER = UNTERNEHMENS_FELDER + KONTAKT_FELDER
MODUS_KONTAKTE = "kontakte"
MODUS_UNTERNEHMEN = "unternehmen"


def filter_params(serienmail):
    return QueryDict((serienmail.zielgruppe or {}).get("filter", ""))


def ist_filter_zielgruppe(serienmail):
    z = serienmail.zielgruppe or {}
    return "filter" in z or "liste" in z


def einstellungen(serienmail):
    """(modus, ersatz) – ältere Entwürfe werden aus dem Feld „adressat“ abgeleitet."""
    z = serienmail.zielgruppe or {}
    if "modus" in z:
        return z["modus"], bool(z.get("ersatz", True))
    if serienmail.adressat == UNTERNEHMEN:
        return MODUS_UNTERNEHMEN, False
    return MODUS_KONTAKTE, serienmail.adressat == HAUPT_SONST_UNTERNEHMEN


def _kontakt_params(serienmail):
    """Kontaktkriterien; ältere Entwürfe speicherten Funktion und Hauptkontakt am Modell."""
    p = filter_params(serienmail).copy()
    z = serienmail.zielgruppe or {}
    if "modus" not in z and (z.get("filter") or z.get("liste")):
        if serienmail.funktion_enthaelt and not p.get("funktion"):
            p["funktion"] = serienmail.funktion_enthaelt
        if serienmail.adressat in (HAUPTKONTAKT, HAUPT_SONST_UNTERNEHMEN) and not p.get("hauptkontakt"):
            p["hauptkontakt"] = "1"
    return p


def filter_text(serienmail):
    """Lesbare Beschreibung, getrennt nach Unternehmens- und Kontaktkriterien."""
    z = serienmail.zielgruppe or {}
    p = _kontakt_params(serienmail)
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
    if p.get("hauptkontakt"):
        teile.append("Nur Hauptkontakte")
    if p.get("funktion"):
        teile.append(f"Funktion: {p['funktion']}")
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


def _firmen_ids(serienmail, user):
    """IDs der Unternehmen, die die Unternehmenskriterien erfüllen (None = keine Kriterien gesetzt)."""
    from adressen.filter import UnternehmensFilter

    z = serienmail.zielgruppe or {}
    params = QueryDict(mutable=True)
    for k, werte in filter_params(serienmail).lists():
        if k in UNTERNEHMENS_FELDER:
            for w in werte:
                params.appendlist(k, w)
    if z.get("liste"):
        for k, werte in QueryDict(z["liste"]).lists():
            for w in werte:
                params.appendlist(k, w)
    if not any(w for _, werte in params.lists() for w in werte):
        return None
    return set(UnternehmensFilter(params, user).queryset().values_list("pk", flat=True))


def _zuordnungen(p, firmen, user):
    """Zuordnungen (Person bei Unternehmen), die die Kontaktkriterien erfüllen."""
    qs = Zuordnung.objects.select_related("person", "unternehmen")
    if firmen is not None:
        qs = qs.filter(unternehmen_id__in=firmen)
    if p.get("funktion"):
        qs = qs.filter(funktion__icontains=p["funktion"])
    if p.get("hauptkontakt"):
        qs = qs.filter(hauptkontakt=True)
    verteiler = [v for v in p.getlist("verteiler") if v.isdigit()]
    in_verteiler = _verteiler_personen(verteiler, user) if verteiler else None
    if in_verteiler is not None:
        qs = qs.filter(person_id__in=in_verteiler)
    return qs.order_by("unternehmen__name", "person__nachname"), in_verteiler


@dataclass
class Treffer:
    """Ein gefundener Datensatz (Kontakt oder Unternehmen) und ob er per Mail erreichbar ist."""

    person: Person | None
    unternehmen: Unternehmen | None
    funktion: str
    email: str = ""
    weg: str = ""  # „Kontakt“, „Unternehmen“, „Unternehmensadresse (Ersatz)“, „Hauptkontakt (Ersatz)“
    grund: str = ""  # gesetzt, wenn nicht erreichbar

    @property
    def erreichbar(self):
        return bool(self.email) and not self.grund

    @property
    def name(self):
        return self.person.voller_name if self.person else str(self.unternehmen)


def _person_erreichbar(person):
    if person.serienmail_abgemeldet:
        return "", "abgemeldet"
    if not person.email:
        return "", "keine E-Mail"
    return person.email, ""


def _firma_erreichbar(u):
    if u.serienmail_abgemeldet:
        return "", "allgemeine Adresse abgemeldet"
    if not u.email:
        return "", "keine allgemeine E-Mail"
    return u.email, ""


def treffer(serienmail, user):
    """Alle gefundenen Datensätze mit Erreichbarkeit, in Anzeigereihenfolge."""
    modus, ersatz = einstellungen(serienmail)
    p = _kontakt_params(serienmail)
    firmen = _firmen_ids(serienmail, user)
    kontaktkriterien = any(p.get(k) for k in KONTAKT_FELDER)
    if firmen is None and not kontaktkriterien:
        return []  # noch nichts ausgewählt
    ergebnis = []
    if modus == MODUS_UNTERNEHMEN:
        qs = Unternehmen.objects.all() if firmen is None else Unternehmen.objects.filter(pk__in=firmen)
        if kontaktkriterien:
            zuordnungen, _ = _zuordnungen(p, firmen, user)
            qs = qs.filter(pk__in=zuordnungen.values("unternehmen_id"))
        for u in qs.prefetch_related("zuordnungen__person").order_by("name"):
            email, grund = _firma_erreichbar(u)
            t = Treffer(None, u, "", email, "Unternehmen", grund)
            if grund and ersatz:
                haupt = next((z for z in u.zuordnungen.all() if z.hauptkontakt), None)
                if haupt:
                    e2, g2 = _person_erreichbar(haupt.person)
                    if e2:
                        t = Treffer(haupt.person, u, haupt.funktion, e2, "Hauptkontakt (Ersatz)")
            ergebnis.append(t)
        return ergebnis
    zuordnungen, in_verteiler = _zuordnungen(p, firmen, user)
    gesehen = set()
    for z in zuordnungen:
        if z.person_id in gesehen:
            continue
        gesehen.add(z.person_id)
        email, grund = _person_erreichbar(z.person)
        t = Treffer(z.person, z.unternehmen, z.funktion, email, "Kontakt", grund)
        if grund == "keine E-Mail" and ersatz:
            e2, g2 = _firma_erreichbar(z.unternehmen)
            if e2:
                t = Treffer(z.person, z.unternehmen, z.funktion, e2, "Unternehmensadresse (Ersatz)")
        ergebnis.append(t)
    # Personen aus Verteilern ohne Unternehmen (nur wenn keine Unternehmenskriterien gesetzt sind)
    if in_verteiler and firmen is None and not p.get("funktion") and not p.get("hauptkontakt"):
        for person in Person.objects.filter(pk__in=in_verteiler - gesehen, zuordnungen__isnull=True):
            email, grund = _person_erreichbar(person)
            ergebnis.append(Treffer(person, None, "", email, "Kontakt", grund))
    return ergebnis


def _berechnen_filter(serienmail, user):
    alle = treffer(serienmail, user)
    aktiv, ausgeschlossen, adressen = [], [], set()
    for t in alle:
        if not t.erreichbar:
            ausgeschlossen.append((Empfaenger(t.person, t.unternehmen, t.funktion, t.email), t.grund))
        elif t.email.lower() not in adressen:
            adressen.add(t.email.lower())
            # Bei Ersatz über die Unternehmensadresse wird das Unternehmen angeschrieben, nicht die Person
            person = None if t.weg == "Unternehmensadresse (Ersatz)" else t.person
            aktiv.append(Empfaenger(person, t.unternehmen, t.funktion, t.email))
    kennzahlen = {
        "treffer": len(alle),
        "unternehmen": len({t.unternehmen.pk for t in alle if t.unternehmen}),
        "personen_einzeln": 0,
        "ersatz": sum(1 for t in alle if "Ersatz" in t.weg and t.erreichbar),
        "gruende": Counter(g for _, g in ausgeschlossen).most_common(),
    }
    return aktiv, ausgeschlossen, kennzahlen


def mengen(serienmail, user):
    """Unternehmens- und Personen-IDs der Zielgruppe."""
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
    if ist_filter_zielgruppe(serienmail):
        return _berechnen_filter(serienmail, user)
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
